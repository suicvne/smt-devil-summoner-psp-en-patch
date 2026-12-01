#!/usr/bin/env python3
"""Run Goumaden builders, persistent text replay, and final native vertices."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json,struct,unittest
from unicorn import UC_HOOK_CODE
import patch_goumaden_layout as p
import test_selection_lists as selection
import test_menu_help as h
import test_menu_ui as t

class GoumadenLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        selection.SelectionTests.setUpClass.__func__(cls)
        cls.before=cls.patched
        cls.patched,cls.report=p.apply_patch(cls.before,cls.original)
    STATE=h.REGDATA+0x60000

    def render(self,groups,image=None,guide=False):
        # No glyph/queue renderer stubs: collect only allocated native records.
        uc=t.machine(image or self.patched)
        uc.mem_write(t.DATA_BASE+0x3f6e10,struct.pack('<I',self.STATE))
        uc.mem_write(t.DATA_BASE+0x15fbc,struct.pack('<I',t.STACK+0x100))
        uc.mem_write(t.STACK+0x100,b'\0')
        ptrs=[]
        def allocate(uc,address,size,data):
            if address==t.BASE+0x2b70:
                ptr=0x08ec0000+len(ptrs)*128;ptrs.append(ptr)
                t.reg(uc,2,ptr);uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,allocate)
        try:
            for n,ids in enumerate(groups):
                count=(0x1e14,0x1e25,0x1e2c)[n];start=(0x1e04,0x1e15,0x1e26)[n]
                uc.mem_write(self.STATE+start,bytes(ids));uc.mem_write(self.STATE+count,bytes([len(ids)]))
                if guide:uc.mem_write(self.STATE+0x1e17,b'\x10')
                t.run(uc,(0x7cedc,0x7d5f0,0x7ddac)[n])
            queue=[q for q in struct.iter_unpack('<10I',uc.mem_read(self.STATE+0x1400,64*40)) if q[1]]
            t.run(uc,0x79cb8);background_count=len(ptrs)
            # Selection recoloring and queue replay both remain native.
            for ids in groups:
                if ids:t.run(uc,0x79948,(ids[0],0xff01efe3))
            text_queue=bytes(uc.mem_read(self.STATE,256*20))
            t.run(uc,0x799d8)
            self.assertEqual(bytes(uc.mem_read(self.STATE,256*20)),text_queue)
            self.assertEqual(t.reg(uc,29),t.STACK)
            records=[bytes(uc.mem_read(ptr,108)) for ptr in ptrs]
            # Native close clears the third panel and its text independently.
            if len(groups)==3:
                t.run(uc,0x7df48)
                self.assertTrue(all(q[0]!=3 or q[1]==0 for q in struct.iter_unpack('<10I',uc.mem_read(self.STATE+0x1400,64*40))))
            return queue,records[:background_count],records[background_count:]
        finally:uc.hook_del(handle)

    @staticmethod
    def rect(raw):
        verts=list(struct.iter_unpack('<5h',raw[:40]))
        return min(v[2] for v in verts),min(v[3] for v in verts),max(v[2] for v in verts),max(v[3] for v in verts)

    def assert_layout(self,groups,guide=False):
        queue,backgrounds,glyphs=self.render(groups,guide=guide)
        bounds=[]
        for n,ids in enumerate(groups):
            x=p.PANEL_X[n];y=72 if n<2 else 84+16*len(groups[1])
            bounds.append((x,y,x+p.PANEL_WIDTH[n],y+8+16*len(ids)))
        self.assertEqual(len(backgrounds),sum(len(ids)+2 for ids in groups))
        for q,raw in zip(queue,backgrounds):
            n=q[0]-1;x,y,right,bottom=bounds[n]
            dy=0 if n<2 else 12+16*len(groups[1])
            self.assertEqual(self.rect(raw),(x,q[4]+dy,right,q[4]+dy+q[8]))
            verts=list(struct.iter_unpack('<5h',raw[:40]))
            self.assertEqual([(v[0],v[1]) for v in verts],[(432,q[6]),(512,q[6]),(432,q[6]+q[8]),(512,q[6]+q[8])])
            self.assertTrue(72<=x<right<=408 and 24<=y<bottom<=248)
        entries=json.loads((p.r.REPO_ROOT/'translated/regdata/service_help.json').read_text())['entries']
        labels={(int(e['source_offset'],16)-0x1c04b8)//32:e['en'] for e in entries if 0x1c04b8<=int(e['source_offset'],16)<0x1c0cb8}
        i=0
        for n,ids in enumerate(groups):
            left,top,right,bottom=bounds[n]
            actual_ids=list(ids)
            if guide and n==1 and len(ids)>2:actual_ids[2]=16
            for row,ident in enumerate(actual_ids):
                text=labels[ident]
                for char in text:
                    if char==' ':continue
                    raw=glyphs[i];i+=1
                    x0,y0,x1,y1=self.rect(raw)
                    self.assertTrue(left+2<=x0<x1<=right-2,(text,self.rect(raw),bounds[n]))
                    self.assertEqual((y0,y1),(top+6+row*16,top+22+row*16))
                    self.assertLessEqual(y1,bottom-2)
                    self.assertEqual(struct.unpack_from('<I',raw,0x60)[0],0xff01efe3 if row==0 else 0xffffffff)
        self.assertEqual(i,len(glyphs))
        # Rectangles must not overlap (including the indented third panel).
        for i,a in enumerate(bounds):
            for b in bounds[i+1:]:
                self.assertTrue(a[2]<=b[0] or b[2]<=a[0] or a[3]<=b[1] or b[3]<=a[1])

    def test_full_main_menu_visible(self):
        self.assert_layout(([0,1,2,3,4,5,6,7,23],))

    def test_sword_zoma_compendium_submenus(self):
        for ids in ([9,10,11],[12,13],[24,25,26]):
            with self.subTest(ids=ids):self.assert_layout(([0,1,2,3,4,5,6,7,23],ids))

    def test_guide_and_valid_fusions_cascade(self):
        for ids in ([14,15,18],[14,15,16,17,18]):
            for guide in (False,True):
                with self.subTest(ids=ids,guide=guide):
                    self.assert_layout(([0,1,2,3,4,5,6,7,23],ids,[19,20]),guide)

    def test_all_remaining_child_labels_fit(self):
        for ident in list(range(9,23))+list(range(24,64)):
            self.assert_layout(([0],[ident]))

    def test_unrelated_backgrounds_use_original_renderer(self):
        uc=t.machine(self.patched)
        uc.mem_write(t.DATA_BASE+0x3f6e10,struct.pack('<I',self.STATE))
        for group,texture,x,u,width in ((4,0x45,76,432,80),(1,0x46,76,432,80),(1,0x45,20,432,80),(1,0x45,76,0,80)):
            uc.mem_write(self.STATE+0x1400,bytes(64*40))
            q=(group,texture,7,x,72,u,168,width,4,0xffffffff)
            uc.mem_write(self.STATE+0x1400,struct.pack('<10I',*q));calls=[]
            def hook(uc,addr,size,data):
                if addr-t.BASE in (0x6208,0x62F4):calls.append(addr-t.BASE);uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
            handle=uc.hook_add(UC_HOOK_CODE,hook)
            try:t.run(uc,0x79cb8)
            finally:uc.hook_del(handle)
            self.assertEqual(calls,[0x6208])

if __name__=='__main__':unittest.main()
