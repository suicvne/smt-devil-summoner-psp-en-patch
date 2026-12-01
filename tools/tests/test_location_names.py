#!/usr/bin/env python3
"""Execute native compass copy/render and map-title loops after PSP relocation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
import struct
import tempfile
import unittest
from pathlib import Path
from unicorn import UC_HOOK_CODE
import patch_location_names as p
import test_menu_help as h
import test_menu_ui as t
from text_width_checks import report_pixel_overflows

class LocationTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        base,_,_=t.options.apply_patch(cls.original)
        cls.patched,cls.report=p.apply_patch(base,cls.original)
        cls.patched_regdata=bytes(1)
        cls.entries=p.load_entries(cls.original)
    machine=h.HelpTests.machine

    def compass(self,uc,offset,mode=0,floor=0):
        coords=t.DATA_BASE+0x15FB0
        uc.mem_write(t.DATA_BASE+0x15FBC,struct.pack('<I',t.STACK+0x100))
        uc.mem_write(t.STACK+0x100,bytes([mode]))
        label=t.DATA_BASE+0x378704
        uc.mem_write(label-4,b'BEFORE!!AFTER!!!!')
        t.run(uc,0x16354,(0,t.BASE+offset-128,floor))
        self.assertEqual(bytes(uc.mem_read(label,8)),self.original[offset:offset+8])
        self.assertEqual(bytes(uc.mem_read(label-4,4)),b'BEFO')
        self.assertEqual(bytes(uc.mem_read(label+8,4)),b'R!!!')
        self.prepare(uc)
        x=8*uc.mem_read(coords,1)[0]+14
        t.run(uc,0x1670C,(label,))
        return x,24+8*(1,9,23)[mode]

    def prepare(self,uc):
        _,labels=p.build_main(self.entries);_,back=p.build_background(labels)
        def skip(uc,address,size,data):
            if address==t.BASE+0x16450:uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,skip)
        try:t.run(uc,back['prepare'])
        finally:uc.hook_del(handle)

    def map_title(self,uc,index):
        for reg,value in ((16,0),(17,96),(18,t.BASE+0x17D900-128),(21,(t.DATA_BASE+0x76D6A+0x8000)&0xFFFF0000)):
            t.reg(uc,reg,value)
        uc.mem_write(t.DATA_BASE+0x76D6A,struct.pack('<H',index))
        t.reg(uc,29,t.STACK)
        def stop(uc,address,size,data):
            if address==t.BASE+0x48CD0:uc.emu_stop()
        handle=uc.hook_add(UC_HOOK_CODE,stop)
        uc.emu_start(t.BASE+0x48C94,t.STOP,count=100000)
        uc.hook_del(handle)
        self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),t.BASE+0x48CD0)
        self.assertEqual(t.reg(uc,16),4)

    def test_all_144_compass_records_all_positions(self):
        uc=self.machine()
        for e in self.entries:
            for value in e['source_offsets']:
                for mode in range(3):
                    self.calls.clear();self.native.clear()
                    floor=int.from_bytes(self.original[int(value,16)-2:int(value,16)-1],'little',signed=True)
                    x,y=self.compass(uc,int(value,16),mode,floor)
                    self.assertEqual(self.calls,h.expected(p.layout(e,floor)[0],x,y,4,0xFFFFFFFF))
                    self.assertEqual(self.native,[])
                    self.assertEqual(t.reg(uc,29),t.STACK)
                    self.assertTrue(all(c[0]+72+16<=406 and c[1]+24+16<=272 for c in self.calls))

    def test_all_144_map_title_records(self):
        uc=self.machine()
        for e in self.entries:
            for value in e['source_offsets']:
                self.calls.clear();self.native.clear()
                self.map_title(uc,(int(value,16)-0x17D902)//32)
                self.assertEqual(self.calls,h.expected(e['en'],96,19,5,0xFFFFFFFF))
                self.assertEqual(self.native,[])
                self.assertTrue(all(c[0]+16<=224 for c in self.calls))

    def test_unknown_compass_preserves_native_four_calls(self):
        outputs=[]
        for image in (self.original,self.patched):
            uc=self.machine(image)
            uc.mem_write(t.DATA_BASE+0x15FBC,struct.pack('<I',t.STACK+0x100))
            uc.mem_write(t.STACK+0x100,b'\0')
            uc.mem_write(t.STACK+0x200,struct.pack('<4H',1,2,3,4))
            t.run(uc,0x1670C,(t.STACK+0x200,))
            self.assertEqual(self.calls,[]);outputs.append(self.native)
        # Unknown names retain the original four-cell position and glyphs.
        self.assertEqual(outputs[1],outputs[0])
        self.assertEqual(len(outputs[0]),4)

    def test_source_records_and_copy_unchanged(self):
        self.assertEqual(self.patched[0x17D900:0x17EB00],self.original[0x17D900:0x17EB00])
        self.assertEqual(self.patched[0x163D4:0x1642C],self.original[0x163D4:0x1642C])

    def rendered(self,image,mode,elf,args=(),entry=None,floor=0):
        """Run 6208 and 2BE0; replace only the draw-record allocator."""
        if not hasattr(self,'_rendered_machines'):self._rendered_machines={}
        key=p.r.sha256(image)
        if key not in self._rendered_machines:self._rendered_machines[key]=t.machine(image)
        uc=self._rendered_machines[key];ptrs=[]
        uc.mem_write(t.DATA_BASE+0x15FBC,struct.pack('<I',t.STACK+0x100))
        uc.mem_write(t.STACK+0x100,bytes([mode]))
        def allocate(uc,address,size,data):
            if address==t.BASE+0x2B70:
                ptr=0x08E00000+len(ptrs)*128;ptrs.append(ptr)
                t.reg(uc,2,ptr);uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        if entry is not None:
            uc.mem_write(p.LABEL_VMA,bytes.fromhex(entry['source_hex']))
            uc.mem_write(p.FLOOR_VMA,bytes([floor&255]))
            self.prepare(uc)
        handle=uc.hook_add(UC_HOOK_CODE,allocate)
        try:t.run(uc,elf,args)
        finally:uc.hook_del(handle)
        self.assertEqual(t.reg(uc,29),t.STACK)
        return [bytes(uc.mem_read(ptr,108)) for ptr in ptrs]

    @staticmethod
    def rect(raw):
        return tuple(struct.unpack_from('<h',raw,off)[0] for off in (4,6,14,26))

    def test_compass_background_geometry_all_positions(self):
        for mode in range(3):
            for e in self.entries:
                for floor in (0,1):
                    text,width=p.layout(e,floor);extra=width-64
                    rows=self.rendered(self.patched,mode,0x16450,entry=e,floor=floor)
                    rects=[self.rect(row) for row in rows]
                    self.assertEqual(len(rows),27 if extra else 18)
                    self.assertEqual(min(r[0] for r in rects),326-extra)
                    self.assertEqual(max(r[2] for r in rects),406)
                    self.assertTrue(all(0<=x0<x1<=480 and 0<=y0<y1<=272 for x0,y0,x1,y1 in rects))
                    if extra:
                        for i in range(0,27,3):
                            left,tile,right=rows[i:i+3]
                            self.assertEqual(struct.unpack_from('<h',tile,0)[0],8)
                            self.assertEqual(struct.unpack_from('<h',tile,10)[0],8+extra)
                            self.assertEqual(self.rect(tile)[2]-self.rect(tile)[0],extra)
                            self.assertEqual(self.rect(tile)[0],self.rect(left)[0]+72)
                            self.assertEqual(self.rect(tile)[2],self.rect(right)[0])
                    y=48+8*(1,9,23)[mode]
                    for yy in range(y,y+32):
                        for xx in range(326-extra,406):
                            self.assertTrue(any(x0<=xx<x1 and y0<=yy<y1 for x0,y0,x1,y1 in rects))

    def test_all_names_final_screen_quads_fit_panel(self):
        for mode in range(3):
            for e in self.entries:
                for floor in (0,1):
                    text,width=p.layout(e,floor)
                    rows=self.rendered(self.patched,mode,0x1670C,(p.LABEL_VMA,),entry=e,floor=floor)
                    self.assertEqual(len(rows),len(text.replace(' ','').replace('\n','')))
                    for raw in rows:
                        x0,y0,x1,y1=self.rect(raw)
                        self.assertTrue(390-width<=x0<x1<=406,(e['en'],floor,self.rect(raw)))
                        self.assertIn(y0,(48+8*(1,9,23)[mode],64+8*(1,9,23)[mode]))
                        self.assertEqual(y1-y0,16)

    def test_floor_formatter_all_signed_byte_values(self):
        uc=self.machine();e=next(e for e in self.entries if e['en']=='Library')
        _,labels=p.build_main(self.entries);_,fl=p.build_floor(labels)
        for mode in range(3):
            for floor in range(-128,128):
                self.compass(uc,int(e['source_offsets'][0],16),mode,floor)
                self.calls.clear();self.native.clear()
                t.run(uc,fl['floor'],(floor,))
                text=('B'+str(-floor)+'F' if floor<0 else str(floor)+'F') if floor else ''
                self.assertEqual(self.calls,h.expected(text,262,40+8*(1,9,23)[mode],4,0xFFFFFFFF),(mode,floor))
                self.assertEqual(self.native,[])
                self.assertEqual(t.reg(uc,29),t.STACK)

    def test_reported_examples_use_original_width(self):
        entries={e['en']:e for e in self.entries}
        self.assertEqual(p.layout(entries['Yarai Ginza'],0),('Yarai\nGinza',64))
        self.assertEqual(p.layout(entries['Library'],1),('Library',64))

    def test_guard_occupied_cave(self):
        with self.assertRaisesRegex(ValueError,'occupied'):p.apply_patch(self.patched,self.original)

    def test_guard_width_is_unconditionally_strict(self):
        data=json.loads(p.CATALOG.read_text());data['entries'][0]['en']='W'*25
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'catalog.json';path.write_text(json.dumps(data))
            with report_pixel_overflows(),self.assertRaisesRegex(ValueError,'full quad'):p.load_entries(self.original,path)

if __name__=='__main__':unittest.main()
