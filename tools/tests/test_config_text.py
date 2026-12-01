#!/usr/bin/env python3
"""Run native config source copies and rendering loops (CPU, not GPU validation)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
from text_width_checks import report_pixel_overflows
import struct
import unittest
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_PC
import patch_config_text as p
import test_menu_ui as t
from test_menu_help import expected

class ConfigTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()  # exercise known-overflow test-candidate catalogs
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        cls.base,_,_=t.options.apply_patch(cls.original)
        cls.patched,cls.report=p.apply_patch(cls.base,cls.original)
        cls.entries=json.loads(p.CATALOG.read_text())['entries']

    def machine(self,image=None):
        uc=t.machine(image or self.patched);self.draws=[];self.native=[]
        def hook(uc,address,size,data):
            if address in (t.BASE+p.r.WIDTH_WRAPPER_ELF,t.BASE+p.r.DRAW_ELF):
                dest=self.draws if address==t.BASE+p.r.WIDTH_WRAPPER_ELF else self.native
                dest.append(tuple(t.reg(uc,i) for i in range(4,9)))
                for i in list(range(2,16))+[24,25]:t.reg(uc,i,0xCAFE0000+i)
                uc.reg_write(UC_MIPS_REG_PC,t.reg(uc,31))
        uc.hook_add(UC_HOOK_CODE,hook)
        t.reg(uc,29,t.STACK);t.reg(uc,4,0)
        # Actual config prologue copies all static text, including its shared
        # Battle/Message substring, from the relocated executable into stack.
        uc.emu_start(t.BASE+0x355FC,t.BASE+0x35BB4,count=50000)
        self.assertEqual(uc.reg_read(UC_MIPS_REG_PC),t.BASE+0x35BB4)
        self.assertEqual(t.reg(uc,29),t.STACK-0x200)
        return uc

    def run_loop(self,uc,start,end):
        t.reg(uc,18,0)
        uc.emu_start(t.BASE+start,t.BASE+end,count=50000)
        self.assertEqual(uc.reg_read(UC_MIPS_REG_PC),t.BASE+end)
        self.assertEqual(t.reg(uc,29),t.STACK-0x200)

    def test_all_native_row_labels_with_triangle_and_shared_substring(self):
        uc=self.machine()
        self.run_loop(uc,0x35C14,0x35E2C)
        want=expected('Button',23,51,5,0xFFFFFFFF)
        labels=['Start Button','L Button','R Button','Automap','Battle Message',' Message','Screen','Frame']
        for i,text in enumerate(labels):want+=expected(text,7,69+18*i,5,0xFFFFFFFF)
        self.assertEqual(self.draws,want)
        self.assertEqual(self.native,[(7,51,5,0x671,0xFFFFFFFF)])

    def test_map_orientation_native_selection_colors(self):
        for start,end,north,face in [(0x35F70,0x35FCC,0xFF50FFFF,0xFFA0A0A0),(0x36558,0x365B4,0xFFA0A0A0,0xFF50FFFF)]:
            uc=self.machine();self.run_loop(uc,start,end)
            want=expected('N. up',174,123,5,north)+expected('Face up',234,123,5,face)
            self.assertEqual(sorted(self.draws),sorted(want));self.assertEqual(self.native,[])

    def test_every_stub_and_value_with_scratch_clobbers(self):
        # Enter each audited original JAL, including its original delay slot.
        # This covers every shortcut, speed, screen/frame value, and color path.
        _,stubs=p.build_code()
        uc=self.machine()
        for call,pair in p.CALLS.items():
            for e in self.entries:
                if e['en'].startswith('<TRIANGLE>'):continue
                with report_pixel_overflows():raw=p.encode_row(e)
                codes=struct.unpack('<'+'H'*e['cells'],raw)
                self.draws.clear();self.native.clear();scratch=0x08E00000;uc.mem_write(scratch,raw)
                for index,code in enumerate(codes):
                    for reg,value in ((4,174+16*index),(5,123),(6,5),(7,code),(18,index),(31,t.STOP)):
                        t.reg(uc,reg,value)
                    t.reg(uc,2 if pair[0]=='v0' else 16,scratch+index*2-pair[1])
                    # Preserve the original delay-slot color instruction.
                    t.reg(uc,8,0xFF500000 if call in (0x35F90,0x36000,0x3608C,0x363AC,0x3640C,0x364B4,0x36514,0x36598) else 0xFFA00000)
                    uc.emu_start(t.BASE+call,t.BASE+call+8,count=20000)
                    self.assertEqual(uc.reg_read(UC_MIPS_REG_PC),t.BASE+call+8)
                    self.assertEqual(t.reg(uc,29),t.STACK-0x200)
                # Color is supplied by native code and varies by call; validate
                # coordinates/glyphs independently here, exact colors above.
                self.assertEqual([x[:4] for x in self.draws],[x[:4] for x in expected(e['en'],174,123,5,0)])
                self.assertEqual(self.native,[])

    def test_source_cave_and_width_guards(self):
        for off in (p.CODE_FILE,0xEFBA0,0x35C30+p.r.FILE_BIAS):
            bad=bytearray(self.base);bad[off]^=1
            with report_pixel_overflows(), self.assertRaises(ValueError):p.apply_patch(bytes(bad),self.original)
        with self.assertRaises(ValueError):p.encode_row(dict(en='Overflow',cells=1,max_pixels=100))

if __name__=='__main__':unittest.main()
