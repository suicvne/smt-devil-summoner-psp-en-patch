import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

#!/usr/bin/env python3
import json,struct,unittest
from text_width_checks import report_pixel_overflows
from unicorn import UC_HOOK_CODE
import patch_enemy_comp as p
import patch_auto_equip as auto
import test_menu_help as h
import test_menu_ui as t
import test_battle_results as results
_RESULTS_SETUP=results.ResultsTests.setUpClass.__func__

class CompTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        baseline=type('Baseline',(),{})
        _RESULTS_SETUP(baseline)
        cls.original=baseline.original;cls.base=baseline.patched;cls.regdata=baseline.regdata
        reg=bytearray(cls.regdata)
        for e in p.help_patch.load_entries(cls.original,cls.regdata)['entries']:
            if e['storage']=='regdata':
                off=int(e['source_offset'],16);reg[off:off+84]=p.help_patch.encoded_record(e)
        cls.patched,cls.patched_regdata,cls.report=p.apply_patch(cls.base,cls.original,bytes(reg),cls.regdata)
        cls.patched,cls.auto_report=auto.apply_patch(cls.patched,cls.original,cls.regdata)
        cls.entries=json.loads(p.CATALOG.read_text())['entries']
    machine=h.HelpTests.machine

    def prepare(self,uc,data,index,color=0,speed=0):
        section=p.help_patch.archive.aligned_sections(data)[19][0]
        uc.mem_write(p.DATA_BASE+0x3EC09C,struct.pack('<I',h.REGDATA+section))
        uc.mem_write(p.COUNT-3,bytes(6));uc.mem_write(p.BUFFER,bytes(512))
        uc.mem_write(p.DATA_BASE+0x219AD,bytes([color]))
        uc.mem_write(p.DATA_BASE+0x219B2,struct.pack('<H',1))
        uc.mem_write(p.DATA_BASE+0x219B5,b'\0')  # omit unrelated PLAYER/ENEMY title draw
        uc.mem_write(p.DATA_BASE+0x15FAC,struct.pack('<H',speed<<8))

    def message(self,uc,index):
        snapshots=[]
        for frame in range(240):
            t.run(uc,0x6C26C,(index,))
            count=uc.mem_read(p.COUNT,1)[0]
            snapshots.append(bytes(uc.mem_read(p.BUFFER,count*8)))
            if t.reg(uc,2)==255:break
        else:self.fail('COMP message failed to finish')
        self.assertLessEqual(count,64)
        self.calls.clear();self.native.clear();t.run(uc,0x6C028)
        return snapshots,list(self.calls),list(self.native)

    def test_all_enemy_responses_native_timing_queue_and_replay(self):
        uc=self.machine()
        for e in self.entries:
            with self.subTest(index=e['index']):
                self.prepare(uc,self.patched_regdata,e['index'])
                frames,calls,native=self.message(uc,e['index'])
                text=e['en'].replace('<WAIT>','')
                self.assertEqual(calls,h.expected(text,154,16,5,0xFFFFFFFF))
                self.assertEqual(native,[])
                self.assertTrue(all(x+72+p.r.glyph_draw_offset(c)+16<=402 for x,y,l,c,col in calls))
                # Slowest native timing is separately checked below. Default
                # speed pauses 24 frames per control; final call consumes END.
                self.assertEqual(len(frames),24*e['en'].count('<WAIT>')+1)
                self.assertEqual(t.reg(uc,29),t.STACK)

    def test_message_253_each_dot_and_all_timing_speeds_colors(self):
        for speed,delay in enumerate((24,40,64,32)):
            for color in (0,3,4,5):
                uc=self.machine();self.prepare(uc,self.patched_regdata,253,color,speed)
                frames,calls,native=self.message(uc,253)
                self.assertEqual(len(frames),delay*3+1)
                self.assertEqual(len(frames[0])//8,len('You dare flee.'))
                self.assertEqual(len(frames[delay])//8,len('You dare flee..'))
                self.assertEqual(len(frames[delay*2])//8,len('You dare flee...'))
                palette=struct.unpack('<I',uc.mem_read(p.DATA_BASE+0x219B8+color*4,4))[0]
                self.assertEqual(calls,h.expected('You dare flee...',154,16,5,palette))
                # Per-frame replay leaves the complete persistent queue intact.
                before=bytes(uc.mem_read(p.BUFFER,512));t.run(uc,0x6C028)
                self.assertEqual(before,bytes(uc.mem_read(p.BUFFER,512)))

    def test_player_allied_messages_unchanged_for_all_252_ids(self):
        # Compare original bodies, timing progress, coordinates, glyphs/colors
        # through the actual shared reader, queue and replay for every ID.
        old=self.machine(self.base,self.regdata);new=self.machine()
        for index in range(252):
            with self.subTest(index=index):
                self.prepare(old,self.regdata,index);a=self.message(old,index)
                self.prepare(new,self.patched_regdata,index);b=self.message(new,index)
                self.assertEqual(a,b)
        self.assertEqual(self.patched_regdata[0x2D480:0x2D480+252*2],self.regdata[0x2D480:0x2D480+252*2])
        self.assertEqual(self.patched_regdata[0x2D880:0x2EA58],self.regdata[0x2D880:0x2EA58])
        self.assertEqual(self.patched_regdata[0x2F2AA:0x2F330],self.regdata[0x2F2AA:0x2F330])

    def test_player_comp_existing_fixed_status_record_preserved(self):
        import patch_eboot_fixed_messages as f
        # The previously translated player COMP status is in a different
        # fixed-message table. Both its bytes and its renderer remain unchanged.
        entries=f.parse_translation_file(p.r.REPO_ROOT/'translated/eboot/fixed_messages.json')
        rebuilt,log=f.apply_patch(self.original,entries)
        f.verify_records(self.patched,log)
        self.assertEqual(self.base[0x6C3FC+128:0x6C470+128],self.patched[0x6C3FC+128:0x6C470+128])

    def test_auto_equip_duplicate_description_and_heading_loop(self):
        uc=self.machine()
        section=p.help_patch.archive.aligned_sections(self.regdata)[27][0]
        uc.mem_write(t.DATA_BASE+0x2F853C+27*4,struct.pack('<I',h.REGDATA+section))
        t.run(uc,0x3EC30,(33,0,0))
        self.assertEqual(self.calls,h.expected('Equip everything automatically.',8,8,5,0xFFFFFFFF))
        self.assertEqual(self.native,[])
        self.calls.clear();self.native.clear()
        # Exact stack copy and six-cell native loop from the equipment screen.
        uc.mem_write(t.STACK+0x20,self.original[auto.SOURCE:auto.SOURCE+12])
        t.reg(uc,29,t.STACK);t.reg(uc,31,t.STOP)
        def stop(uc,address,size,data):
            if address==t.BASE+0x2EFEC:uc.emu_stop()
        handle=uc.hook_add(UC_HOOK_CODE,stop)
        uc.emu_start(t.BASE+0x2EFB8,t.STOP,count=10000);uc.hook_del(handle)
        self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),t.BASE+0x2EFEC)
        self.assertEqual(self.calls,h.expected('Auto Equip',193,66,5,0xFFFFFFFF))
        self.assertEqual(self.native,[])
        self.assertEqual(self.patched[auto.SOURCE:auto.SOURCE+12],self.original[auto.SOURCE:auto.SOURCE+12])

    def test_main_equipment_screen_empty_slot_description(self):
        # Native call 0x43F18 (main equipment/auto-equip screen's empty-slot
        # description) passes section-27 index 38 to the same shared renderer
        # already proven correct for indices 32/33.
        uc=self.machine()
        section=p.help_patch.archive.aligned_sections(self.regdata)[27][0]
        uc.mem_write(t.DATA_BASE+0x2F853C+27*4,struct.pack('<I',h.REGDATA+section))
        t.run(uc,0x3EC30,(38,0,0))
        self.assertEqual(self.calls,h.expected('Nothing equipped.',8,8,5,0xFFFFFFFF))
        self.assertEqual(self.native,[])

    def test_untouched_section27_native_fallback(self):
        outputs=[]
        for image,data in ((self.base,self.regdata),(self.patched,self.patched_regdata)):
            uc=self.machine(image,data);section=p.help_patch.archive.aligned_sections(data)[27][0]
            uc.mem_write(t.DATA_BASE+0x2F853C+27*4,struct.pack('<I',h.REGDATA+section))
            t.run(uc,0x3EC30,(34,0,0));outputs.append((self.calls,self.native))
        self.assertEqual(*outputs)

    def test_guard_occupied_padding(self):
        with self.assertRaisesRegex(ValueError,'padding occupied'):
            p.apply_patch(self.patched,self.original,self.regdata,self.regdata)

if __name__=='__main__':unittest.main(verbosity=2)
