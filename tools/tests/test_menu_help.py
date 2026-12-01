#!/usr/bin/env python3
"""Execute relocated native help/title/shop loops; intercept final glyph draws.

This validates CPU flow, coordinates and color, not PPSSPP visual output.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
from text_width_checks import report_pixel_overflows
import struct
import tempfile
import unittest
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_PC
import patch_menu_help as p
import test_menu_ui as t

REGDATA=0x08E00000
CHOICES=0x08EA0000


def expected(text,x,y,layer,color,step=16):
    start=x;out=[]
    for char in text:
        if char=='\n': x=start;y+=step;continue
        if char!=' ': out.append((x&0xFFFFFFFF,y&0xFFFFFFFF,layer,t.CODES[char],color))
        x+=t.advance(char)
    return out


class HelpTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()  # exercise known-overflow test-candidate catalogs
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        cls.regdata=(p.r.REPO_ROOT/'game-data/regdata.bin').read_bytes()
        base,_,_=t.options.apply_patch(cls.original)
        base,_=p.menu.names.apply_patch(base,cls.original,cls.regdata)
        cls.base,_=p.menu.apply_patch(base,cls.original)
        cls.patched,cls.patched_regdata,cls.report=p.apply_patch(cls.base,cls.original,cls.regdata)
        cls.entries=p.load_entries(cls.original,cls.regdata)['entries']

    def machine(self,image=None,regdata=None):
        uc=t.machine(image or self.patched)
        uc.mem_write(REGDATA,regdata or self.patched_regdata)
        uc.mem_write(t.BASE+0xEC14C,struct.pack('<ff',72.,24.))
        self.calls=[];self.native=[]
        def hook(uc,address,size,data):
            if address in (t.BASE+p.r.WIDTH_WRAPPER_ELF,t.BASE+p.r.DRAW_ELF):
                target=self.calls if address==t.BASE+p.r.WIDTH_WRAPPER_ELF else self.native
                target.append(tuple(t.reg(uc,i) for i in range(4,9)))
                # Caller-scratch clobbering catches accidental reliance on draw args.
                for i in list(range(2,16))+[24,25]: t.reg(uc,i,0xCAFE0000+i)
                uc.reg_write(UC_MIPS_REG_PC,t.reg(uc,31))
            elif address==t.BASE+0x2DE90:  # unrelated frame background preparation
                uc.reg_write(UC_MIPS_REG_PC,t.reg(uc,31))
        uc.hook_add(UC_HOOK_CODE,hook)
        return uc

    def help(self,uc,index,mode=0):
        sections=p.archive.aligned_sections(self.regdata)
        for section in (4,5,14):
            uc.mem_write(t.DATA_BASE+0x2F853C+section*4,struct.pack('<I',REGDATA+sections[section][0]))
        uc.mem_write(t.DATA_BASE+0x214F0,struct.pack('<HH',index,mode))
        uc.mem_write(t.DATA_BASE+0x76B90,struct.pack('<I',1))
        t.run(uc,0x3D610)

    def test_all_static_command_help_native_loop(self):
        uc=self.machine()
        for e in self.entries:
            if e.get('section') not in (4,5,14) or '<TRIANGLE>' in e['en']:continue
            self.calls.clear();self.native.clear()
            with self.subTest(index=e['index']):
                self.help(uc,e['index'],{4:2,5:1,14:0}[e['section']])
                self.assertEqual(self.calls,expected(e['en'],8,8,5,0xFFFFFFFF))
                self.assertEqual(self.native,[])
                self.assertEqual(t.reg(uc,29),t.STACK)

    def test_shop_description_wrapper_queue_and_replay(self):
        uc=self.machine()
        sections=p.archive.aligned_sections(self.regdata)
        uc.mem_write(t.DATA_BASE+0x2F853C+4*4,struct.pack('<I',REGDATA+sections[4][0]))
        for e in self.entries:
            if e.get('section')!=4:continue
            with self.subTest(item=e['index']):
                t.clear_queue(uc);self.calls.clear();self.native.clear()
                t.run(uc,0x92E7C,(e['index'],80,32))
                rows=t.queued(uc)
                want=expected(e['en'],80,32,6,0xFFFFFFFF,15)
                self.assertEqual([(q[0],q[1],q[2],q[6],q[7]) for q in rows],want)
                self.assertTrue(all(q[3]==p.menu.QUEUE_TAG for q in rows))
                t.run(uc,0x9F300)
                self.assertEqual(self.calls,expected(e['en'],8,8,6,0xFFFFFFFF,15))
                self.assertEqual(self.native,[])
                self.assertEqual(t.queued(uc),rows)  # native replay retains the frame queue
                t.run(uc,0x9EFD0)
                self.assertTrue(all(q[4]==0xFFFFFFFF for q in struct.iter_unpack('<9I',uc.mem_read(t.QUEUE+72,254*36))))
                self.assertEqual(t.reg(uc,29),t.STACK)

    def test_inventory_description_native_loop_all_item_spell_records(self):
        uc=self.machine()
        for e in self.entries:
            if e.get('section') not in (4,5):continue
            self.calls.clear();self.native.clear()
            t.run(uc,0x3EB54,(REGDATA+int(e['source_offset'],16),))
            self.assertEqual(self.calls,expected(e['en'],8,8,5,0xFFFFFFFF))
            self.assertEqual(self.native,[])
            self.assertEqual(t.reg(uc,29),t.STACK)

    def test_shop_description_untranslated_queue_matches_original(self):
        sections=p.archive.aligned_sections(self.regdata)
        outputs=[]
        for image,data in ((self.original,self.regdata),(self.patched,self.patched_regdata)):
            uc=self.machine(image,data);t.clear_queue(uc)
            uc.mem_write(t.DATA_BASE+0x2F853C+16,struct.pack('<I',REGDATA+sections[4][0]))
            t.run(uc,0x92E7C,(227,80,32))
            outputs.append(t.queued(uc))
        self.assertEqual(*outputs)

    def test_all_title_help_both_native_loops_and_fade(self):
        uc=self.machine()
        section=p.archive.aligned_sections(self.regdata)[30][0]
        for alpha in (0,127,255):
            for e in self.entries:
                if e.get('section')!=30:continue
                self.calls.clear();self.native.clear();index=e['index']
                # s7 is the relocated settings-page base; s2 is the section pointer.
                t.reg(uc,23,(t.DATA_BASE+0x76A05+0x8000)&0xFFFF0000);t.reg(uc,18,REGDATA+section)
                uc.mem_write(t.DATA_BASE+0x76A05,bytes([index if index<4 else 0,index-4 if index>=4 else 0]))
                uc.mem_write(t.DATA_BASE+0x76A14,bytes([alpha]))
                t.reg(uc,29,t.STACK);t.reg(uc,31,t.STOP)
                uc.emu_start(t.BASE+(0x13C48 if index<4 else 0x13F4C),t.BASE+0x1388C,count=20000)
                self.assertEqual(uc.reg_read(UC_MIPS_REG_PC),t.BASE+0x1388C)
                self.assertEqual(self.calls,expected(e['en'],-28,218,5,(alpha<<24)|0xFFFFFF))
                self.assertEqual(self.native,[])
                self.assertEqual(t.reg(uc,29),t.STACK)

    def test_shop_setup_replay_colors_and_clear(self):
        uc=self.machine()
        uc.mem_write(t.DATA_BASE+0x3F6E10,struct.pack('<I',CHOICES))
        entries=[e for e in self.entries if e['storage']=='eboot']
        for color in (0xFFFFFFFF,0xFF00FFFF,0xFF888888):
            uc.mem_write(CHOICES,bytes(256*20));want=[]
            for index,e in enumerate(entries):
                x,y=82,76+index*16
                t.run(uc,0x79834,(index+0x100,0xFFFFFFFF,0,p.menu.vma(int(e['source_offset'],16)),x,y,color))
                want+=expected(e['en'],x-72,y-24,6,color)
            before=bytes(uc.mem_read(CHOICES,256*20));self.calls.clear();self.native.clear()
            t.run(uc,0x799D8)
            self.assertEqual(self.calls,want);self.assertEqual(self.native,[])
            self.assertEqual(bytes(uc.mem_read(CHOICES,256*20)),before)
            self.assertEqual(t.reg(uc,29),t.STACK)
            # Native deletion by menu ID still clears all persistent pointers.
            for index in range(len(entries)): t.run(uc,0x79980,(index+0x100,))
            self.calls.clear();t.run(uc,0x799D8);self.assertEqual(self.calls,[])

    def test_untagged_help_and_item_description_preserve_native_path(self):
        # Untranslated confirmation and an inventory description use the same
        # glyph call: compare every native call with the original executable.
        for index,mode in ((11,0),(17,0),(227,2)):
            outputs=[]
            for image,data in ((self.original,self.regdata),(self.patched,self.patched_regdata)):
                uc=self.machine(image,data);self.help(uc,index,mode)
                outputs.append(list(self.native));self.assertEqual(self.calls,[])
            self.assertEqual(*outputs)

    def test_shop_untagged_glyph_replays_displaced_instructions(self):
        uc=self.machine();t.reg(uc,18,CHOICES)
        uc.mem_write(CHOICES+12,struct.pack('<HH',82,76))
        for glyph in (0,0x1B0,0x1000,0x1061,0x8000):
            t.reg(uc,3,glyph)
            uc.emu_start(t.BASE+p.SHOP_HOOK,t.BASE+p.SHOP_HOOK+8,count=100)
            self.assertEqual(t.reg(uc,3),76);self.assertEqual(t.reg(uc,2),82)

    def test_triangle_artwork_with_english_help(self):
        uc=self.machine();self.help(uc,45)
        self.assertEqual(self.native,[(8,8,5,0x671,0xFFFFFFFF)])
        entry=next(e for e in self.entries if e.get('section')==14 and e.get('index')==45)
        self.assertEqual(self.calls,expected(entry['en'].replace('<TRIANGLE>',''),24,8,5,0xFFFFFFFF))

    def test_real_chart_heading_and_result_consumers(self):
        uc=self.machine();uc.mem_write(t.DATA_BASE+0x3F6E10,struct.pack('<I',CHOICES))
        races=json.loads(p.SERVICE_CATALOG.read_text())['races']
        self.assertEqual(len({e['abbreviation'] for e in races}),len(races))
        for elf in (0x88220,0x882E8):
            for race in races:
                uc.mem_write(CHOICES,bytes(256*20));self.calls.clear();self.native.clear()
                t.run(uc,elf,(race['id'],100,100,0xFF00FFFF))
                t.run(uc,0x799D8)
                self.assertEqual(self.calls,expected(race['abbreviation'],28,76,6,0xFF00FFFF))
                self.assertEqual(self.native,[])
                width=max(t.ink_right(c[3],c[0]) for c in self.calls)-28
                self.assertEqual(max(0,width-24),
                                 {'MG':1,'UM':2,'WO':2,'HU':1}.get(race['abbreviation'],0))

    def test_source_bounds_and_cave_overlap_rejected(self):
        bad=bytearray(self.base);bad[p.CODE_FILE]=1
        with report_pixel_overflows(), self.assertRaisesRegex(ValueError,'occupied'):
            p.apply_patch(bytes(bad),self.original,self.regdata)
        catalog=json.loads(p.CATALOG.read_text())
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'bad.json'
            for mutation in ('long','source','dynamic'):
                bad=json.loads(json.dumps(catalog))
                if mutation=='long':bad['entries'][0]['en']='x'*43
                elif mutation=='source':bad['entries'][0]['source_hex']='00'*84
                else:
                    e=bad['entries'][0];e['index']=15;e['source_offset']=hex(0x29210+15*84)
                path.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):p.load_entries(self.original,self.regdata,path)


if __name__=='__main__': unittest.main()
