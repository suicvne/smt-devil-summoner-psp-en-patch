#!/usr/bin/env python3
"""Complete native battle item list: usable/dimmed rows, quantities, fallback."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct,unittest
import test_selection_lists as selection
import test_menu_help as h
import test_menu_ui as t

class BattleItemListTests(unittest.TestCase):
    setUpClass=selection.SelectionTests.__dict__['setUpClass']
    machine=selection.SelectionTests.machine
    setup_machine=selection.SelectionTests.setup_machine
    capture=selection.SelectionTests.capture
    field_list=selection.SelectionTests.field_list

    def draw(self,uc,ids,flags,scroll=0):
        raw=b''.join(struct.pack('<HH',i,flags[n]) for n,i in enumerate(ids))+struct.pack('<HH',0,255)*(32-len(ids))
        uc.mem_write(t.DATA_BASE+0x3eac3c,raw)
        quantities=b''.join(struct.pack('<4H',i,1+n*3,0,0) for n,i in enumerate(ids))
        uc.mem_write(t.DATA_BASE+0x3e7d74,quantities.ljust(72*8,b'\0'))
        uc.mem_write(t.DATA_BASE+0x3eaf44,bytes(40))
        self.calls.clear();self.native.clear();events,handle=self.capture(uc)
        try:t.run(uc,0x30a64,(0,scroll//8,0,0))
        finally:uc.hook_del(handle)
        self.assertEqual(bytes(uc.mem_read(t.DATA_BASE+0x3eac3c,len(raw))),raw)
        self.assertEqual(bytes(uc.mem_read(t.DATA_BASE+0x3e7d74,len(quantities))),quantities)
        return events,bytes(uc.mem_read(t.DATA_BASE+0x3eaf44,40)),list(self.calls),list(self.native)

    def test_all_catalog_items_both_availability_branches(self):
        import patch_inventory_names as inv
        entries=inv.names.load_entries(self.regdata)
        original=self.setup_machine(self.original,self.regdata);patched=self.setup_machine()
        for flag in (2,3):
            for start in range(0,len(entries),8):
                batch=entries[start:start+8];ids=[e['index'] for e in batch]
                before=self.draw(original,ids,[flag]*len(ids));after=self.draw(patched,ids,[flag]*len(ids))
                self.assertEqual(before[:2],after[:2])
                want=[]
                for n,e in enumerate(batch):
                    x,y,layer,_,color=before[3][n*8]
                    want+=h.expected(e['en'],x,y,layer,color)
                self.assertEqual(after[2],want);self.assertEqual(after[3],[])

    def test_field_item_list_enabled_disabled_and_fallback(self):
        import patch_inventory_names as inv
        entries=inv.names.load_entries(self.regdata)
        original=self.setup_machine(self.original,self.regdata);patched=self.setup_machine()
        for start in range(0,len(entries),8):
            batch=entries[start:start+8];ids=[e['index'] for e in batch];flags=[2 if n%2 else 3 for n in range(len(ids))]
            old=self.field_list(original,ids,flags,0x39484);new=self.field_list(patched,ids,flags,0x39484)
            self.assertEqual(old[:3],new[:3]);self.assertEqual(old[5],new[5])
            want=[]
            for n,e in enumerate(batch):
                x,y,layer,_,color=old[4][n*8];want+=h.expected(e['en'],x,y,layer,color)
            self.assertEqual(new[3],want);self.assertEqual(new[4],[])
        for flag in (2,3):
            self.assertEqual(self.field_list(original,[11],[flag],0x39484),self.field_list(patched,[11],[flag],0x39484))

    def test_empty_scrolling_and_untranslated_fallback(self):
        original=self.setup_machine(self.original,self.regdata);patched=self.setup_machine()
        for ids,scroll in (([],0),([11]*24,8),([11]*24,16)):
            for flag in (2,3):
                before=self.draw(original,ids,[flag]*len(ids),scroll);after=self.draw(patched,ids,[flag]*len(ids),scroll)
                self.assertEqual(before,after)

if __name__=='__main__':unittest.main()
