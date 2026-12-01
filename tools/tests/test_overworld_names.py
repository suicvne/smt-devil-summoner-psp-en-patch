#!/usr/bin/env python3
"""Execute native overworld composition/list loops and final raster vertices."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json,struct,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from unicorn import UC_HOOK_CODE
import patch_overworld_names as p
import test_menu_ui as t
from text_width_checks import report_pixel_overflows,check_width

class OverworldTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        base,_,_=t.options.apply_patch(cls.original)
        regdata=(p.r.REPO_ROOT/'game-data/regdata.bin').read_bytes()
        base,_=p.m.names.apply_patch(base,cls.original,regdata)
        base,_=p.m.apply_patch(base,cls.original)
        # Use the actual integration stack: isolated overworld tests previously
        # left other routines absent and missed their overwritten delay slots.
        import patch_menu_help as help_patch
        import patch_config_text as config
        import patch_shop_item_names as shop
        import patch_inventory_names as inventory
        base,_,_=help_patch.apply_patch(base,cls.original,regdata)
        base,_=p.loc.grid.apply_patch(base,cls.original)
        base,_=config.apply_patch(base,cls.original)
        base,_=shop.apply_patch(base,cls.original,regdata)
        base,_=inventory.apply_patch(base,cls.original,regdata)
        cls.base,_=p.loc.apply_patch(base,cls.original)
        cls.patched,cls.report=p.apply_patch(cls.base,cls.original)
        cls.entries=p.load_entries(cls.original)
    def machine(self,image=None):
        uc=t.machine(image or self.patched)
        uc.mem_write(p.CITY,struct.pack('<6H',0xF2C,0x977,0,0xCE4,0xDF1,0))
        uc.mem_write(t.BASE+0xEC14C,struct.pack('<ff',72,24))
        self.clear(uc)
        return uc
    @staticmethod
    def clear(uc):
        t.clear_queue(uc)
        # Native initialization reserves slots 0/1 for two blank glyphs.
        for _ in range(2):t.run(uc,0x9EEA8,(0,0,0,10,0xffffffff,1,0))
    @staticmethod
    def rect(raw):return tuple(struct.unpack_from('<h',raw,o)[0] for o in (4,6,14,26))
    @staticmethod
    def expected(text,x=84,y=226,color=0xffffffff):
        out=[]
        for c in text:
            if c=='—':out.append((x,y,9,0,0x1c,color));x+=15
            else:
                if c!=' ':out.append((x,y,9,0x5252,t.CODES[c],color))
                x+=t.advance(c)
        return out
    def rows(self,uc):return [(a[0],a[1],a[2],a[3],a[6],a[7]) for a in t.queued(uc)[2:]]
    def execute(self,uc,elf,args=(),stop=None,skip=()):
        ptrs=[]
        def hook(uc,address,size,data):
            if address==t.BASE+0x2b70:
                ptr=0x08E00000+len(ptrs)*128;ptrs.append(ptr);t.reg(uc,2,ptr);uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
            elif stop and address==t.BASE+stop:uc.emu_stop()
            elif address-t.BASE in skip:uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        h=uc.hook_add(UC_HOOK_CODE,hook)
        try:
            if stop:
                t.reg(uc,29,t.STACK);t.reg(uc,31,t.STOP);uc.emu_start(t.BASE+elf,t.STOP,count=250000)
                self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),t.BASE+stop)
            else:t.run(uc,elf,args)
        finally:uc.hook_del(h)
        return [bytes(uc.mem_read(ptr,108)) for ptr in (ptrs[2:] if elf==0x9F300 else ptrs)]
    def banner(self,uc,ident):
        self.clear(uc);uc.mem_write(p.STATE+0x10,struct.pack('<I',ident))
        return self.execute(uc,0xA3678,stop=0xA380C,skip=(0xA3F90,))
    def destination_list(self,uc,ids,selection):
        self.clear(uc);uc.mem_write(p.STATE+0x4A8,struct.pack('<II',selection,len(ids)))
        uc.mem_write(p.STATE+0x4B0,struct.pack('<'+'I'*len(ids),*ids))
        return self.execute(uc,0xA4170)
    def test_all_six_banners_queue_and_final_vertices(self):
        uc=self.machine()
        for e in self.entries:
            backgrounds=self.banner(uc,e['id'])
            text='Hirasaki City — '+e['en']
            self.assertEqual(self.rows(uc),self.expected(text))
            glyphs=self.execute(uc,0x9F300)
            self.assertEqual(len(glyphs),len(text.replace(' ','')))
            # Banner background is the native parts2d blank strip at y224.
            rects=[self.rect(b) for b in backgrounds]
            self.assertEqual(rects,[(x,224,x+w,244) for x,w in [(76,64),(140,32),(172,32),(204,32),(236,32),(268,32),(300,8)]])
            self.assertEqual([struct.unpack_from('<h',b,0)[0] for b in backgrounds],[0,32,32,32,32,32,64])
            # Interior quads must not resample the bright left bevel (u<32).
            for b in backgrounds[1:-1]:
                self.assertEqual(struct.unpack_from('<h',b,10)[0],64)
            for b in glyphs:
                x0,y0,x1,y1=self.rect(b)
                self.assertTrue(76<=x0<x1<=308 and 226<=y0<y1<=244,self.rect(b))
                self.assertTrue(all(any(a<=x<c and y<=yy<z for a,y,c,z in rects) for x in range(x0,x1) for yy in range(y0,y1)),(self.rect(b),rects))
    def test_seven_availability_rows_every_selection_and_highlight(self):
        uc=self.machine()
        for row in struct.iter_unpack('<9i',self.original[p.AVAIL:p.AVAIL+252]):
            ids=list(row[:row.index(-1)])
            for selected in range(len(ids)):
                backgrounds=self.destination_list(uc,ids,selected)
                expect=[]
                for i,ident in enumerate(ids):expect+=self.expected(self.entries[ident]['en'],307,34+20*i,0xff01efe3 if i==selected else 0xffffffff)
                expect+=self.expected('Hirasaki City — Full Map')
                self.assertEqual(self.rows(uc),expect)
                glyphs=self.execute(uc,0x9F300)
                list_bg=backgrounds[:len(ids)*3]
                self.assertEqual(len(list_bg),len(ids)*3)
                for i in range(len(ids)):
                    parts=list_bg[i*3:i*3+3]
                    self.assertEqual([self.rect(b) for b in parts],[(300,32+20*i,364,52+20*i),(364,32+20*i,396,52+20*i),(396,32+20*i,404,52+20*i)])
                    self.assertEqual([struct.unpack_from('<i',b,88)[0] for b in parts],[0x46 if i==selected else 0x45]*3)
                    self.assertEqual([struct.unpack_from('<h',b,2)[0] for b in parts],[0]*3)
                    self.assertEqual([struct.unpack_from('<h',b,0)[0] for b in parts],[0,32,64])
                for b in glyphs:
                    x0,y0,x1,y1=self.rect(b)
                    if y0<200:
                        self.assertTrue(300<=x0<x1<=404,self.rect(b))
                        self.assertTrue(any(a<=x0 and c>=x1 and y<=y0 and z>=y1 for a,y,c,z in [self.rect(v) for v in list_bg]) or all(any(a<=x<c and y<=yy<z for a,y,c,z in [self.rect(v) for v in list_bg]) for x in range(x0,x1) for yy in range(y0,y1)),self.rect(b))
    def test_custom_city_and_district_preserved_and_queue_lifecycle(self):
        uc=self.machine();custom=struct.pack('<6H',0xF2C,0x977,0xDF1,0xCE4,0,0)
        uc.mem_write(p.CITY,custom);self.banner(uc,0)
        rows=self.rows(uc);native=[r[4] for r in rows if r[3]==0]
        self.assertEqual(native,[0xF2C,0x977,0xDF1,0x1C,0xCE4])
        self.assertEqual(bytes(uc.mem_read(p.CITY,12)),custom)
        before=bytes(uc.mem_read(t.QUEUE,256*36));self.execute(uc,0x9F300)
        self.assertEqual(bytes(uc.mem_read(t.QUEUE,256*36)),before)
        t.run(uc,0x9EFD0,(0,));self.assertEqual(len(t.queued(uc)),2)
    def test_source_tables_default_initializers_and_compass_unchanged(self):
        for a,z in [(p.TABLE,p.TABLE+50),(p.AVAIL,p.AVAIL+252),(0x74A84,0x74AC4),(0x9CE6C,0x9CE9C),(0x163D4,0x1670C),(0x17D900,0x17EB00),(0x172CB8,0x1786F8)]:
            self.assertEqual(self.patched[a:z],self.base[a:z])
    def test_existing_routine_delay_slots_preserved(self):
        import patch_inventory_names as inventory
        entries=inventory.names.load_entries((p.r.REPO_ROOT/'game-data/regdata.bin').read_bytes())
        code,_=inventory.build_code(entries)
        # The last delay slot follows generated code, not the allocation end.
        # Compaction may leave padding between it and the next cave.
        inventory_delay=inventory.CODE_FILE+len(code)-4
        boundaries=[(off,off+4) for off in (0x13F318,0x13FE84,0x14055C,0x140974)]
        boundaries.append((inventory_delay,inventory.CODE_LIMIT))
        for off,cave_start in boundaries:
            with self.subTest(offset=hex(off)):
                self.assertEqual(self.base[off:off+4],bytes(4))
                self.assertEqual(self.patched[off:off+4],self.base[off:off+4])
                caves=tuple((off if lo==cave_start else lo,hi) for lo,hi in p.CODE_CAVES)
                with patch.object(p,'CODE_CAVES',caves):
                    with self.assertRaisesRegex(ValueError,'executable delay slot'):
                        p.apply_patch(self.base,self.original)

    def test_real_vertex_allocator_preserves_caller_memory(self):
        # Do not mock 2B70: its patched return was the shared corruption path.
        # t3 is caller scratch and can contain a live name/data pointer.
        for active in (0,1):
            snapshots=[]
            for image in (self.base,self.patched):
                uc=t.machine(image)
                name=p.r.PLAYER_NAME_BUFFER_VMA
                contents=struct.pack('<8H',0xDC,0xDC,0,0,0,0,0,0)
                uc.mem_write(name,contents);t.reg(uc,11,name)
                uc.mem_write(p.r.PATCH_FLAG_VMA,struct.pack('<II',active,0))
                t.run(uc,0x2B70,(9,))
                self.assertEqual(bytes(uc.mem_read(name,len(contents))),contents)
                snapshots.append((t.reg(uc,2),bytes(uc.mem_read(p.r.PATCH_FLAG_VMA,8))))
            self.assertEqual(*snapshots)

    def test_banner_avoids_released_persistent_slots(self):
        for released in ((0,), (1,), (0,1)):
            for custom in (False, True):
                with self.subTest(released=released, custom=custom):
                    uc=self.machine()
                    for slot in released:t.run(uc,0x9EFA0,(slot,))
                    reserved=bytes(uc.mem_read(t.QUEUE,72))
                    if custom:uc.mem_write(p.CITY,struct.pack('<3H',0xF2C,0x977,0xDF1))
                    uc.mem_write(p.STATE+0x10,struct.pack('<I',0))
                    # banner() resets the slots, so execute without that helper.
                    self.execute(uc,0xA3678,stop=0xA380C,skip=(0xA3F90,))
                    self.assertEqual(bytes(uc.mem_read(t.QUEUE,72)),reserved)
                    self.assertGreater(len(t.queued(uc)),2)
                    for _ in range(3):t.run(uc,0x9EFD0)
                    self.assertEqual(bytes(uc.mem_read(t.QUEUE,72)),reserved)
                    self.assertFalse(any(row[4]!=0xffffffff for row in struct.iter_unpack('<9I',uc.mem_read(t.QUEUE+72,252*36))))

    def test_transient_queue_full_returns_failure_without_reserved_write(self):
        uc=self.machine()
        t.run(uc,0x9EFA0,(0,));t.run(uc,0x9EFA0,(1,))
        for slot in range(2,254):uc.mem_write(t.QUEUE+slot*36+16,bytes(4))
        before=bytes(uc.mem_read(t.QUEUE,256*36))
        t.run(uc,p.TRANSIENT_QUEUE_FILE-128,(84,226,t.CODES['H'],9,0xffffffff,1,p.m.QUEUE_TAG))
        self.assertEqual(t.reg(uc,2),0xffffffff)
        self.assertEqual(bytes(uc.mem_read(t.QUEUE,256*36)),before)

    def test_guard_retired_queue_handler_requires_redirect(self):
        source=bytearray(self.base)
        struct.pack_into('<I',source,p.r.FNAME_SETUP_TABLE_FILE,p.r.ORIGINAL_FNAME_HANDLER_ELF)
        with self.assertRaisesRegex(ValueError,'still reachable'):
            p.apply_patch(bytes(source),self.original)

    def test_guard_exact_baseline_exceptions(self):
        expected=dict(context='known',pixels=41,limit=40,overflow=1)
        with report_pixel_overflows(allowed=[expected]) as issues:
            check_width(41,40,'known');self.assertEqual(issues,[expected])
            with self.assertRaisesRegex(ValueError,'exact baseline'):check_width(42,40,'known')
            with self.assertRaisesRegex(ValueError,'exact baseline'):check_width(41,40,'new')

    def test_guard_occupied_and_source_and_geometry(self):
        with self.assertRaisesRegex(ValueError,'occupied'):p.apply_patch(self.patched,self.original)
        c=json.loads(p.CATALOG.read_text());c['entries'][0]['en']='W'*30
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'names.json';path.write_text(json.dumps(c))
            with report_pixel_overflows(),self.assertRaisesRegex(ValueError,'full quad'):p.load_entries(self.original,path)

if __name__=='__main__':unittest.main()
