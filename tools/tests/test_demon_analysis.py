#!/usr/bin/env python3
"""Execute relocated native analysis paths, including source readers and costs."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json,struct,unittest
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_F12,UC_MIPS_REG_F13
import patch_demon_analysis as p
import test_menu_help as h
import test_menu_ui as t
from text_width_checks import report_pixel_overflows

class AnalysisTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        # Compose dependencies through the existing builder's same stages below;
        # the reusable base setup keeps test input independent of temporary ISOs.
        import test_map_confirmation as prev
        baseline=type('Baseline',(),{});prev._SETUP(baseline)
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        cls.regdata=(p.r.REPO_ROOT/'game-data/regdata.bin').read_bytes()
        cls.base,_=prev.p.apply_patch(baseline.patched,baseline.original)
        cls.base_regdata=baseline.patched_regdata
        cls.patched,cls.patched_regdata,cls.report=p.apply_patch(cls.base,cls.original,cls.base_regdata,cls.regdata)
        cls.catalog=p.load_catalog(cls.original,cls.regdata)

    machine=h.HelpTests.machine

    def setup_machine(self,image=None,regdata=None):
        uc=self.machine(image,regdata)
        for i,(off,_) in enumerate(p.archive.aligned_sections(self.regdata)):
            uc.mem_write(t.DATA_BASE+0x2F853C+4*i,struct.pack('<I',h.REGDATA+off))
        t.reg(uc,29,t.STACK);uc.mem_write(t.STACK,bytes(512))
        return uc

    def block(self,uc,n,value,row=0):
        lo,hi,kind,ptr,_,x,y=p.BLOCKS[n]
        t.reg(uc,29,t.STACK)
        if kind=='name':
            section=p.archive.aligned_sections(self.regdata)[6][0]
            t.reg(uc,p.r.REG[ptr],h.REGDATA+section+(value-1)*8)
        elif kind=='race':t.reg(uc,{'s0':16,'s1':17}[ptr],p.m.vma(p.RACE_FILE+8*value))
        elif kind=='race_index':t.reg(uc,{'s0':16,'s2':18}[ptr],value*4)
        elif kind in ('aff','aff2'):t.reg(uc,{'s0':16,'s1':17}[ptr],p.m.vma(p.AFF_FILE+34*value+(16 if kind=='aff2' else 0)))
        elif kind.startswith('aff_index'):t.reg(uc,16,value*17)
        elif kind=='spell':
            uc.mem_write(t.STACK+256,bytes([value]));t.reg(uc,{'s1':17,'s2':18}[ptr],t.STACK+256)
        if isinstance(y,tuple):t.reg(uc,{'s1':17,'s3':19}[y[0]],row*17)
        exits={t.BASE+hi}
        def stop(uc,address,size,data):
            if address in exits:uc.emu_stop()
        handle=uc.hook_add(UC_HOOK_CODE,stop)
        uc.emu_start(t.BASE+lo,t.STOP,count=200000);uc.hook_del(handle)
        self.assertIn(uc.reg_read(t.UC_MIPS_REG_PC),exits)
        self.assertEqual(t.reg(uc,29),t.STACK)
        return x,(row*17+y[1] if isinstance(y,tuple) else y)

    def test_all_analysis_names_races_and_affinity_rows(self):
        uc=self.setup_machine()
        names=p.m.names.load_names();variants=self.catalog['demon_list_variants']
        for n,(_,_,kind,*_) in enumerate(p.BLOCKS):
            if kind=='spell':continue
            if kind=='name':cases=[(e['id'],(variants.get(str(e['id']),e['en_name'] or '??') if n==5 else e['en_name'] or '??')) for e in names if e['lookup']!='dynamic-buffer']
            elif kind.startswith('race'):cases=[(e['id'],e['en']) for e in self.catalog['races']]
            else:cases=[(e['index'],e['lines'][int(kind.endswith('2'))]) for e in self.catalog['affinities']]
            for index,text in cases:
                with self.subTest(block=n,index=index,text=text):
                    self.calls.clear();self.native.clear();x,y=self.block(uc,n,index,2)
                    self.assertEqual(self.calls,h.expected(text,x,y,5,0xFFFFFFFF));self.assertEqual(self.native,[])

    def test_all_spells_in_both_cost_and_popup_loops(self):
        uc=self.setup_machine()
        for n,b in enumerate(p.BLOCKS):
            if b[2]!='spell':continue
            for e in self.catalog['spells']:
                with self.subTest(block=n,index=e['index']):
                    self.calls.clear();self.native.clear();x,y=self.block(uc,n,e['index'],3)
                    self.assertEqual(self.calls,h.expected(e['display'],x,y,5,0xFFFFFFFF));self.assertEqual(self.native,[])

    def test_help_readers_stop_before_new_name_storage(self):
        # Run all 255 section-5 descriptions through the original native reader,
        # comparing the prior candidate's exact English/native draw sequences.
        section=p.archive.aligned_sections(self.regdata)[5][0]
        results=[]
        for image,data in ((self.base,self.base_regdata),(self.patched,self.patched_regdata)):
            uc=self.setup_machine(image,data);output=[]
            for index in range(255):
                self.calls.clear();self.native.clear()
                t.run(uc,0x3EB54,(h.REGDATA+section+index*104+20,))
                output.append((list(self.calls),list(self.native)))
            results.append(output)
        self.assertEqual(*results)

    def test_original_spell_names_stats_and_cost_records_unchanged(self):
        sections=p.archive.aligned_sections(self.regdata)
        off,_=sections[5]
        for i in range(255):self.assertEqual(self.patched_regdata[off+i*104:off+i*104+20],self.regdata[off+i*104:off+i*104+20])
        for i in (6,8,18,25):
            off,raw=sections[i];self.assertEqual(self.patched_regdata[off:off+len(raw)],self.base_regdata[off:off+len(raw)])

    def skill_page(self,uc,ids,hp):
        sections=p.archive.aligned_sections(self.regdata)
        demon=h.REGDATA+sections[25][0]+44
        uc.mem_write(demon+4,struct.pack('<I',hp))
        uc.mem_write(demon+35,bytes(ids).ljust(7,b'\0'))
        events=[]
        def capture(uc,address,size,data):
            if address in (t.BASE+0x6208,t.BASE+0x2BC70):
                args=(t.reg(uc,4),t.reg(uc,5),uc.reg_read(UC_MIPS_REG_F12),uc.reg_read(UC_MIPS_REG_F13)) if address==t.BASE+0x6208 else tuple(t.reg(uc,i) for i in range(4,9))
                events.append((address-t.BASE,args))
                uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,capture)
        try:t.run(uc,0x2E734,(1,12))
        finally:uc.hook_del(handle)
        return events

    def test_actual_skill_reader_hp_mp_costs_colors_and_blank_slots(self):
        ids=[9,46,143,160,223,0,0]
        for hp in (1,99,999):
            events=[]
            for image,data in ((self.base,self.base_regdata),(self.patched,self.patched_regdata)):
                uc=self.setup_machine(image,data)
                events.append(self.skill_page(uc,ids,hp))
                if image==self.patched:
                    want=[];spells={e['index']:e['display'] for e in self.catalog['spells']}
                    for row,i in enumerate(ids):
                        if i:want+=h.expected(spells[i],11,99+row*17,5,0xFFFFFFFF)
                    self.assertEqual(self.calls,want);self.assertEqual(self.native,[])
            self.assertEqual(*events)
            numbers=[args for addr,args in events[1] if addr==0x2BC70]
            costs=p.archive.aligned_sections(self.regdata)[8][1]
            expected=[costs[i*8+3] if i<144 else costs[i*8+3]*hp//100 for i in ids if i]
            self.assertEqual([args[2] for args in numbers],expected)

    def test_actual_selection_source_resolver_rows_and_numeric_columns(self):
        outputs=[]
        for image,data in ((self.base,self.base_regdata),(self.patched,self.patched_regdata)):
            uc=self.setup_machine(image,data)
            ids=[1,19,42,62,119,124,178,293]
            uc.mem_write(t.DATA_BASE+0x76B67,bytes([7]))
            uc.mem_write(t.DATA_BASE+0x3EACE8,bytes([0,0,8]))
            uc.mem_write(t.DATA_BASE+0x3E9A40,struct.pack('<8H',*ids))
            events=[]
            def capture(uc,address,size,data):
                if address in (t.BASE+0x6208,t.BASE+0x2BC70):
                    events.append((address-t.BASE,tuple(t.reg(uc,i) for i in range(4,9))))
                    uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
            handle=uc.hook_add(UC_HOOK_CODE,capture)
            try:t.run(uc,0x33BC0,(0,))
            finally:uc.hook_del(handle)
            outputs.append(events)
            if image==self.patched:
                self.assertEqual(self.native,[])
                self.assertEqual(len([a for addr,a in events if addr==0x2BC70]),24)
                self.assertTrue(self.calls)
                self.assertEqual(bytes(uc.mem_read(t.DATA_BASE+0x3E9A40,16)),struct.pack('<8H',*ids))
        self.assertEqual(*outputs)

    def test_dynamic_native_name_buffer_preserved(self):
        uc=self.setup_machine();ptr=t.DATA_BASE+0x3F6D2C
        codes=bytes([12,13,14,15,16,17,18,19]);uc.mem_write(ptr,codes)
        for n,(lo,hi,kind,reg,*_) in enumerate(p.BLOCKS):
            if kind!='name':continue
            self.calls.clear();self.native.clear();t.reg(uc,p.r.REG[reg],ptr)
            if n==5:t.reg(uc,17,0)
            t.reg(uc,29,t.STACK)
            handle=uc.hook_add(UC_HOOK_CODE,lambda u,a,s,d:u.emu_stop() if a==t.BASE+hi else None)
            uc.emu_start(t.BASE+lo,t.STOP,count=200000);uc.hook_del(handle)
            self.assertEqual([args[3] for args in self.native],list(codes));self.assertEqual(self.calls,[])
            self.assertEqual(bytes(uc.mem_read(ptr,8)),codes)

    def test_final_vertices_name_columns_affinities_and_skill_cost_clearance(self):
        from test_location_names import LocationTests
        renderer=LocationTests();uc=self.setup_machine()
        def quads(calls):
            return [renderer.rect(row) for args in calls for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
        # Cache real final quads per glyph/position; this exercises bearings,
        # the native +72/+24 transform and complete 16px textures.
        names=p.m.names.load_names();variants=self.catalog['demon_list_variants']
        for e in names:
            if e['lookup']=='dynamic-buffer':continue
            self.calls.clear();self.block(uc,5,e['id']);q=quads(self.calls)
            self.assertTrue(all(159<=x0<x1<=274 for x0,y0,x1,y1 in q),(e['id'],q))
        for e in self.catalog['races']:
            self.calls.clear();self.block(uc,11,e['id']);q=quads(self.calls)
            self.assertTrue(all(86<=x0<x1<=157 for x0,y0,x1,y1 in q),(e['id'],q))
        for e in self.catalog['affinities']:
            for n in (12,13):
                self.calls.clear();self.block(uc,n,e['index']);q=quads(self.calls)
                self.assertTrue(all(72<=x0<x1<=194 for x0,y0,x1,y1 in q))
        for e in self.catalog['spells']:
            self.calls.clear();self.block(uc,20,e['index']);q=quads(self.calls)
            self.assertTrue(all(75<=x0<x1<=203 for x0,y0,x1,y1 in q),(e['index'],q))
            # Cost digits start at native screen x=225; text stays clear.
            self.assertLess(max(r[2] for r in q),225)

    def test_reject_duplicate_patch(self):
        with self.assertRaises(ValueError):p.apply_patch(self.patched,self.original,self.patched_regdata,self.regdata)

if __name__=='__main__':unittest.main()
