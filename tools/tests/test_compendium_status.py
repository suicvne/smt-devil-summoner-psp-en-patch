#!/usr/bin/env python3
"""Execute complete native detail pages, shared helpers and final glyph geometry."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json, struct, unittest
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_F12, UC_MIPS_REG_F13
import patch_demon_analysis as p
import test_demon_analysis as base
import test_menu_help as h
import test_menu_ui as t

class CompendiumStatusTests(unittest.TestCase):
    # Share image composition without inheriting/recounting the older tests.
    setUpClass = base.AnalysisTests.__dict__['setUpClass']
    machine = base.AnalysisTests.machine
    setup_machine = base.AnalysisTests.setup_machine
    RECORD, STATE = h.REGDATA+0x50000, h.REGDATA+0x60000

    def page(self,uc,page,demon=122,skills=(9,0,46,143,160,223,0),hp=99,tick=0):
        record=bytearray(68)
        struct.pack_into('<I',record,4,hp);struct.pack_into('<H',record,0x10,demon)
        record[0x34:0x3b]=bytes(skills);record[0x2c:0x32]=bytes([10,20,30,40,50,60])
        uc.mem_write(self.RECORD,bytes(record));uc.mem_write(self.STATE,bytes(0x4000))
        uc.mem_write(t.DATA_BASE+0x3f6e10,struct.pack('<I',self.STATE))
        uc.mem_write(self.STATE+0x2fac,struct.pack('<I',page))
        uc.mem_write(self.STATE+0x2fa8,struct.pack('<I',tick))
        self.calls.clear();self.native.clear();events=[]
        def capture(uc,address,size,data):
            pc=address-t.BASE
            if pc==0x7178c:
                # Supply metadata normally populated by the portrait loader.
                for reg in (4,5):uc.mem_write(t.reg(uc,reg),struct.pack('<I',128))
            elif pc in (0x6208,0x62f4):
                events.append((pc,bytes(uc.mem_read(t.reg(uc,4),24)),t.reg(uc,5),uc.reg_read(UC_MIPS_REG_F12),uc.reg_read(UC_MIPS_REG_F13)))
            elif pc==0x2bc70:events.append((pc,tuple(t.reg(uc,i) for i in range(4,9))))
            elif pc==0x2ca50:events.append((pc,bytes(uc.mem_read(t.reg(uc,4),12))))
            else:return
            uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,capture)
        try:t.run(uc,0x865b8,(self.RECORD,0,2))
        finally:uc.hook_del(handle)
        self.assertEqual(t.reg(uc,29),t.STACK)
        self.assertEqual(bytes(uc.mem_read(self.RECORD,68)),bytes(record))
        self.assertEqual(struct.unpack('<I',uc.mem_read(self.STATE+0x2fac,4))[0],page)
        return events

    def race_index(self,uc,demon):
        t.run(uc,0x2cb48,(demon,));return t.reg(uc,2)

    def test_complete_stats_and_affinity_skill_pages(self):
        names={e['id']:e['en_name'] for e in p.m.names.load_names()}
        spells={e['index']:e['display'] for e in self.catalog['spells']}
        section25=p.archive.aligned_sections(self.regdata)[25][1];uc=self.setup_machine()
        for demon in (1,42,62,106,122,124,156,178):
            race=self.catalog['races'][self.race_index(uc,demon)]['en']
            for page in (0,1):
                with self.subTest(demon=demon,page=page):
                    self.page(uc,page,demon)
                    want=h.expected(json.loads(p.COMPENDIUM_CATALOG.read_text())['header_variants'].get(str(demon),names[demon]),82,8,5,0xffffffff)+h.expected(race,8,8,5,0xffffffff)
                    if page:
                        affinity=section25[demon*44+24]
                        if affinity>=32:
                            for y,line in zip((42,60),self.catalog['affinities'][affinity-32]['lines']):want+=h.expected(line,8,y,5,0xffffffff)
                        for row,skill in enumerate((9,46,143,160,223)):want+=h.expected(spells[skill],11,99+row*17,5,0xffffffff)
                    self.assertEqual(self.calls,want);self.assertEqual(self.native,[])

    def test_native_costs_sprites_state_and_empty_skills_preserved(self):
        machines=[self.setup_machine(image,data) for image,data in ((self.original,self.regdata),(self.patched,self.patched_regdata))]
        for page in (0,1):
            for hp in (1,99,999):
                for skills in ((9,0,46,143,160,223,0),(0,)*7):
                    for tick in (0,16):
                        with self.subTest(page=page,hp=hp,skills=skills,tick=tick):
                            events=[]
                            for uc in machines:
                                events.append(self.page(uc,page,skills=skills,hp=hp,tick=tick))
                            self.assertEqual(events[0],events[1])
                            if page:
                                costs=p.archive.aligned_sections(self.regdata)[8][1]
                                expected=[costs[i*8+3] if i<144 else costs[i*8+3]*hp//100 for i in skills if i]
                                self.assertEqual([e[1][2] for e in events[1] if e[0]==0x2bc70],expected)

    def test_shared_name_resolver_all_ids_colors_and_dynamic_names(self):
        uc=self.setup_machine();custom=bytes(range(12,20));uc.mem_write(t.DATA_BASE+0x3f6d2c,custom)
        for e in p.m.names.load_names():
            for color in (0xffffffff,0xff808080):
                with self.subTest(demon=e['id'],color=color):
                    self.calls.clear();self.native.clear();t.run(uc,0x8a450,(e['id'],170,102,color))
                    if e['lookup']=='dynamic-buffer':
                        self.assertEqual(self.calls,[]);self.assertEqual([a[3] for a in self.native],list(custom))
                        self.assertEqual([a[0] for a in self.native],[170+15*i for i in range(8)])
                        self.assertTrue(all(a[2]==6 and a[4]==color for a in self.native))
                    else:
                        self.assertEqual(self.calls,h.expected(e['en_name'] or '??',170,102,6,color));self.assertEqual(self.native,[])
                    self.assertEqual(t.reg(uc,29),t.STACK)
        self.assertEqual(bytes(uc.mem_read(t.DATA_BASE+0x3f6d2c,8)),custom)

    def test_list_names_reuse_comp_analysis_width_budget(self):
        uc=self.setup_machine();variants=self.catalog['demon_list_variants']
        for e in p.m.names.load_names():
            if e['lookup']=='dynamic-buffer':continue
            self.calls.clear();self.native.clear();t.run(uc,0x8a450,(e['id'],92,75,0xff808080))
            text=variants.get(str(e['id']),e['en_name'] or '??')
            self.assertEqual(self.calls,h.expected(text,92,75,6,0xff808080))
            self.assertLessEqual(p.span(text),110)

    def test_shared_race_helper_all_races_styles_and_fallbacks(self):
        uc=self.setup_machine();examples={}
        for demon in range(1,320):
            index=self.race_index(uc,demon)
            if index<42:examples.setdefault(index,demon)
        self.assertEqual(set(examples),set(range(42)))
        for index,demon in examples.items():
            for x,y,layer,color in ((8,8,5,0xffffffff),(78,102,6,0xff808080),(21,75,6,0xffffffff)):
                self.calls.clear();self.native.clear();t.run(uc,0x8a328,(demon,x,y,layer,color))
                self.assertEqual(self.calls,h.expected(self.catalog['races'][index]['en'],x,y,layer,color));self.assertEqual(self.native,[])
        for demon in (0,65535):
            outputs=[]
            for image,data in ((self.original,self.regdata),(self.patched,self.patched_regdata)):
                uc=self.setup_machine(image,data);service=[]
                def capture(uc,address,size,data):
                    if address==t.BASE+0x9f7b0:
                        service.append(tuple(t.reg(uc,i) for i in range(4,9)));uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
                handle=uc.hook_add(UC_HOOK_CODE,capture)
                try:t.run(uc,0x8a328,(demon,8,8,5,0xffffffff))
                finally:uc.hook_del(handle)
                outputs.append((self.calls,self.native,service))
            self.assertEqual(outputs[0],outputs[1])

    def test_every_skill_native_dispatch_and_row_compaction(self):
        uc=self.setup_machine();spells={e['index']:e['display'] for e in self.catalog['spells']}
        for skill,text in spells.items():
            self.page(uc,1,skills=(9,0,skill,0,0,0,0))
            want=h.expected(spells[9],11,99,5,0xffffffff)+h.expected(text,11,116,5,0xffffffff)
            self.assertEqual([c for c in self.calls if c[1]>=99],want);self.assertEqual(self.native,[])

    def test_final_vertices_clear_race_name_and_skill_cost_columns(self):
        from test_location_names import LocationTests
        renderer=LocationTests()
        def quads(text,x,y,layer=5):
            return [renderer.rect(row) for args in h.expected(text,x,y,layer,0xffffffff)
                    for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
        for race in self.catalog['races']:
            for x,name_x in ((8,82),(78,170),(21,92)):
                rects=quads(race['en'],x,8)
                self.assertTrue(all(x0>=x+72-8 and x1<=name_x+72-4 for x0,y0,x1,y1 in rects),(race['en'],rects))
        for name in p.m.names.load_names():
            if name['lookup']!='dynamic-buffer':
                rects=quads(json.loads(p.COMPENDIUM_CATALOG.read_text())['header_variants'].get(str(name['id']),name['en_name'] or '??'),82,8)
                self.assertTrue(all(146<=x0<x1<=244 for x0,y0,x1,y1 in rects),(name['id'],rects))
                text=self.catalog['demon_list_variants'].get(str(name['id']),name['en_name'] or '??')
                rects=quads(text,92,75,6)
                self.assertTrue(all(156<=x0<x1<=276 for x0,y0,x1,y1 in rects),(name['id'],rects))
        for spell in self.catalog['spells']:
            rects=quads(spell['display'],11,201)
            self.assertTrue(all(75<=x0<x1<225 and 216<=y0<y1<=248 for x0,y0,x1,y1 in rects),(spell['index'],rects))

    def parent(self,uc,page=0,eligible=True,active=True,tick=0,triangle=False):
        self.page(uc,page)
        uc.mem_write(t.DATA_BASE+0x3f07f0,bytes(uc.mem_read(self.RECORD,68)))
        uc.mem_write(self.STATE+0xf4c8,bytes(2))
        for off,value in ((0x2fa4,1),(0x2f9c,int(active))):uc.mem_write(self.STATE+off,struct.pack('<I',value))
        uc.mem_write(self.STATE+0x1e3c,struct.pack('<H',100))
        uc.mem_write(t.DATA_BASE+0x44578+122*16+2,struct.pack('<H',not eligible))
        clock=h.REGDATA+0x70000
        uc.mem_write(t.DATA_BASE+0x3f6e74,struct.pack('<I',clock));uc.mem_write(clock,struct.pack('<I',tick))
        self.calls.clear();self.native.clear();events=[];legacy=[]
        def capture(uc,address,size,data):
            pc=address-t.BASE
            if pc==0x7178c:
                for reg in (4,5):uc.mem_write(t.reg(uc,reg),struct.pack('<I',128))
            elif pc==0xc84:t.reg(uc,2,int(triangle and t.reg(uc,4)==0x1000))
            elif pc==0x79bc0:
                events.append((pc,tuple(t.reg(uc,i) for i in range(4,12)),bytes(uc.mem_read(t.reg(uc,29),8))))
            elif pc==0x9f7b0:
                legacy.append((bytes(uc.mem_read(t.reg(uc,4),6)),tuple(t.reg(uc,i) for i in range(5,9))))
            elif pc==0xa0028:events.append((pc,t.reg(uc,4)))
            elif pc not in (0x6208,0x62f4,0x2bc70,0x2ca50,0x9efd0):return
            uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,capture)
        try:t.run(uc,0x8a4e8)
        finally:uc.hook_del(handle)
        self.assertEqual(t.reg(uc,29),t.STACK)
        return events,legacy,bytes(uc.mem_read(self.STATE+0x1e3c,2)),bytes(uc.mem_read(self.STATE+0x2f9c,4))

    def test_summon_parent_visibility_icon_blink_and_triangle_input(self):
        native=self.setup_machine(self.original,self.regdata);patched=self.setup_machine()
        for page,eligible,active,tick,triangle in ((0,True,True,0,False),(0,True,True,8,False),(1,True,True,0,False),(0,False,True,0,False),(0,True,False,0,False),(0,True,True,0,True),(1,True,True,0,True),(0,False,True,0,True)):
            with self.subTest(page=page,eligible=eligible,active=active,tick=tick,triangle=triangle):
                before=self.parent(native,page,eligible,active,tick,triangle)
                after=self.parent(patched,page,eligible,active,tick,triangle)
                normalized=[]
                for event in before[0]:
                    if event[0]==0x79bc0 and event[1][3]==321:
                        args=list(event[1]);args[3]-=10;event=(event[0],tuple(args),event[2])
                    normalized.append(event)
                self.assertEqual((normalized,before[2:]),(after[0],after[2:]))
                visible=page==0 and eligible and active and not triangle
                self.assertEqual(before[1],[(bytes.fromhex('a90a06070080'),(340,32,6,0xffffffff))] if visible else [])
                self.assertEqual(after[1],[])
                self.assertEqual([c for c in self.calls if c[2]==6],h.expected('Summon',258,8,6,0xffffffff) if visible else [])
                if triangle and eligible and page==0:self.assertEqual(after[2],struct.pack('<H',300))

    def test_summon_final_vertices_fit_native_frame(self):
        from test_location_names import LocationTests
        renderer=LocationTests()
        rects=[renderer.rect(row) for args in h.expected('Summon',258,8,6,0xffffffff)
               for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
        self.assertEqual(len(rects),6)
        # Native frame is x=297..409; the 16px icon begins at 311.
        # Group margins must be balanced, not merely inside the frame.
        self.assertLessEqual(abs((311-297)-(409-max(q[2] for q in rects))),3)
        self.assertTrue(all(327<=x0<x1<=399 and 28<=y0<y1<=52 for x0,y0,x1,y1 in rects),rects)

    def test_extra_blocks_and_layout_edits_are_disjoint(self):
        ranges=sorted([(lo,hi) for lo,hi,*_ in p.BLOCKS+p.EXTRA_BLOCKS]+[(pc,pc+4) for pc,_,_ in p.LAYOUT_EDITS])
        self.assertTrue(all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:])))

if __name__=='__main__':unittest.main()
