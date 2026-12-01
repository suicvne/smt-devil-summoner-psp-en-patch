#!/usr/bin/env python3
"""Execute RR12 MIPS bytes with Unicorn; this does not test PPSSPP rendering.

Run with a Python environment containing `unicorn` (the patch/build itself
uses only the standard library and the project's existing Pillow dependency).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
import struct
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN
from unicorn import UC_HOOK_MEM_WRITE
from unicorn.mips_const import UC_MIPS_REG_0, UC_MIPS_REG_PC

import patch_demon_name_reroute as patch
import patch_dialogue_reroute as r
import extract_demon_names as extract
from test_menu_ui import machine, DATA_BASE


class DnameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = patch.load_names()
        cls.uc = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_LITTLE_ENDIAN)
        cls.uc.mem_map(0x08800000, 0x800000)
        cls.uc.mem_write(r.LOAD_BASE + patch.CAVE_ELF,
                         b"".join(ins.little_endian for ins in patch.build_cave()))
        cls.uc.mem_write(patch.TABLE_VMA, patch.build_table(cls.entries))
        cls.ctx = 0x08E00000
        cls.writes = []
        cls.uc.hook_add(UC_HOOK_MEM_WRITE,
                        lambda uc, access, address, size, value, data: cls.writes.append((address, size)))

    def run_case(self, demon_id, row=1, column=3):
        uc = self.uc
        before = bytearray(b"\x55" * 0x900)
        struct.pack_into("<I", before, 0x20, row & 0xFFFFFFFF)
        if 0 <= row < 12:
            struct.pack_into("<I", before, 0x38 + row * 4, column & 0xFFFFFFFF)
        uc.mem_write(self.ctx, bytes(before))
        uc.mem_write(patch.DEMON_ID_VMA, struct.pack("<H", demon_id))
        saved = {index: (self.ctx if index == 16 else 0x08FF0000 if index == 29 else 0x12000000 + index)
                 for index in list(range(16, 24)) + [29, 31]}
        for index, value in saved.items():
            uc.reg_write(UC_MIPS_REG_0 + index, value)
        self.writes.clear()
        uc.emu_start(r.LOAD_BASE + patch.CAVE_ELF,
                     r.LOAD_BASE + r.SETUP_COMMON_RETURN_ELF, count=2000)
        self.assertEqual(uc.reg_read(UC_MIPS_REG_PC), r.LOAD_BASE + r.SETUP_COMMON_RETURN_ELF)
        expected = bytearray(before)
        rendered = []
        if 0 <= row < 12 and 0 <= column < 40:
            text = self.entries[demon_id - 1]["en_name"] if 1 <= demon_id <= 319 else ""
            text = (text or "??")[:40 - column]
            # Independent reference for the Latin/name punctuation subset.
            charset = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.! ,"  # letters below
            codes = {c: i + 1 for i, c in enumerate(charset[:62])}
            codes.update({" ": 96, "?": 66, "'": 67, "-": 69, ".": 63})
            rendered = [0x100 | codes[c] for c in text]
            for offset, value in enumerate(rendered):
                struct.pack_into("<I", expected, 0xA4 + row * 160 + (column + offset) * 4, value)
            struct.pack_into("<I", expected, 0x38 + row * 4, column + len(rendered))
        self.assertEqual(bytes(uc.mem_read(self.ctx, len(before))), bytes(expected))
        for address, size in self.writes:
            allowed = [(self.ctx + 0x38 + row * 4, 4)] + [
                (self.ctx + 0xA4 + row * 160 + (column + i) * 4, 4) for i in range(len(rendered))]
            self.assertIn((address, size), allowed)
        for index, value in saved.items():
            self.assertEqual(uc.reg_read(UC_MIPS_REG_0 + index), value)
        if not 0 <= row < 12:
            self.assertEqual(self.writes, [])

    def test_every_catalog_id_and_unknown_bounds(self):
        for demon_id in list(range(321)) + [0xFFFF]:
            with self.subTest(demon_id=demon_id):
                self.run_case(demon_id)

    def test_row_and_column_boundaries(self):
        for row in (0, 1, 11, 12, 0xFFFFFFFF):
            for column in (0, 24, 25, 39, 40, 41, 0xFFFFFFFF):
                for demon_id in (120, 122, 124, 0x100, 0xFFFF):
                    with self.subTest(row=row, column=column, demon_id=demon_id):
                        self.run_case(demon_id, row, column)

    def test_native_archive_accessor_and_name_resolver(self):
        """Execute original instructions to validate alignment and ID indexing."""
        original = r.DEFAULT_INPUT.read_bytes()
        regdata = extract.read_regdata(extract.DEFAULT_ISO)
        sections = extract.aligned_sections(regdata)
        uc = machine(original)
        archive = 0x08E00000
        outputs, stop = 0x08FF0000, 0x08802000
        uc.mem_write(archive, regdata)
        # Execute the native instructions after applying PSP segment-based
        # relocations. Raw low-address tests missed the RR12 ID-address bug.
        for index, (offset, section) in enumerate(sections):
            for reg, value in ((4, archive), (5, index), (6, outputs), (7, outputs + 4), (31, stop)):
                uc.reg_write(UC_MIPS_REG_0 + reg, value)
            uc.emu_start(r.LOAD_BASE + 0x2220, stop, count=1000)
            self.assertEqual(struct.unpack("<II", uc.mem_read(outputs, 8)), (archive + offset, len(section)))
        uc.mem_write(DATA_BASE + 0x2F8554, struct.pack("<I", archive + sections[6][0]))
        for demon_id in range(1, 320):
            uc.reg_write(UC_MIPS_REG_0 + 4, demon_id)
            uc.reg_write(UC_MIPS_REG_0 + 31, stop)
            uc.emu_start(r.LOAD_BASE + 0x74360, stop, count=100)
            expected = DATA_BASE + 0x3F6D2C if 0x100 <= demon_id <= 0x104 else archive + sections[6][0] + (demon_id - 1) * 8
            self.assertEqual(uc.reg_read(UC_MIPS_REG_0 + 2), expected)

    def test_extractor_rejects_truncated_sections(self):
        with self.assertRaises(ValueError):
            extract.aligned_sections(b"\x20\0\0\0")
        regdata = extract.read_regdata(extract.DEFAULT_ISO)
        with self.assertRaises(ValueError):
            extract.aligned_sections(regdata[:-16])


if __name__ == "__main__":
    unittest.main(verbosity=2)
