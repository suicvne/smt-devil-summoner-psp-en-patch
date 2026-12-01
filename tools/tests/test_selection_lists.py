#!/usr/bin/env python3
"""Execute native spell selection lists, comparing costs, row state and sprites."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct,unittest
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_F12,UC_MIPS_REG_F13
import patch_selection_lists as p
import test_demon_analysis as base
import test_menu_help as h
import test_menu_ui as t

class SelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.AnalysisTests.setUpClass.__func__(cls)
        cls.before=cls.patched
        cls.patched,cls.report=p.apply_patch(cls.before,cls.original,cls.regdata)
    machine=base.AnalysisTests.machine
    setup_machine=base.AnalysisTests.setup_machine

    def capture(self,uc):
        events=[]
        def hook(uc,address,size,data):
            pc=address-t.BASE
            if pc==0x6208:events.append((pc,bytes(uc.mem_read(t.reg(uc,4),24)),t.reg(uc,5),uc.reg_read(UC_MIPS_REG_F12),uc.reg_read(UC_MIPS_REG_F13)))
            elif pc==0x2bc70:events.append((pc,tuple(t.reg(uc,i) for i in range(4,9))))
            else:return
            uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        return events,uc.hook_add(UC_HOOK_CODE,hook)

    def rows(self,uc,ids,flags=(),scroll=0,pc=0x3e2d0):
        records=h.REGDATA+0x60000
        raw=b''.join(struct.pack('<HH',i,flags[n] if flags else 2) for n,i in enumerate(ids))
        raw+=struct.pack('<HH',0,255)*(32-len(ids))
        uc.mem_write(records,raw);uc.mem_write(t.DATA_BASE+0x3eac3c,raw)
        uc.mem_write(t.DATA_BASE+0x3eaf44,bytes(44));uc.mem_write(t.DATA_BASE+0x3eaf70,bytes(32))
        uc.mem_write(t.DATA_BASE+0x76ab8,b'\1')
        self.calls.clear();self.native.clear();events,handle=self.capture(uc)
        try:
            if pc==0x30420:t.run(uc,pc,(0,scroll//8,0,0))
            else:t.run(uc,pc,(records,scroll))
        finally:uc.hook_del(handle)
        self.assertEqual(t.reg(uc,29),t.STACK)
        self.assertEqual(bytes(uc.mem_read(records,len(raw))),raw)
        state=bytes(uc.mem_read(t.DATA_BASE+0x3eaf44,44))+bytes(uc.mem_read(t.DATA_BASE+0x3eaf70,32))
        return events,state,list(self.calls),list(self.native)

    def test_all_spell_ids_in_full_eight_row_lists(self):
        before=self.setup_machine(self.before);after=self.setup_machine()
        entries=self.catalog['spells']
        for pc in (0x30420,0x3e2d0):
            for start in range(0,len(entries),8):
                batch=entries[start:start+8]
                ids=[e['index'] for e in batch];flags=[2 if n%2==0 else 3 for n in range(len(ids))]
                with self.subTest(pc=hex(pc),start=start):
                    old=self.rows(before,ids,flags,pc=pc);new=self.rows(after,ids,flags,pc=pc)
                    self.assertEqual(old[:2],new[:2])
                    want=[]
                    for n,e in enumerate(batch):
                        x,y,layer,_,color=old[3][n*8]
                        want+=h.expected(e['display'],x,y,layer,color)
                    self.assertEqual(new[2],want);self.assertEqual(new[3],[])

    def test_empty_scrolling_lists_and_help_pointers(self):
        before=self.setup_machine(self.before);after=self.setup_machine()
        for pc in (0x30420,0x3e2d0):
            for ids,scroll in (([],0),([1,9,46,144,160,223]*4,8),([9]*24,16)):
                with self.subTest(pc=hex(pc),scroll=scroll,count=len(ids)):
                    old=self.rows(before,ids,scroll=scroll,pc=pc);new=self.rows(after,ids,scroll=scroll,pc=pc)
                    self.assertEqual(old[:2],new[:2]);self.assertEqual(new[3],[])
                    texts={e['index']:e['display'] for e in self.catalog['spells']}
                    want=sum((h.expected(texts.get(i,'??'),old[3][n*8][0],old[3][n*8][1],5,old[3][n*8][4]) for n,i in enumerate(ids[scroll:scroll+8])),[])
                    self.assertEqual(new[2],want)

    def field_list(self,uc,ids,flags,pc,scroll=0):
        raw=b''.join(struct.pack('<HH',i,flags[n]) for n,i in enumerate(ids))+struct.pack('<HH',0,255)*(32-len(ids))
        uc.mem_write(t.DATA_BASE+0x3eac3c,raw)
        uc.mem_write(t.DATA_BASE+0x76b16,bytes([0,scroll//8,0]))
        uc.mem_write(t.DATA_BASE+0x3eaf44,bytes(40))
        self.calls.clear();self.native.clear();events,handle=self.capture(uc);extra=[]
        def hook(uc,address,size,data):
            pc=address-t.BASE
            if pc in (0x3107c,0x31354):t.reg(uc,2,len(ids))  # list producer boundary
            elif pc==0xcb8:t.reg(uc,2,0)  # no buttons held
            elif pc in (0x2e05c,0x3eb54):extra.append((pc,tuple(t.reg(uc,i) for i in (4,5)) if pc==0x2e05c else t.reg(uc,4)))
            else:return
            uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle2=uc.hook_add(UC_HOOK_CODE,hook)
        try:t.run(uc,pc,(135,76,0))
        finally:uc.hook_del(handle2);uc.hook_del(handle)
        state=bytes(uc.mem_read(t.DATA_BASE+0x3eaf44,40))
        return events,extra,state,list(self.calls),list(self.native),t.reg(uc,2)

    def test_complete_field_spell_list_and_selection(self):
        before=self.setup_machine(self.original,self.regdata);after=self.setup_machine()
        entries=self.catalog['spells'];texts={e['index']:e['display'] for e in entries}
        for start in range(0,len(entries),8):
            ids=[e['index'] for e in entries[start:start+8]];flags=[2 if n%2 else 3 for n in range(len(ids))]
            old=self.field_list(before,ids,flags,0x39e60);new=self.field_list(after,ids,flags,0x39e60)
            self.assertEqual(old[:3],new[:3]);self.assertEqual(old[5],new[5])
            want=[]
            for n,i in enumerate(ids):
                x,y,layer,_,color=old[4][n*8];want+=h.expected(texts[i],x,y,layer,color)
            self.assertEqual(new[3],want);self.assertEqual(new[4],[])

    def test_demon_selection_filters_costs_and_returned_skill(self):
        before=self.setup_machine(self.original,self.regdata);after=self.setup_machine()
        texts={e['index']:e['display'] for e in self.catalog['spells']}
        for ids in ((1,9,46,160,223,0),(0,)*6):
            for category in range(4):
                outputs=[]
                for uc in (before,after):
                    rec=bytearray(68);struct.pack_into('<I',rec,4,999);rec[52:58]=bytes(ids)
                    uc.mem_write(t.DATA_BASE+0x3df2c8,bytes(rec))
                    self.calls.clear();self.native.clear();events,handle=self.capture(uc)
                    def hook(uc,address,size,data):
                        if address-t.BASE==0x2e05c:
                            events.append((0x2e05c,tuple(t.reg(uc,i) for i in (4,5))))
                            uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
                    handle2=uc.hook_add(UC_HOOK_CODE,hook)
                    try:t.run(uc,0x314f0,(0,0,category,h.REGDATA+0x50000))
                    finally:uc.hook_del(handle2);uc.hook_del(handle)
                    outputs.append((events,t.reg(uc,2),bytes(uc.mem_read(h.REGDATA+0x50000,1)),list(self.calls),list(self.native)))
                old,new=outputs;self.assertEqual(old[:3],new[:3]);self.assertEqual(new[4],[])
                # Native category filtering is retained; infer visible IDs from
                # their source type, independently of the patched adapters.
                section=p.analysis.archive.aligned_sections(self.regdata)[5][0]
                visible=[i for i in ids if i and int.from_bytes(self.regdata[section+(i-1)*104:section+(i-1)*104+4],'big')==(16,19,17,20)[category]]
                want=sum((h.expected(texts[i],148,61+n*17,5,0xffffffff) for n,i in enumerate(visible)),[])
                self.assertEqual(new[3],want)

    def test_spell_final_vertices_fit_existing_name_column(self):
        from test_location_names import LocationTests
        renderer=LocationTests()
        for e in self.catalog['spells']:
            rects=[renderer.rect(row) for args in h.expected(e['display'],26,75,5,0xffffffff)
                   for row in renderer.rendered(self.patched,0,p.r.WIDTH_WRAPPER_ELF,args)]
            # Glyph quads include up to 8px of left bearing before the pen.
            self.assertTrue(all(90<=x1<x2<=218 and 99<=y1<y2<=115 for x1,y1,x2,y2 in rects),(e['display'],rects))

    def test_every_adapter_all_ids_and_colors(self):
        uc=self.setup_machine()
        for n,(lo,hi,ident,x,y,color) in enumerate(p.SPELL_BLOCKS):
            for e in self.catalog['spells']:
                self.calls.clear();self.native.clear();t.reg(uc,29,t.STACK)
                if ident.startswith('*'):
                    uc.mem_write(t.STACK+256,bytes([e['index']]));t.reg(uc,p.r.REG[ident[1:]],t.STACK+256)
                else:t.reg(uc,p.r.REG[ident[:-2]],e['index']-1)
                if not isinstance(x,int):t.reg(uc,p.r.REG[x],50)
                if y[0]=='page':
                    t.reg(uc,23,(t.DATA_BASE+0x76b17+0x8000)&0xffff0000)
                    uc.mem_write(t.DATA_BASE+0x76b17,b'\1');t.reg(uc,19,11);t.reg(uc,20,40)
                    want_y=40+3*17-14
                else:t.reg(uc,p.r.REG[y[0]],51);want_y=51+y[1]
                uc.emu_start(t.BASE+lo,t.BASE+hi,count=100000)
                self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),t.BASE+hi)
                self.assertEqual(self.calls,h.expected(e['display'],x if isinstance(x,int) else 50,want_y,5,color),(n,e['index']))
                self.assertEqual(self.native,[]);self.assertEqual(t.reg(uc,29),t.STACK)

if __name__=='__main__':unittest.main()
