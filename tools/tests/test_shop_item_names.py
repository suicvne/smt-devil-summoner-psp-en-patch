import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
import struct
import unittest
from text_width_checks import report_pixel_overflows
import patch_shop_item_names as p
import test_menu_ui as t

class ShopNameTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        cls.regdata=(p.r.REPO_ROOT/'game-data/regdata.bin').read_bytes()
        base,_,_=t.options.apply_patch(cls.original)
        base,_=p.m.names.apply_patch(base,cls.original,cls.regdata)
        cls.base,_=p.m.apply_patch(base,cls.original)
        cls.patched,cls.report=p.apply_patch(cls.base,cls.original,cls.regdata)
        cls.entries=p.load_entries(cls.regdata)

    def test_every_name_through_both_native_wrappers(self):
        uc=t.machine(self.patched)
        for hook in p.HOOKS:
            for e in self.entries:
                with self.subTest(hook=hex(hook),item=e['index']):
                    t.clear_queue(uc)
                    saved={i:0x12340000+i for i in range(16,24)}
                    for i,v in saved.items():t.reg(uc,i,v)
                    t.run(uc,hook,(e['index'],80,56))
                    rows=t.queued(uc);expected=[];x=80
                    for c in e['en']:
                        if c!=' ':expected.append((x,56,6,p.m.QUEUE_TAG,t.CODES[c],0xffffffff))
                        x+=t.advance(c)
                    self.assertEqual([(row[0],row[1],row[2],row[3],row[6],row[7]) for row in rows],expected)
                    self.assertEqual(t.reg(uc,29),t.STACK)
                    for i,v in saved.items():self.assertEqual(t.reg(uc,i),v)

    def test_untranslated_and_reserved_names_native_fallback(self):
        uc=t.machine(self.patched)
        section=p.extract_item_help.archive.aligned_sections(self.regdata)[4][0]
        uc.mem_write(0x08E00000,self.regdata)
        uc.mem_write(t.DATA_BASE+0x2F854C,struct.pack('<I',0x08E00000+section))
        for hook in p.HOOKS:
            for item in (11,227,268,287):
                t.clear_queue(uc);t.run(uc,hook,(item,80,56))
                raw=self.regdata[section+104*(item-1)+4:section+104*(item-1)+20]
                self.assertEqual([row[6] for row in t.queued(uc)],list(struct.unpack('>8H',raw)))
                self.assertTrue(all(row[3]==1 for row in t.queued(uc)))
                self.assertEqual(t.reg(uc,29),t.STACK)

    def test_item_pool_preserves_all_demon_names_at_runtime(self):
        import test_rr12_dname as d
        original=p.m.names.build_table(p.m.names.load_names())
        actual=self.patched[p.m.names.TABLE_FILE:p.m.names.TABLE_FILE+len(original)]
        for start in range(0,len(original),32):
            end=start+original[start:start+32].index(0)+1
            self.assertEqual(actual[start:end],original[start:end])
        d.DnameTests.setUpClass()
        case=d.DnameTests()
        case.uc.mem_write(p.m.names.TABLE_VMA,actual)
        for index in range(321):case.run_case(index)

    @report_pixel_overflows()
    def test_occupied_cave_and_source_hooks_rejected(self):
        for loc in (p.CODE_FILE,p.HOOKS[0]+128,p.HOOKS[1]+128):
            bad=bytearray(self.base);bad[loc]^=1
            with self.assertRaises(ValueError):p.apply_patch(bytes(bad),self.original,self.regdata)

    def test_original_name_records_untouched(self):
        self.assertEqual(len(self.patched),len(self.original))
        allowed=set()
        for region in self.report['regions']:
            start=int(region['offset'],16);allowed.update(range(start,start+region['size']))
        self.assertTrue(all(i in allowed for i,(a,b) in enumerate(zip(self.base,self.patched)) if a!=b))
