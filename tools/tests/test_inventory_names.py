#!/usr/bin/env python3
"""Execute the real eight-cell inventory/equipment loops, including fallback."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import unittest
from unicorn import UC_HOOK_CODE
from text_width_checks import report_pixel_overflows
import patch_inventory_names as p
import test_menu_help as h
import test_menu_ui as t


class InventoryNameTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        cls.regdata=(p.r.REPO_ROOT/'game-data/regdata.bin').read_bytes()
        base,_,_=t.options.apply_patch(cls.original)
        base,_=p.m.names.apply_patch(base,cls.original,cls.regdata)
        base,_=p.m.apply_patch(base,cls.original)
        base,cls.patched_regdata,_=h.p.apply_patch(base,cls.original,cls.regdata)
        base,_=p.names.apply_patch(base,cls.original,cls.regdata)
        cls.patched,cls.report=p.apply_patch(base,cls.original,cls.regdata)
        cls.entries=p.names.load_entries(cls.regdata)

    machine=h.HelpTests.machine

    def loop(self,uc,n,index):
        x,y=48,60
        record=h.REGDATA+h.p.archive.aligned_sections(self.regdata)[4][0]+(index-1)*104
        t.reg(uc,29,t.STACK)
        uc.mem_write(t.STACK,bytes(256))
        if n==0:
            for reg,value in ((16,record+4),(17,7),(18,x),(19,y-75)):t.reg(uc,reg,value&0xFFFFFFFF)
            uc.mem_write(t.STACK+8,struct.pack('<I',index-1));start,end=0x30BC4,0x30BF8
        elif n==1:
            for reg,value in ((17,record+4),(16,7),(18,x),(19,0),(21,y+14),(22,index-1),(30,t.DATA_BASE+0x70000)):t.reg(uc,reg,value)
            uc.mem_write(t.DATA_BASE+0x76B17,b'\0');start,end=0x395D4,0x39620
        elif n==2:
            for reg,value in ((16,record+4),(17,0),(18,t.STACK),(19,y-75),(22,0xFF00FFFF)):t.reg(uc,reg,value&0xFFFFFFFF)
            uc.mem_write(t.STACK,struct.pack('<I',x+72));uc.mem_write(t.STACK+0x54,struct.pack('<I',index-1))
            start,end=0x484EC,0x4852C
        else:
            for reg,value in ((17,t.STACK),(18,0),(19,x),(20,104),(21,y-85),(30,h.REGDATA+h.p.archive.aligned_sections(self.regdata)[4][0])):t.reg(uc,reg,value&0xFFFFFFFF)
            uc.mem_write(t.STACK+0x50,struct.pack('<H',index));start,end=0x2EEE4,0x2EF50
        exits={t.BASE+end}
        if n==3:exits.add(t.BASE+0x2EF4C)  # zero-cell early exit joins at 2EF50
        def stop(uc,address,size,data):
            if address in exits:uc.emu_stop()
        handle=uc.hook_add(UC_HOOK_CODE,stop)
        uc.emu_start(t.BASE+start,t.STOP,count=100000)
        uc.hook_del(handle)
        self.assertIn(uc.reg_read(t.UC_MIPS_REG_PC),exits)
        self.assertEqual(t.reg(uc,29),t.STACK)
        return x,y,(0x80FFFFFF if n<2 else 0xFF00FFFF if n==2 else 0xFFFFFFFF)

    def test_all_catalog_names_in_four_native_loops(self):
        uc=self.machine()
        for n in range(4):
            for e in self.entries:
                with self.subTest(loop=n,item=e['index']):
                    self.calls.clear();self.native.clear()
                    x,y,color=self.loop(uc,n,e['index'])
                    self.assertEqual(self.calls,h.expected(e['en'],x,y,5,color))
                    self.assertEqual(self.native,[])

    def test_untranslated_names_preserve_native_calls(self):
        for n in range(4):
            outputs=[]
            for image in (self.original,self.patched):
                uc=self.machine(image);self.loop(uc,n,11)
                self.assertEqual(self.calls,[]);outputs.append(self.native)
            self.assertEqual(*outputs)

    def test_inventory_cave_collision_rejected(self):
        with report_pixel_overflows(),self.assertRaisesRegex(ValueError,'occupied'):
            p.apply_patch(self.patched,self.original,self.regdata)

if __name__=='__main__':unittest.main()
