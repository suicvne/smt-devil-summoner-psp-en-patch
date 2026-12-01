#!/usr/bin/env python3
"""Exercise the actual summoning list, including row limits and native prices."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json,struct,unittest
from unicorn import UC_HOOK_CODE
import test_compendium_status as status
import test_menu_help as h
import test_menu_ui as t
import patch_demon_analysis as p

class CompendiumListTests(unittest.TestCase):
    setUpClass=status.CompendiumStatusTests.__dict__['setUpClass']
    machine=status.CompendiumStatusTests.machine
    setup_machine=status.CompendiumStatusTests.setup_machine
    STATE=h.REGDATA+0x60000

    def test_final_map_preserved_and_guard_rejects_prior_allocations(self):
        import overworld_integrity
        overworld_integrity.verify(self.patched,self.original)
        for offset in (0x173820,0x1738E0,0x173A20):
            damaged=bytearray(self.patched);damaged[offset]^=1
            with self.assertRaisesRegex(ValueError,'native overworld data modified'):
                overworld_integrity.verify(damaged,self.original)

    def test_shared_native_sort_labels_retain_their_terminators(self):
        # The separate native consumer at 0x88E34 must still see its original
        # halfword label; the English list reads only the zero padding after it.
        for row in range(6):
            off=0x1C1D04+row*32
            self.assertEqual(self.patched[off:off+16],self.original[off:off+16])
            self.assertIn(b'\x00\x80',self.patched[off:off+16])

    def draw(self,uc,ids,sort=0,scroll=0,selected=0):
        uc.mem_write(self.STATE,bytes(0x11000))
        uc.mem_write(t.DATA_BASE+0x3f6e10,struct.pack('<I',self.STATE))
        for off,value in ((0x1e5a,len(ids)-scroll),(0x1e4a,scroll),(0x1e3a,selected),(0x30c0,sort)):
            uc.mem_write(self.STATE+off,struct.pack('<H',value))
        uc.mem_write(self.STATE+0x2fc8,struct.pack('<I',1))
        uc.mem_write(self.STATE+0xf4c8,b''.join(struct.pack('<H',i) for i in ids))
        for i in ids:
            rec=bytearray(68);struct.pack_into('<H',rec,0x10,i);struct.pack_into('<H',rec,0x16,i%99+1)
            rec[0x2c:0x32]=bytes([10,20,30,40,50,60])
            uc.mem_write(t.DATA_BASE+0x3f07f0+i*68,bytes(rec))
        self.calls.clear();self.native.clear();events=[];textures=[]
        def hook(uc,address,size,data):
            pc=address-t.BASE
            if pc==0x79834:
                textures.append(tuple(t.reg(uc,i) for i in range(4,11)))
            elif pc in (0x79bc0,0x7e628,0x92238,0x92640):
                events.append((pc,tuple(t.reg(uc,i) for i in range(4,12)),bytes(uc.mem_read(t.reg(uc,29),8))))
            elif pc==0x5038:
                events.append((pc,bytes(uc.mem_read(t.reg(uc,7),48))))
            elif pc==0x79784:t.reg(uc,2,0)
            elif pc not in (0x9efd0,0x7980c,0x79b94):return
            uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,hook)
        try:t.run(uc,0x89d44)
        finally:uc.hook_del(handle)
        self.assertEqual(t.reg(uc,29),t.STACK)
        return events,textures,bytes(uc.mem_read(self.STATE,0x11000))

    def expected_names(self,ids):
        names={e['id']:e['en_name'] or '??' for e in p.m.names.load_names()}
        variants=json.loads(p.COMPENDIUM_CATALOG.read_text())['header_variants']
        return sum((h.expected(variants.get(str(i),names[i]),139,60+n*17,6,0xffffffff) for n,i in enumerate(ids)),[])

    def test_complete_list_sort_scroll_prices_and_selection(self):
        original=self.setup_machine(self.original,self.regdata);patched=self.setup_machine()
        labels=json.loads(p.COMPENDIUM_CATALOG.read_text())['list_labels']
        for ids,scroll,selected in (([],0,0),([106,122,142,151,156],0,0),(list(range(1,14)),3,8)):
            for sort in range(6):
                with self.subTest(ids=ids,sort=sort,scroll=scroll):
                    before=self.draw(original,ids,sort,scroll,selected)
                    after=self.draw(patched,ids,sort,scroll,selected)
                    # Rendering scratch registers need not match; native numeric
                    # arguments and the highlight vertices must match exactly.
                    def normalize(events):
                        return [(e[0],e[1][:5]) if e[0] in (0x92238,0x92640) else
                                (e[0],e[1][:3]) if e[0]==0x7e628 else
                                (e[0],e[1][:8],e[2]) if e[0]==0x79bc0 else e for e in events]
                    self.assertEqual(normalize(before[0]),normalize(after[0]))
                    self.assertEqual(before[2],after[2])
                    retained=[a for a in before[1] if a[0]!=0x65 and not
                              (t.DATA_BASE+0x476c4<=a[3]<t.DATA_BASE+0x47784 or a[3]==t.DATA_BASE+0x47784)]
                    self.assertEqual(retained,after[1])
                    want=h.expected(labels[sort]['en'],143,21,6,0xffffffff)
                    want+=self.expected_names(ids[scroll:scroll+9])
                    want+=h.expected('Registry',9,146,6,0xffbaff00)
                    self.assertEqual(self.calls,want);self.assertEqual(self.native,[])

    def test_all_static_ids_use_analysis_resolver(self):
        uc=self.setup_machine()
        for e in p.m.names.load_names():
            if e['lookup']=='dynamic-buffer':continue
            with self.subTest(demon=e['id']):
                self.draw(uc,[e['id']])
                self.assertEqual([c for c in self.calls if c[1]==60],self.expected_names([e['id']]))

    def test_list_final_vertices_fit_name_and_label_columns(self):
        from test_location_names import LocationTests
        renderer=LocationTests();c=json.loads(p.COMPENDIUM_CATALOG.read_text())
        cases=[(e['en'],143,21,211,335) for e in c['list_labels'][:6]]
        cases.append(('Registry',9,146,73,146))
        for e in p.m.names.load_names():
            if e['lookup']!='dynamic-buffer':cases.append((c['header_variants'].get(str(e['id']),e['en_name'] or '??'),139,60,203,307))
        for text,x,y,left,right in cases:
            rects=[renderer.rect(row) for args in h.expected(text,x,y,6,0xffffffff)
                   for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
            self.assertTrue(all(left<=a<c<=right for a,b,c,d in rects),(text,rects))

if __name__=='__main__':unittest.main()
