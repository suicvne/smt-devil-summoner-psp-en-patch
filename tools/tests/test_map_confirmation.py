#!/usr/bin/env python3
"""Execute the map prompt's actual source copies, input branches and queue replay."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct,unittest
from unicorn import UC_HOOK_CODE
from text_width_checks import report_pixel_overflows
import test_menu_ui as t
import test_menu_help as h
import test_enemy_comp as comp
import patch_map_confirmation as p
_SETUP=comp.CompTests.setUpClass.__func__
STATE=t.DATA_BASE+0x4098E0

class MapConfirmationTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        baseline=type('Baseline',(),{});_SETUP(baseline)
        cls.original=baseline.original;cls.base=baseline.patched
        cls.patched,cls.report=p.apply_patch(cls.base,cls.original)
    machine=h.HelpTests.machine
    patched_regdata=b'\0'

    def execute_prompt(self,uc,selected=0,action=None):
        t.clear_queue(uc)
        uc.mem_write(STATE,struct.pack('<I',9))
        uc.mem_write(STATE+0x4A8,struct.pack('<I',selected))
        uc.mem_write(STATE+0x4C8,struct.pack('<I',0x1234))
        t.reg(uc,21,(STATE+0x8000)&~65535);t.reg(uc,29,t.STACK)
        events=[]
        def hook(uc,address,size,data):
            if address==t.BASE+0xA2760:uc.emu_stop();return
            if address in (t.BASE+0xC84,t.BASE+0xCB8,t.BASE+0xA0028,t.BASE+0x74D54,t.BASE+0x64BC,t.BASE+0x6208):
                arg=t.reg(uc,4)
                if address==t.BASE+0xC84:result=int((action=='confirm' and arg==0x2000) or (action=='cancel' and arg==0x4000))
                elif address==t.BASE+0xCB8:result=int(action=='toggle' and arg==0x10)
                else:result=0;events.append((address-t.BASE,arg))
                t.reg(uc,2,result);uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,hook)
        uc.emu_start(t.BASE+0xA2A0C,t.STOP,count=100000);uc.hook_del(handle)
        self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),t.BASE+0xA2760)
        self.assertEqual(t.reg(uc,29),t.STACK)
        # Prove the real native source was copied, not injected as a translated
        # pointer fixture. All source bytes stay native in the patched image.
        self.assertEqual(bytes(uc.mem_read(t.STACK+0x20,30)),self.original[0x178674:0x178692])
        self.assertEqual(bytes(uc.mem_read(t.STACK+0x40,8)),self.original[0x178694:0x17869C])
        self.assertEqual(bytes(uc.mem_read(t.STACK+0x50,6)),self.original[0x17869C:0x1786A2])
        return t.queued(uc),events,struct.unpack('<I',uc.mem_read(STATE,4))[0]

    def test_both_map_choices_actual_copy_and_replay(self):
        for selected in (0,1):
            uc=self.machine();rows,events,state=self.execute_prompt(uc,selected)
            expected=[]
            for text,x,y,color in [('Someone is here. Talk?',134,104,0xFFFFFFFF),('Yes',306,137,0xFF01EFE3 if selected==0 else 0xFFFFFFFF),('No',306,153,0xFF01EFE3 if selected==1 else 0xFFFFFFFF)]:
                expected+=h.expected(text,x,y,9,color)
            self.assertEqual([(r[0],r[1],r[2],r[6],r[7]) for r in rows],expected)
            self.assertTrue(all(r[3]==p.m.QUEUE_TAG for r in rows))
            t.run(uc,0x9F300)
            self.assertEqual(self.calls,[(x-72,y-24,z,c,color) for x,y,z,c,color in expected])
            self.assertEqual(self.native,[])
            self.assertEqual(state,9)
            t.run(uc,0x9EFD0)
            self.assertTrue(all(r[4]==0xFFFFFFFF for r in struct.iter_unpack('<9I',uc.mem_read(t.QUEUE+72,254*36))))

    def test_old_candidate_reproduces_distinct_native_map_source(self):
        uc=self.machine(self.base);rows,_,_=self.execute_prompt(uc)
        self.assertTrue(all(r[3]==0 for r in rows))
        prompt=list(struct.unpack('<14H',self.original[0x178674:0x178690]))
        self.assertEqual([r[6] for r in rows[:14]],prompt)
        # These are not the regdata-atlas codes used by the working grid prompt.
        self.assertNotEqual(self.original[0x178674:0x178690],self.original[0x1908A4:0x1908C0])

    def test_selection_confirm_cancel_keep_native_results(self):
        for selected in (0,1):
            for action in ('toggle','confirm','cancel'):
                outputs=[]
                for image in (self.base,self.patched):
                    uc=self.machine(image);_,events,state=self.execute_prompt(uc,selected,action)
                    outputs.append((events,state,bytes(uc.mem_read(STATE+0x4A8,4))))
                self.assertEqual(*outputs)

    def test_native_sources_working_prompt_and_shared_renderer_unchanged(self):
        for lo,hi in [(0x178674,0x1786A2),(0x190888,0x1908C0),(p.m.CODE_FILE,p.m.CODE_LIMIT),(0x156F0+128,0x156F0+132)]:
            self.assertEqual(self.patched[lo:hi],self.base[lo:hi])

if __name__=='__main__':unittest.main(verbosity=2)
