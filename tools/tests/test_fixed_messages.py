#!/usr/bin/env python3
"""Content and binary-boundary checks for the full fixed-message translation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import tempfile
import unittest
from pathlib import Path

import extract_demon_names as native
import extract_eboot_fixed_messages as extraction
import patch_eboot_fixed_messages as fixed


class FixedMessageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = fixed.DEFAULT_EBOOT_IN.read_bytes()
        cls.regdata = native.read_regdata(native.DEFAULT_ISO)
        cls.original = extraction.extract(cls.source, cls.regdata)
        cls.translations = fixed.parse_translation_file(fixed.DEFAULT_INPUT)

    def test_native_character_slot_alignment(self):
        chars = native.character_table(self.regdata)
        self.assertEqual(len(chars), 1529)
        self.assertEqual(chars[0x10E], "×")
        self.assertEqual(chars[0x10F], "÷")
        self.assertEqual(chars[0x30E], "素")
        self.assertEqual(self.original["records"][0]["jp_text"], "オオ…　オヌシハ　素晴ラシイ…<PAUSE><END>")
        self.assertIn("ボク", self.original["records"][0x47]["jp_text"])

    def test_all_records_and_controls(self):
        self.assertEqual(set(self.translations), set(range(0x71)))
        patched, log = fixed.apply_patch(self.source, self.translations)
        self.assertEqual(len(fixed.verify_records(patched, log)), 113)
        self.assertFalse(any(entry["stub"] for entry in log))
        for record in self.original["records"]:
            index = record["index"]
            with self.subTest(index=index):
                raw = fixed.build_record(self.translations[index])
                words = list(struct.unpack("<23H", raw))
                through_end = words[1:words.index(0x8000) + 1]
                self.assertEqual([word for word in through_end if word >= 0x8000], record["controls"])
                self.assertEqual(fixed.decode_record(raw), self.translations[index] + "<END>")
        start = fixed.TABLE_FILE
        end = start + fixed.RECORD_SIZE * fixed.RECORD_COUNT
        self.assertEqual(patched[:start], self.source[:start])
        self.assertEqual(patched[end:], self.source[end:])
        self.assertEqual(len(patched), len(self.source))

    def test_pair_order_odd_padding_and_maximum_width(self):
        raw = fixed.build_record("ABC<PAUSE>")
        self.assertEqual(raw[:10], bytes.fromhex("fe00 0c0b 000d 0380 0080"))
        self.assertEqual(fixed.decode_record(fixed.build_record("A" * 40 + "<PAUSE>")), "A" * 40 + "<PAUSE><END>")
        for bad in ("A" * 41 + "<PAUSE>", "A" * 42, "A<END>B", "A[bad]"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fixed.build_record(bad)

    def test_reject_out_of_table_writes(self):
        for index in (-1, 0x71, 0xFFFF):
            with self.subTest(index=index), self.assertRaises(ValueError):
                fixed.apply_patch(self.source, {index: "A<PAUSE>"})
        with self.assertRaises(ValueError):
            fixed.apply_patch(self.source, {}, fill_stubs=0x80)

    def test_reject_invalid_translation_directives(self):
        for content in ("#FIXEDMSG(0x00)\nA\n#FIXEDMSG(0x00)\nB\n",
                        "#FIXEDMSG(0x00)\n// empty\n", "#FIXEDMSG(nope)\nA\n"):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "translation.txt"
                path.write_text(content)
                with self.assertRaises(ValueError):
                    fixed.parse_translation_file(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
