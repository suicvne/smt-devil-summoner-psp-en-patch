#!/usr/bin/env python3
"""Execute the real results drawing flow; preserve counts, state and native text."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import unittest
from unicorn import UC_HOOK_CODE
import patch_battle_results as p
import test_menu_ui as t
import test_menu_help as h
import test_overworld_names as overworld
_BASE_SETUP=overworld.OverworldTests.setUpClass.__func__


class ResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        baseline=type('Baseline',(),{})
        _BASE_SETUP(baseline)
        cls.original=baseline.original
        import patch_eboot_fixed_messages as fixed
        messages=fixed.parse_translation_file(p.r.REPO_ROOT/'translated/eboot/fixed_messages.json')
        cls.base,_=fixed.apply_patch(baseline.patched,messages)
        cls.regdata=(p.r.REPO_ROOT/'game-data/regdata.bin').read_bytes()
        cls.patched,cls.report=p.apply_patch(cls.base,cls.original,cls.regdata)

    def draw(self,image,stone,bead,item=0):
        uc=t.machine(image)
        sections=h.p.archive.aligned_sections(self.regdata)
        uc.mem_write(h.REGDATA,self.regdata)
        table=t.DATA_BASE+0x2F853C
        uc.mem_write(table+16,struct.pack('<I',h.REGDATA+sections[4][0]))
        uc.mem_write(table+28,struct.pack('<I',0x08EC0000))
        uc.mem_write(t.DATA_BASE+0x76B64,b'\1')
        # No secondary human recipient; keep ordinary reward data realistic.
        uc.mem_write(t.DATA_BASE+0x317278,b'\xff'*6)
        items=item if isinstance(item,tuple) else (item,0,0,0)
        state=struct.pack('<4I4H2B2x',48,0,0,24,*items,stone,bead)
        uc.mem_write(h.CHOICES,state)
        english=[];native=[];numbers=[]
        def hook(uc,address,size,data):
            if address==t.BASE+0x31E08:uc.emu_stop();return
            if address in (t.BASE+p.r.WIDTH_WRAPPER_ELF,t.BASE+p.r.DRAW_ELF,t.BASE+0x2BC70,t.BASE+0x6208):
                if address!=t.BASE+0x6208:
                    rows=english if address==t.BASE+p.r.WIDTH_WRAPPER_ELF else numbers if address==t.BASE+0x2BC70 else native
                    rows.append(tuple(t.reg(uc,i) for i in range(4,9)))
                for i in list(range(2,16))+[24,25]:t.reg(uc,i,0xCAFE0000+i)
                uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        uc.hook_add(UC_HOOK_CODE,hook)
        t.reg(uc,4,h.CHOICES);t.reg(uc,29,t.STACK);t.reg(uc,31,t.STOP)
        uc.emu_start(t.BASE+0x31AC4,t.STOP,count=250000)
        self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),t.BASE+0x31E08)
        self.assertEqual(bytes(uc.mem_read(h.CHOICES,len(state))),state)
        return english,native,numbers

    def test_zero_nonzero_counts_colors_and_none(self):
        for stone,bead in [(0,0),(1,0),(0,1),(99,99),(255,255)]:
            with self.subTest(stone=stone,bead=bead):
                english,native,numbers=self.draw(self.patched,stone,bead)
                _,old_native,old_numbers=self.draw(self.base,stone,bead)
                grey=0xA0A0A0FF
                expected=h.expected('None',81,68,5,grey)+h.expected('Life Stone',186,68,5,0xFFFFFFFF if stone else grey)+h.expected('Bead',186,85,5,0xFFFFFFFF if bead else grey)
                self.assertEqual(english,expected)
                self.assertEqual(numbers,old_numbers)
                self.assertEqual(native,[v for v in old_native if v[3] not in (0x53,0x4A,0x116,0x178,0x205,0x588)])
                # Full textured glyph quads fit before the count column.
                for x,y,layer,code,color in english:
                    if y in (68,85) and x>=186:self.assertLessEqual(x+72+p.r.glyph_draw_offset(code)+16,338)

    def test_item_drop_hides_none_and_translates_name(self):
        english,native,numbers=self.draw(self.patched,2,3,item=1)
        _,old_native,old_numbers=self.draw(self.base,2,3,item=1)
        self.assertEqual(english,h.expected('Athame Knife',61,85,5,0xFFFFFFFF)+h.expected('Life Stone',186,68,5,0xFFFFFFFF)+h.expected('Bead',186,85,5,0xFFFFFFFF))
        self.assertEqual(numbers,old_numbers)
        self.assertEqual(native,[(v[0]-20,v[1]+17,*v[2:]) if v[1]==68 and 81<=v[0]<=186 else v for v in old_native if v[3] not in (0x116,0x178,0x205,0x588)])

    def test_only_intended_relocations_removed_and_renderer_preserved(self):
        old=list(p.m.relocations(self.base));new=list(p.m.relocations(self.patched))
        self.assertEqual(new,[v for v in old if v[0]-128 not in p.REMOVED_CALLS])
        start=p.inventory.CODE_FILE;end=p.inventory.CODE_LIMIT
        self.assertEqual(self.base[start:end],self.patched[start:end])
        allowed=[(0x31C44+128,0x31C4C+128)]+[(a+128,z+128) for a,z in [(0x31D68,0x31D98),(0x31DC0,0x31DF0),(0x32054,0x32088)]]
        table=struct.unpack_from('<I',self.base,32)[0]
        for i in range(struct.unpack_from('<H',self.base,48)[0]):
            pos=table+i*40;sh=struct.unpack_from('<10I',self.base,pos)
            if sh[1]==0x700000A0:allowed.extend([(pos+20,pos+24),(sh[4],sh[4]+sh[5])])
        self.assertTrue(all(any(a<=i<z for a,z in allowed) for i,(a,b) in enumerate(zip(self.base,self.patched)) if a!=b))


    def test_final_quads_panel_count_and_item_list_clearance(self):
        from test_location_names import LocationTests
        uc=t.machine(self.patched);ptrs=[]
        # Unicorn lacks Allegrex MIN. Model only that instruction, retaining
        # the entire native decimal formatter, descriptors and vertex writes.
        self.assertEqual(bytes(uc.mem_read(t.BASE+0x2C49C,4)),bytes.fromhex('2d80c200'))
        uc.mem_write(t.BASE+0x2C49C,bytes(4))
        def hook(uc,address,size,data):
            if address==t.BASE+0x2C49C:
                t.reg(uc,16,min(t.reg(uc,6),t.reg(uc,2)))
            if address==t.BASE+0x2B70:
                ptr=0x08E80000+len(ptrs)*128;ptrs.append(ptr)
                t.reg(uc,2,ptr);uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        uc.hook_add(UC_HOOK_CODE,hook)
        def rendered(elf,args):
            ptrs.clear();t.run(uc,elf,args)
            return [LocationTests.rect(bytes(uc.mem_read(ptr,108))) for ptr in ptrs]
        for count in (0,1,9,10,99,255):
            english,native,numbers=self.draw(self.patched,count,count,item=1)
            labels=[];digits=[];items=[]
            for args in english:
                target=items if args[0]<186 and args[1]==85 else labels
                target+=rendered(p.r.WIDTH_WRAPPER_ELF,args)
            for args in numbers:
                if args[3]==2:digits+=rendered(0x2BC70,args)
            for args in native:
                if args[1]==85:items+=rendered(p.r.DRAW_ELF,args)
            self.assertTrue(labels and digits and items)
            self.assertTrue(all(254<=x0<x1<=338 for x0,y0,x1,y1 in labels),labels)
            self.assertTrue(all(346<=x0<x1<=362 for x0,y0,x1,y1 in digits))
            self.assertTrue(all(130<=x0<x1<=254 for x0,y0,x1,y1 in items))
            # Native result backdrop is x=104..376, y=44..183. The reward
            # labels are on rows 92/109; count artwork uses rows 91/108.
            self.assertTrue(all(104<=x0<x1<=376 and 44<=y0<y1<=183 for x0,y0,x1,y1 in labels+digits+items))
        # This is the user's old defect: x=235 plus native +72 offset means
        # Life Stone crosses the count and the 376px panel edge.
        old=h.expected('Life Stone',235,68,5,0xFFFFFFFF)
        old_quads=[rect for args in old for rect in rendered(p.r.WIDTH_WRAPPER_ELF,args)]
        self.assertGreater(max(q[2] for q in old_quads),376)
        self.assertTrue(any(q[0]<362 and q[2]>346 for q in old_quads))

    def test_none_clears_item_caption_and_four_drop_rows_fit(self):
        from test_location_names import LocationTests
        renderer=LocationTests()
        english,_,_=self.draw(self.patched,1,0)
        none=english[:4]
        quads=[renderer.rect(row) for args in none for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
        self.assertGreaterEqual(min(q[0] for q in quads),150)
        self.assertLess(max(q[2] for q in quads),255)
        # Prior x=61 puts the first quad at x=130, inside the ITEM caption.
        old=h.expected('None',61,68,5,0xA0A0A0FF)
        oldq=[renderer.rect(row) for args in old for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
        self.assertLess(min(q[0] for q in oldq),144)
        english,native,_=self.draw(self.patched,1,0,item=(1,1,1,1))
        drops=[args for args in english if args[0]<186 and args[1] in (85,102,119,136)]
        name=next(e['en'] for e in p.inventory.names.load_entries(self.regdata) if e['index']==1)
        self.assertEqual(drops,sum((h.expected(name,61,y,5,0xFFFFFFFF) for y in (85,102,119,136)),[]))
        for args in drops:
            self.assertLessEqual(args[0]+72+16,254)
            self.assertGreaterEqual(args[1]+24,109)
            self.assertLessEqual(args[1]+24+16,183)

    def test_all_catalog_drops_and_native_fallback(self):
        entries=p.inventory.names.load_entries(self.regdata)
        for offset in range(0,len(entries),4):
            batch=entries[offset:offset+4]
            ids=tuple(e['index'] for e in batch)+(0,)*(4-len(batch))
            with self.subTest(items=ids):
                english,native,numbers=self.draw(self.patched,2,3,item=ids)
                expected=sum((h.expected(e['en'],61,85+17*n,5,0xFFFFFFFF)
                              for n,e in enumerate(batch)),[])
                expected+=h.expected('Life Stone',186,68,5,0xFFFFFFFF)+h.expected('Bead',186,85,5,0xFFFFFFFF)
                self.assertEqual(english,expected)
                _,_,old_numbers=self.draw(self.base,2,3,item=ids)
                self.assertEqual(numbers,old_numbers)
        # Reserved/uncatalogued names retain all eight native cells.
        _,native,_=self.draw(self.patched,0,0,item=11)
        _,old_native,_=self.draw(self.base,0,0,item=11)
        self.assertEqual([v for v in native if v[1]==85],
                         [(v[0]-20,v[1]+17,*v[2:]) for v in old_native
                          if v[1]==68 and 81<=v[0]<=186])

    def test_guard_repatch_and_missing_shared_renderer(self):
        with self.assertRaisesRegex(ValueError,'source block'):p.apply_patch(self.patched,self.original,self.regdata)
        bad=bytearray(self.base);bad[p.inventory.CODE_FILE]^=1
        with self.assertRaisesRegex(ValueError,'matching inventory renderer'):p.apply_patch(bytes(bad),self.original,self.regdata)


if __name__=='__main__':unittest.main(verbosity=2)
