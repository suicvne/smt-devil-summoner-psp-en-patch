#!/usr/bin/env python3
"""Execute native grid registration/replay, including row selection and clearing."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import unittest
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_PC
import patch_native_grid as p
import test_menu_ui as t

GRID=t.DATA_BASE+0x2F85BC
REGISTRY=t.DATA_BASE+0x2FA4BC

class GridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        cls.base,_,_=t.options.apply_patch(cls.original)
        cls.patched,cls.report=p.apply_patch(cls.base,cls.original)

    def machine(self,image=None):
        uc=t.machine(image or self.patched);self.draws=[];self.native=[]
        def hook(uc,address,size,data):
            if address in (t.BASE+p.r.WIDTH_WRAPPER_ELF,t.BASE+p.r.DRAW_ELF):
                dest=self.draws if address==t.BASE+p.r.WIDTH_WRAPPER_ELF else self.native
                dest.append(tuple(t.reg(uc,i) for i in range(4,9)))
                for i in list(range(2,16))+[24,25]:t.reg(uc,i,0xCAFE0000+i)
                uc.reg_write(UC_MIPS_REG_PC,t.reg(uc,31))
            elif address==t.BASE+0x6208:uc.reg_write(UC_MIPS_REG_PC,t.reg(uc,31))
        uc.hook_add(UC_HOOK_CODE,hook)
        return uc

    def test_street_native_setup_replay_and_selection(self):
        uc=self.machine()
        # Run the actual prompt registration wrapper, including its native
        # rectangle dimensions and source pointer.
        t.run(uc,0x2A39C,(p.menu.vma(0x1908A4),0))
        # Register both Yes/No rows with No selected, as the street caller does.
        t.run(uc,0x15BCC,(p.menu.vma(0x190888),p.menu.vma(0x19088C),p.menu.vma(0x190890),1))
        before=bytes(uc.mem_read(GRID,0x1F00))
        t.run(uc,0x155BC)
        self.assertEqual(self.native,[])
        entries=p.load_entries(self.original)
        expected=[]
        for en,x,y,color in ((entries[0]['en'],24,112,0xFFFFFFFF),('Yes',200,144,0xFFFFFFFF),('No',200,160,0xFF00FFFF)):
            for c in en:
                if c!=' ':expected.append((x,y,4,t.CODES[c],color))
                x+=t.advance(c)
        self.assertEqual(self.draws,expected)
        self.assertEqual(bytes(uc.mem_read(GRID,0x1F00)),before)
        self.assertEqual(t.reg(uc,29),t.STACK)
        # Delete via the original prompt wrapper and the native Yes/No key.
        t.run(uc,0x2A39C,(p.menu.vma(0x1908A4),1))
        t.run(uc,0x15D20,(p.menu.vma(0x190888),p.menu.vma(0x19088C)))
        self.draws.clear();t.run(uc,0x155BC);self.assertEqual(self.draws,[])

    def test_native_glyphs_and_button_survive(self):
        outputs=[]
        for image in (self.original,self.patched):
            uc=self.machine(image)
            block=bytearray(0x1F0)
            for i,code in enumerate((0x671,0x1AA,0,0x670)):
                struct.pack_into('<H',block,8+2*i,code)
                struct.pack_into('<hh',block,0x68+4*i,24+16*i,112)
                struct.pack_into('<I',block,0x128+4*i,0xFF00FFFF)
            struct.pack_into('<I',block,0x1E8,4)
            uc.mem_write(GRID,bytes(block));t.run(uc,0x155BC)
            outputs.append(self.native);self.assertEqual(self.draws,[])
        self.assertEqual(*outputs)

    def test_reject_overflow_source_changes_and_occupied_cave(self):
        with self.assertRaises(ValueError):p.encode_row('Too long',3)
        bad=bytearray(self.base);bad[p.CODE_FILE]=1
        with self.assertRaisesRegex(ValueError,'occupied'):p.apply_patch(bytes(bad),self.original)
        bad=bytearray(self.base);bad[0x1908A4]^=1
        with self.assertRaisesRegex(ValueError,'already changed'):p.apply_patch(bytes(bad),self.original)

if __name__=='__main__':unittest.main()
