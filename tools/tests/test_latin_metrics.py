"""Execute the actual shared MIPS metric lookups and drawing wrapper."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import unittest
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_PC
import patch_dialogue_reroute as r
import test_menu_ui as cpu
from text_width_checks import check_width, report_pixel_overflows


class MetricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=r.DEFAULT_INPUT.read_bytes()
        cls.patched,_,_=cpu.options.apply_patch(cls.original)

    def test_all_lookup_codes_and_register_contract(self):
        uc=cpu.machine(self.patched)
        for code in [*range(256),0x671,0x8000,0xFFFFFFFF]:
            for index in [*range(4,26)]:cpu.reg(uc,index,0x100+index)
            cpu.run(uc,r.ADVANCE_HELPER_ELF,(91,62,5,code))
            box=cpu.BOUNDS.get(code)
            self.assertEqual(cpu.reg(uc,2),box[2]-box[0]+1 if box else 8)
            self.assertEqual([cpu.reg(uc,i) for i in range(4,8)],[91,62,5,code])
            for i in range(8,26):self.assertEqual(cpu.reg(uc,i),0x100+i)
            self.assertEqual(cpu.reg(uc,29),cpu.STACK)

    def test_drawing_offsets_early_return_modes_and_full_cells(self):
        uc=cpu.machine(self.patched);calls=[];vertex=0x08E00000
        active={'emit':True}
        def hook(uc,address,size,data):
            if address!=r.LOAD_BASE+r.DRAW_ELF:return
            calls.append(tuple(cpu.reg(uc,i) for i in range(4,9)))
            self.assertEqual(struct.unpack('<I',uc.mem_read(r.PATCH_FLAG_VMA,4))[0],1)
            if active['emit']:
                uc.mem_write(r.PATCH_VERTEX_PTR_VMA,struct.pack('<I',vertex))
            # Simulate a clobbering native renderer/early return. Wrapper must
            # clear state and restore its stack/return even with no vertex.
            for i in [*range(2,16),24,25]:cpu.reg(uc,i,0xCAFE0000+i)
            uc.reg_write(UC_MIPS_REG_PC,cpu.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,hook)
        for mode in (0,1):
            uc.mem_write(r.COMPOSITOR_MODE_VMA,struct.pack('<I',mode))
            for active['emit'] in (False,True):
                for code in [*range(97),0x671,0x8000,0xFFFFFFFF]:
                    before=bytes(range(108));uc.mem_write(vertex,before)
                    cpu.run(uc,r.WIDTH_WRAPPER_ELF,(91,62,5,code,0xFFEEDDCC))
                    box=cpu.BOUNDS.get(code);offset=1-box[0] if box else 0
                    self.assertEqual(calls[-1],(91+offset,62,5,code,0xFFEEDDCC))
                    self.assertEqual(bytes(uc.mem_read(vertex,108)),before)
                    self.assertEqual(struct.unpack('<I',uc.mem_read(r.PATCH_FLAG_VMA,4))[0],0)
                    self.assertEqual(cpu.reg(uc,29),cpu.STACK)
        uc.hook_del(handle)

    def test_cave_bounds_and_source_zeros(self):
        for start,items,limit in ((r.WIDTH_WRAPPER_FILE,r.build_width_wrapper(),r.VERTEX_HOOK_FILE),
                                  (r.ADVANCE_HELPER_FILE,r.build_advance_helper(),r.REPLAY_CAVE_FILE)):
            end=start+len(items)*4
            self.assertLessEqual(end,limit)
            self.assertEqual(self.original[start:end],bytes(end-start))
        self.assertEqual(self.patched[r.METRICS_TABLE_FILE:r.METRICS_TABLE_FILE+194],r.metrics_bytes())
        self.assertEqual(r.verify_advance_fixtures()[-1]['cursor_advance'],26)

    def test_pixel_reporting_is_explicit_and_scoped(self):
        with self.assertRaises(ValueError):check_width(84,75,'Repel Mind')
        with report_pixel_overflows() as issues:
            check_width(84,75,'Repel Mind')
            check_width(84,75,'Repel Mind')
        self.assertEqual(issues,[dict(context='Repel Mind',pixels=84,limit=75,overflow=9)])
        with self.assertRaises(ValueError):check_width(84,75,'Repel Mind')


if __name__=='__main__':unittest.main()
