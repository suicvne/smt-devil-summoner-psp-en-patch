#!/usr/bin/env python3
"""Offline execution of native equipment source copies, list, help and columns."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct, unittest, json
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_F12, UC_MIPS_REG_F13
import test_inventory_names as inventory
import test_menu_help as h
import test_menu_ui as t
p=inventory.p

class EquipmentSelectionTests(unittest.TestCase):
    setUpClass=classmethod(inventory.InventoryNameTests.setUpClass.__func__)
    machine=h.HelpTests.machine

    def draw(self,ids,page=0,selected=0,gender=0,quantities=None,image=None,data=None):
        uc=self.machine(image,data)
        section=h.p.archive.aligned_sections(self.regdata)[4][0]
        for i,(off,_) in enumerate(h.p.archive.aligned_sections(self.regdata)):
            uc.mem_write(t.DATA_BASE+0x2F853C+4*i,struct.pack('<I',h.REGDATA+off))
        state=t.DATA_BASE+0x76C58
        uc.mem_write(state,bytes(256))
        uc.mem_write(state+16*page,struct.pack('<'+str(len(ids))+'H',*ids))
        uc.mem_write(state+0x7B,bytes([2,page,selected]))
        # Native eligibility reads the player's gender bit and actual item flags.
        uc.mem_write(t.DATA_BASE+0x3DF62C+0x14,struct.pack('<H',gender))
        stock=t.DATA_BASE+0x3E7D74;uc.mem_write(stock,bytes(60*8))
        quantities=quantities or [1]*len(ids)
        for i,(index,count) in enumerate(zip(ids,quantities)):
            if index!=65535:uc.mem_write(stock+i*8,struct.pack('<4H',index,count,count,0))
        # Allegrex MIN shares the MIPS64 DADDU encoding; Unicorn lacks it.
        # Model only this instruction, including its branch delay slot.
        self.assertEqual(bytes(uc.mem_read(t.BASE+0x2C33C,4)),bytes.fromhex('2d80c200'))
        uc.mem_write(t.BASE+0x2C33C,bytes(4))
        events=[]
        def hook(u,addr,size,_):
            if addr==t.BASE+0x2C33C:t.reg(u,16,min(t.reg(u,6),t.reg(u,2)))
            elif addr==t.BASE+0x6208:
                events.append(('sprite',t.reg(u,4),t.reg(u,5),u.reg_read(UC_MIPS_REG_F12),u.reg_read(UC_MIPS_REG_F13)))
                u.reg_write(t.UC_MIPS_REG_PC,t.reg(u,31))
            elif addr==t.BASE+0x2BC70:
                events.append(('number',*(t.reg(u,i) for i in range(4,9))))
        handle=uc.hook_add(UC_HOOK_CODE,hook)
        t.run(uc,0x2EA70,(0,state,1))
        uc.hook_del(handle)
        self.assertEqual(t.reg(uc,29),t.STACK)
        return uc,events

    def test_native_ammunition_filter_includes_catalog_ids(self):
        uc=self.machine();state=t.DATA_BASE+0x76C58
        uc.mem_write(state,bytes(256));uc.mem_write(state+0x7B,b'\x02')
        stock=t.DATA_BASE+0x3E7D74;uc.mem_write(stock,bytes(60*8))
        for row,index in enumerate([1,112,*range(113,129),129,130]):
            uc.mem_write(stock+row*8,struct.pack('<4H',index,99,99,0))
        t.run(uc,0x2F5D8,(state,))
        self.assertEqual(struct.unpack('<17H',uc.mem_read(state,34)),(65535,*range(113,129)))
        self.assertEqual(struct.unpack('<H',uc.mem_read(state+0x78,2))[0],17)
        self.assertTrue(set(range(113,129))<={e['index'] for e in self.entries})

    def test_choker_disabled_and_enabled_native_colors(self):
        # Use native gender/eligibility checks, not a forced color at the hook.
        colors=set()
        for gender in (0,0x4000):
            uc,events=self.draw([65535,130],selected=1,gender=gender,quantities=[0,99])
            t.run(uc,0x302F0,(0,130,2));color=0xFFFFFFFF if t.reg(uc,2) else 0x80FFFFFF
            colors.add(color)
            self.assertEqual(self.calls,h.expected("Don't equip",138,73,5,0xFF4040FF)+h.expected("6's Choker",138,90,5,color))
            self.assertEqual(self.native,[])
            self.assertIn(('number',363,113,99,3,color),events)
        self.assertEqual(colors,{0xFFFFFFFF,0x80FFFFFF})

    def test_all_ammunition_and_long_equipment_paged_native_routes(self):
        catalog={e['index']:e['en'] for e in self.entries}
        ids=list(range(113,129))+[8,65,91,95,130,138,141,188]
        for start in range(0,len(ids),8):
            group=ids[start:start+8]
            uc,events=self.draw(group,page=1,selected=3,quantities=[999]*len(group))
            want=[]
            for row,index in enumerate(group):
                t.run(uc,0x302F0,(0,index,2));color=0xFFFFFFFF if t.reg(uc,2) else 0x80FFFFFF
                want+=h.expected(catalog[index],138,73+17*row,5,color)
                self.assertIn(('number',363,96+17*row,999,3,color),events)
                pointer=struct.unpack('<I',uc.mem_read(t.DATA_BASE+0x3EAF44+4*row,4))[0]
                self.assertEqual(pointer,h.REGDATA+section_offset(self.regdata)+(index-1)*104+20)
            self.assertEqual(self.calls,want);self.assertEqual(self.native,[])

    def test_native_icons_quantities_stats_and_selection_unchanged(self):
        for page,selected,gender in ((0,0,0),(0,2,0x4000),(1,7,0)):
            ids=[65535,130,113,120,138,91,95,141] if page==0 else [113,114,115,116,117,118,119,120]
            results=[]
            for image,data in ((self.original,self.regdata),(self.patched,self.patched_regdata)):
                uc,events=self.draw(ids,page,selected,gender,[0,1,9,10,99,100,999,2],image,data)
                results.append((events,bytes(uc.mem_read(t.DATA_BASE+0x76B2C,0x40)),bytes(uc.mem_read(t.DATA_BASE+0x76C58,0x80))))
            self.assertEqual(*results)

    def test_unequip_stack_source_and_original_fallback(self):
        uc,_=self.draw([65535])
        # Full native function copied the five original grid glyphs to sp+0x10.
        self.assertEqual(bytes(uc.mem_read(t.STACK-0xD0+0x10,10)),self.original[0xEF9A0:0xEF9AA])
        self.assertEqual(self.calls,h.expected("Don't equip",138,73,5,0xFF4040FF))
        out=[]
        for image,data in ((self.original,self.regdata),(self.patched,self.patched_regdata)):
            self.draw([11],page=1,image=image,data=data);out.append(list(self.native));self.assertEqual(self.calls,[])
        self.assertEqual(*out)

    def test_actual_help_dispatch_unequip_and_item(self):
        for selected in (0,1):
            uc,_=self.draw([65535,130],selected=selected)
            self.calls.clear();self.native.clear()
            # Run the real selection test and branch to record 32 or item help.
            uc.mem_write(t.DATA_BASE+0x76B90,bytes(4))
            end=t.BASE+0x4420C
            handle=uc.hook_add(UC_HOOK_CODE,lambda u,a,s,d:u.emu_stop() if a==end else None)
            uc.emu_start(t.BASE+0x441C4,t.STOP,count=100000);uc.hook_del(handle)
            self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),end)
            entry=next(e for path in (h.p.CATALOG,h.p.ITEM_CATALOG) for e in json.loads(path.read_text())['entries'] if e.get('section')==(27 if selected==0 else 4) and e['index']==(32 if selected==0 else 130))
            self.assertEqual(self.calls,h.expected(entry['en'],8,8,5,0xFFFFFFFF));self.assertEqual(self.native,[])

    def test_final_vertices_clear_native_three_digit_quantity(self):
        from test_location_names import LocationTests
        renderer=LocationTests()
        # Run the actual three-digit formatter through native final vertex writes.
        uc=t.machine(self.patched);ptrs=[]
        self.assertEqual(bytes(uc.mem_read(t.BASE+0x2C33C,4)),bytes.fromhex('2d80c200'))
        uc.mem_write(t.BASE+0x2C33C,bytes(4))
        def hook(u,addr,size,data):
            if addr==t.BASE+0x2C33C:t.reg(u,16,min(t.reg(u,6),t.reg(u,2)))
            elif addr==t.BASE+0x2B70:
                ptr=0x08E80000+len(ptrs)*128;ptrs.append(ptr)
                t.reg(u,2,ptr);u.reg_write(t.UC_MIPS_REG_PC,t.reg(u,31))
        uc.hook_add(UC_HOOK_CODE,hook)
        left=480
        for count in (0,1,9,10,99,100,999):
            ptrs.clear();t.run(uc,0x2BC70,(363,96,count,3,0xFFFFFFFF))
            digits=[renderer.rect(bytes(uc.mem_read(ptr,108))) for ptr in ptrs]
            self.assertTrue(digits);left=min(left,min(q[0] for q in digits))
            self.assertLessEqual(max(q[2] for q in digits),400)
        # Batch all catalog strings through all eight native visible rows.
        for start in range(0,len(self.entries),8):
            entries=self.entries[start:start+8]
            self.draw([e['index'] for e in entries],page=1,quantities=[999]*len(entries))
            quads=[renderer.rect(row) for args in self.calls for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
            self.assertTrue(quads)
            self.assertTrue(all(200<=q[0]<q[2]<=left-8 for q in quads),(entries,left,quads))


def section_offset(data):return h.p.archive.aligned_sections(data)[4][0]

if __name__=='__main__':unittest.main()
