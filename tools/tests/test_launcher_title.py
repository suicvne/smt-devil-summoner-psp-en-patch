"""Title edits preserve unrelated metadata and PBP payload offsets."""
import sys
import struct
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import launcher_title as p


def fixture():
    keys = b'TITLE\0DISC_ID\0'
    values = 52 + len(keys)
    return (struct.pack('<4s4I', b'\0PSF', 0x101, 52, values, 2)
            + struct.pack('<HHIII', 0, 0x204, 4, 16, 0)
            + struct.pack('<HHIII', 6, 0x204, 5, 8, 16)
            + keys + b'Old\0'.ljust(16, b'\0') + b'GAME\0'.ljust(8, b'\0'))


class TitleTests(unittest.TestCase):
    def test_unicode_and_other_metadata_preserved(self):
        source = fixture()
        result, report = p.patch(source, '悪魔 EN')
        self.assertEqual(len(result), len(source))
        self.assertEqual(result[-8:], source[-8:])
        self.assertEqual(result[:24], source[:24])
        self.assertEqual(result[28:65], source[28:65])
        self.assertEqual(report['title'], '悪魔 EN')
        self.assertEqual(p.patch(result, '悪魔 EN')[0], result)

    def test_limits_and_invalid_inputs(self):
        p.patch(fixture(), 'a' * 15)
        for title in ('a' * 16, '悪' * 6, '', 'x\0y', 123):
            with self.assertRaises(ValueError):
                p.patch(fixture(), title)
        for data in (b'', fixture()[:-1], fixture().replace(b'TITLE', b'OTHER')):
            with self.assertRaises(ValueError):
                p.patch(data, 'New')

    def test_pbp_extent(self):
        sfo = fixture()
        start = 40
        end = start + len(sfo)
        header = struct.pack('<4s9I', b'\0PBP', 0x10000, start, *([end] * 7))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'EBOOT.PBP'
            path.write_bytes(header + sfo + b'payload')
            self.assertEqual(p.locate(path), (40, sfo))

    def test_build_configuration(self):
        import translation_manifest
        self.assertNotIn(Path("launcher_title.json"), translation_manifest.catalog_files())
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "launcher_title.json"
            config.write_text('{"title": null}')
            self.assertEqual(p.apply(Path("unused.iso"), config=config)[0], [])
        translation_manifest.validate()

    def test_real_iso_when_available(self):
        import base_files
        if not base_files.BASE_ISO.exists():
            self.skipTest('base ISO unavailable')
        offset, source = p.locate(base_files.BASE_ISO)
        result, report = p.patch(source, 'Shin Megami Tensei: Devil Summoner')
        self.assertGreater(offset, 0)
        self.assertEqual(len(result), len(source))
        self.assertTrue(report['changed'])


if __name__ == '__main__':
    unittest.main()
