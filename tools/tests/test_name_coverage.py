import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import unittest
from pathlib import Path
import audit_name_coverage as p

class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=p.audit((p.ROOT/'game-data/regdata.bin').read_bytes())

    def test_complete_tables_and_reserved_names(self):
        rows=self.result['records'];self.assertEqual(len(rows),542)
        self.assertEqual({(r['section'],r['index']) for r in rows},{(4,i) for i in range(1,288)}|{(5,i) for i in range(1,256)})
        for r in rows:
            if r['status']=='reserved':self.assertFalse(r['en']);self.assertEqual(r['implemented_consumers'],[])
        self.assertEqual(self.result['demon_names']['dynamic_ids'],list(range(256,261)))
        self.assertEqual(self.result['demon_names']['reserved_ids'],[305,*range(313,320)])

    def test_names_help_glyphs_and_consumers_are_independent(self):
        rows={(r['section'],r['index']):r for r in self.result['records']}
        self.assertEqual(rows[4,239]['resolved_jp'],'金丹')
        for i in (86,87,113,129,130,150,151,170,171,190,191):self.assertEqual(rows[4,i]['status'],'translated')
        self.assertTrue(rows[5,125]['help_native_undecided'])
        self.assertNotEqual(rows[5,125]['status'],'reserved')
        self.assertEqual(rows[5,125]['status'],'translated')
        self.assertEqual(rows[5,125]['implemented_consumers'],['analysis skill page and popup','battle/menu spell selection'])
        self.assertEqual(rows[5,9]['en'],'Zio')
        self.assertEqual(rows[5,46]['en'],'Dia')
        self.assertEqual(rows[5,223]['en'],'Escape')
        self.assertEqual(self.result['counts']['5']['translated'],208)
        self.assertIsNone(rows[4,86]['candidate_name_storage_verified'])

if __name__=='__main__':unittest.main()
