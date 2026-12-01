"""Frame archive/ISO guards and actual relocated native MIPS control flow.

Unicorn intercepts only external I/O/drawing; this is not GPU or save-file proof.
"""
import sys
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import toolpath  # noqa: E402,F401

import base_files
import iso9660
import mig
import patch_frame_type4 as p
import patch_config_text as config
import test_config_text
import test_menu_ui as t
from test_menu_help import expected
from text_width_checks import report_pixel_overflows
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.mips_const import UC_MIPS_REG_PC

CONFIG = t.DATA_BASE + 0x3EAC30
SAVED = t.DATA_BASE + 0x3F6CF8


class FrameAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = p.read_at(base_files.BASE_ISO, 0x6418000, p.SOURCE_SIZE)
        cls.archive, cls.report = p.build_archive(cls.source)

    def test_round_trip_black_pixels_and_original_identity(self):
        original, _ = p.parse_archive(self.source)
        new, offsets = p.parse_archive(self.archive, 4)
        self.assertEqual(p.pack_sections(original), self.source)
        self.assertEqual(new[:3], original[:3])
        self.assertEqual(new[-1], original[-1])
        self.assertEqual(offsets, [0x20, 0x20340, 0x40660, 0x60980, 0x80CA0])
        self.assertEqual(len(self.archive), 527536)
        self.assertEqual(new[3][:0x80], original[0][:0x80])
        self.assertEqual(new[3][0x80 + 130560:], original[0][0x80 + 130560:])
        decoded = mig.decode(new[3])
        self.assertEqual(len(decoded['indices']), 480 * 272)
        self.assertEqual(set(decoded['palette'][x] for x in decoded['indices']), {(0, 0, 0, 255)})

    def test_malformed_archive_rejected(self):
        for offset in (0, 4, 20, 32, 32 + 0x44, 32 + 0x48, 32 + 0x4C,
                       0x60980, len(self.source) - 1):
            bad = bytearray(self.source); bad[offset] ^= 1
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                p.build_archive(bytes(bad))
        for bad in (b'', self.source[:-1], self.source + b'\0'):
            with self.assertRaises(ValueError):
                p.build_archive(bad)
        # Validate palette guard even independently of the retail hash guard.
        bad = bytearray(self.source); bad[32 + 0x80 + 130560 + 0x50 + 3] = 0
        with patch.dict(p.LAYOUT, source_sha256=p.sha256(bad)), self.assertRaisesRegex(ValueError, 'opaque black'):
            p.build_archive(bytes(bad))

    def test_directory_update_preserves_filename_and_xa(self):
        writes, report = p.plan_iso_writes(base_files.BASE_ISO, self.archive)
        self.assertEqual(writes[0][0], 0x5DF800)
        self.assertEqual(len(writes[0][1]), 258 * 2048)
        self.assertEqual(writes[0][1][:len(self.archive)], self.archive)
        self.assertFalse(any(writes[0][1][len(self.archive):]))
        off, new = writes[1]
        raw = p.read_at(base_files.BASE_ISO, off, len(new))
        for start, end in ((0, 2), (18, len(raw))):
            self.assertEqual(raw[start:end], new[start:end])
        self.assertEqual(struct.unpack_from('<I', new, 2)[0], 0xBBF)
        self.assertEqual(struct.unpack_from('>I', new, 6)[0], 0xBBF)
        self.assertEqual(struct.unpack_from('<I', new, 10)[0], p.OUTPUT_SIZE)
        self.assertEqual(struct.unpack_from('>I', new, 14)[0], p.OUTPUT_SIZE)
        self.assertEqual(p.update_record(new, 0xC830, p.SOURCE_SIZE), raw)
        for pos in (0, 6, 14, 25, 33):
            bad = bytearray(raw); bad[pos] ^= 1
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                p.update_record(bad, 0xBBF, p.OUTPUT_SIZE)
        for region in ((0x5DF800, 0x5DF801), (off, off + 1)):
            with self.assertRaisesRegex(ValueError, 'overlap'):
                p.plan_iso_writes(base_files.BASE_ISO, self.archive, [region])

    def test_iso_reindex_preserves_source_and_checks_other_declared_relocations(self):
        with tempfile.TemporaryDirectory() as temp:
            candidate = Path(temp) / 'candidate.iso'
            shutil.copyfile(base_files.BASE_ISO, candidate)
            writes, _ = p.plan_iso_writes(base_files.BASE_ISO, self.archive)
            with candidate.open('r+b') as f:
                for off, raw in writes:
                    f.seek(off); f.write(raw)
            p.verify_iso(base_files.BASE_ISO, candidate, self.archive)
            icon = iso9660.index_iso(candidate)['/PSP_GAME/ICON0.PNG']
            # Simulate an explicitly planned launcher size change; a blanket
            # exception for launcher files would miss the second corruption.
            change = dict(iso_path='/PSP_GAME/ICON0.PNG', source_offset=icon['lba'] * 2048,
                          source_size=icon['size'], offset=icon['lba'] * 2048,
                          size=icon['size'] - 1, directory_record_offset=icon['record_offset'])
            with candidate.open('r+b') as f:
                f.seek(icon['record_offset'] + 10)
                f.write(struct.pack('<I', change['size']) + struct.pack('>I', change['size']))
            with self.assertRaisesRegex(ValueError, 'unrelated'):
                p.verify_iso(base_files.BASE_ISO, candidate, self.archive)
            p.verify_iso(base_files.BASE_ISO, candidate, self.archive, [change])
            with candidate.open('r+b') as f:
                f.seek(icon['record_offset'] + 10)
                f.write(struct.pack('<I', change['size'] - 1))
            with self.assertRaises(ValueError):
                p.verify_iso(base_files.BASE_ISO, candidate, self.archive, [change])

    def test_destination_rejects_occupied_unaligned_outside_and_overlap(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'gap.iso'; path.write_bytes(bytes(8192))
            p.validate_destination(path, 2048, 4096, [(0, 2048), (6144, 8192)])
            for off, size, occupied in ((1, 2048, []), (2048, 1, []), (6144, 4096, []),
                                        (2048, 4096, [(4096, 8192)])):
                with self.assertRaises(ValueError):
                    p.validate_destination(path, off, size, occupied)
            with path.open('r+b') as f:
                f.seek(4096); f.write(b'x')
            with self.assertRaisesRegex(ValueError, 'not zero'):
                p.validate_destination(path, 2048, 4096, [])

    def test_occupied_iso_files_directories_and_path_tables(self):
        index = iso9660.index_iso(base_files.BASE_ISO)
        eboot = index['/PSP_GAME/SYSDIR/EBOOT.BIN']
        directory = index['/PSP_GAME/USRDIR']
        pvd = p.read_at(base_files.BASE_ISO, 16 * 2048, 2048)
        tables = [struct.unpack_from(fmt, pvd, off)[0] for fmt, off in
                  (('<I', 140), ('<I', 144), ('>I', 148), ('>I', 152))]
        for lba in (eboot['lba'], directory['lba'], *tables):
            if not lba:
                continue
            with patch.dict(p.LAYOUT, destination_offset=hex(lba * 2048)), self.assertRaisesRegex(ValueError, 'overlap'):
                p.plan_iso_writes(base_files.BASE_ISO, self.archive)


class FramePatchTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        cls.original = base_files.SOURCE_EBOOT.read_bytes()
        base, _, _ = t.options.apply_patch(cls.original)
        cls.base, _ = config.apply_patch(base, cls.original)
        cls.patched, cls.report = p.apply_patch(cls.base, cls.original)

    def test_only_declared_bytes_changed_and_renderer_untouched(self):
        ranges = [(int(e['offset'], 16), e['size']) for e in self.report['regions']]
        changed = {i for i, (a, b) in enumerate(zip(self.base, self.patched)) if a != b}
        allowed = {i for off, size in ranges for i in range(off, off + size)}
        self.assertTrue(changed <= allowed)
        self.assertEqual(len(self.base), len(self.patched))
        for start, end in ((0xC1D0 + 128, 0xC358 + 128), (0x17D01C, 0x17D094),
                           (0x36148 + 128, 0x36194 + 128), (0x36B54 + 128, 0x36B78 + 128)):
            self.assertEqual(self.patched[start:end], self.base[start:end])

    def test_stage_instruction_and_relocation_conflicts_rejected(self):
        for off in [int(e['offset'], 16) for e in self.report['regions']] + [config.CODE_FILE, 0xEFC7C, 0x361F8]:
            bad = bytearray(self.base); bad[off] ^= 1
            with self.subTest(off=off), self.assertRaises(ValueError):
                p.apply_patch(bytes(bad), self.original)
        with self.assertRaises(ValueError):
            p.apply_patch(self.patched, self.original)
        with patch.object(config.menu, 'relocations', return_value=[(p.COPY_START + 128, 5, {})]), self.assertRaisesRegex(ValueError, 'relocation'):
            p.apply_patch(self.base, self.original)


class FrameCPUTests(test_config_text.ConfigTests):
    @classmethod
    @report_pixel_overflows()
    def setUpClass(cls):
        super().setUpClass()
        cls.config_only = cls.patched
        cls.patched, cls.frame_report = p.apply_patch(cls.config_only, cls.original)

    def test_all_four_native_label_loops_and_stack_boundaries(self):
        for value in range(4):
            uc = self.machine()
            t.reg(uc, 16, CONFIG); uc.mem_write(CONFIG + 9, bytes([value]))
            sp = t.reg(uc, 29)
            labels = b''.join(config.encode_row(e) for e in p.label_rows())
            self.assertEqual(bytes(uc.mem_read(sp + 0x130, 48)), labels)
            reads = []
            def memory(uc, access, address, size, value, data):
                if sp + 0x130 <= address < sp + 0x160:
                    reads.append((address, size))
            uc.hook_add(UC_HOOK_MEM_READ, memory)
            before = bytes(uc.mem_read(sp, 0x200))
            self.run_loop(uc, 0x36148, 0x36194)
            self.assertEqual(self.draws, expected(f'Type {value + 1}', 174, 195, 5, 0xFFFFFFFF))
            self.assertEqual(self.native, [])
            self.assertTrue(reads)
            self.assertTrue(all(sp + 0x130 + value * 12 <= a and a + n <= sp + 0x13C + value * 12 for a, n in reads))
            self.assertEqual(bytes(uc.mem_read(sp, 0x200)), before)
            old = self.machine(self.config_only)
            old_stack = bytes(old.mem_read(sp, 0x200))
            self.assertEqual(before[:0x154], old_stack[:0x154])
            self.assertEqual(before[0x160:], old_stack[0x160:])
            if value < 3:
                t.reg(old, 16, CONFIG); old.mem_write(CONFIG + 9, bytes([value]))
                self.run_loop(old, 0x36148, 0x36194)
                self.assertEqual(self.draws, expected(f'Type {value + 1}', 174, 195, 5, 0xFFFFFFFF))

    def test_screen_labels_remain_normal_wide1_wide2(self):
        for image in (self.config_only, self.patched):
            for value, label in enumerate(('Normal', 'Wide 1', 'Wide 2')):
                uc = self.machine(image)
                t.reg(uc, 16, CONFIG)
                uc.mem_write(CONFIG + 8, bytes([value, 3]))
                self.run_loop(uc, 0x360F0, 0x3613C)
                self.assertEqual(self.draws, expected(label, 174, 177, 5, 0xFFFFFFFF))
                self.assertEqual(self.native, [])

    def test_screen_selection_still_reaches_both_wide_modes(self):
        outcomes = []
        for image in (self.config_only, self.patched):
            results = []
            for value in range(3):
                for button in (0, 0x20, 0x80):
                    uc = self.machine(image)
                    t.reg(uc, 19, (CONFIG + 0x8000) & 0xFFFF0000)
                    uc.mem_write(CONFIG + 8, bytes([value, 3]))
                    sp = t.reg(uc, 29)
                    mapping = bytes(uc.mem_read(sp + 0x1A0, 3))
                    arrows, modes = [], []
                    def hook(uc, address, size, data):
                        if address == t.BASE + 0x35C14:
                            uc.emu_stop(); return
                        if address == t.BASE + 0xCB8:
                            t.reg(uc, 2, int(t.reg(uc, 4) == button))
                        elif address == t.BASE + 0x6208:
                            arrows.append(t.reg(uc, 4))
                        elif address == t.BASE + 0x37010:
                            modes.append(t.reg(uc, 4))
                        elif address != t.BASE + 0xC6D8:
                            return
                        uc.reg_write(UC_MIPS_REG_PC, t.reg(uc, 31))
                    uc.hook_add(UC_HOOK_CODE, hook)
                    uc.emu_start(t.BASE + 0x36AB8, t.STOP, count=5000)
                    self.assertEqual(uc.reg_read(UC_MIPS_REG_PC), t.BASE + 0x35C14)
                    want = min(2, value + 1) if button == 0x20 else max(0, value - 1) if button == 0x80 else value
                    self.assertEqual(bytes(uc.mem_read(CONFIG + 8, 2)), bytes([want, 3]))
                    self.assertEqual(modes, [mapping[want]])
                    self.assertEqual(len(arrows), 2 if value == 1 else 1)
                    results.append((value, button, mapping, arrows, modes))
            outcomes.append(results)
        self.assertEqual(*outcomes)

    def test_native_copy_writes_exactly_48_bytes(self):
        uc = t.machine(self.patched)
        t.reg(uc, 29, t.STACK); t.reg(uc, 6, t.BASE + p.FRAME_ROWS[0] - 128)
        uc.mem_write(t.STACK, bytes([0xA5]) * 0x200)
        writes = []
        uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, addr, size, value, data: writes.append((addr, size)))
        uc.emu_start(t.BASE + p.COPY_START, t.BASE + p.COPY_END, count=100)
        self.assertEqual(writes, [(t.STACK + 0x130 + i, 4) for i in range(0, 48, 4)])
        self.assertEqual(bytes(uc.mem_read(t.STACK + 0x130, 48)), b''.join(config.encode_row(e) for e in p.label_rows()))
        self.assertEqual(bytes(uc.mem_read(t.STACK + 0x160, 16)), bytes([0xA5]) * 16)

    def test_native_selection_limits_and_arrow_visibility(self):
        arrows_by_value = {}
        for value in range(4):
            for button in (0, 0x20, 0x80):
                uc = t.machine(self.patched); arrows, loads = [], []
                t.reg(uc, 29, t.STACK); t.reg(uc, 19, (CONFIG + 0x8000) & 0xFFFF0000)
                uc.mem_write(CONFIG + 8, bytes([2, value]))
                def hook(uc, addr, size, data):
                    if addr in (t.BASE + 0x35C14, t.BASE + 0x35C18):
                        uc.emu_stop(); return
                    if addr == t.BASE + 0xCB8:
                        t.reg(uc, 2, int(t.reg(uc, 4) == button))
                    elif addr == t.BASE + 0x6208:
                        arrows.append(t.reg(uc, 4))
                    elif addr == t.BASE + 0x37084:
                        loads.append(t.reg(uc, 4))
                    elif addr != t.BASE + 0xC6D8:
                        return
                    uc.reg_write(UC_MIPS_REG_PC, t.reg(uc, 31))
                uc.hook_add(UC_HOOK_CODE, hook)
                uc.emu_start(t.BASE + 0x36B9C, t.STOP, count=5000)
                self.assertIn(uc.reg_read(UC_MIPS_REG_PC), (t.BASE + 0x35C14, t.BASE + 0x35C18))
                want = min(3, value + 1) if button == 0x20 else max(0, value - 1) if button == 0x80 else value
                self.assertEqual(bytes(uc.mem_read(CONFIG + 8, 2)), bytes([2, want]))
                self.assertEqual(loads, [] if want == value else [want])
                self.assertEqual(len(arrows), 1 if value in (0, 3) else 2)
                arrows_by_value[value] = arrows
        self.assertNotEqual(arrows_by_value[0], arrows_by_value[3])
        self.assertEqual(arrows_by_value[1], arrows_by_value[2])
        self.assertEqual(set(arrows_by_value[1]), set(arrows_by_value[0] + arrows_by_value[3]))

    def test_native_footer_check_rejects_old_archive_and_accepts_new(self):
        source = p.read_at(base_files.BASE_ISO, 0x6418000, p.SOURCE_SIZE)
        archive, _ = p.build_archive(source)
        broken = bytearray(archive); broken[0x80CA0] ^= 1
        for data, footer, result in ((source, 3, 1), (source, 4, 0),
                                     (archive, 4, 1), (bytes(broken), 4, 0)):
            uc = t.machine(self.patched)
            pointer = 0x08E00000
            uc.mem_write(pointer, data)
            # Real archive locator and footer comparison, with no stub.
            t.run(uc, 0x2290, (pointer, footer))
            self.assertEqual(t.reg(uc, 2), result)

    def test_native_file_resolver_uses_relocated_archive(self):
        # Execute the real filename lookup/strcmp loop at 24c4; intercept only
        # sceIoOpen after substitution. The previous I/O stub hid this bug.
        for image, wanted in ((self.config_only, p.RAW_PATH_SOURCE.rstrip(b'\0')),
                              (self.patched, p.raw_frame_path().rstrip(b'\0'))):
            uc = t.machine(image); opened = []
            def cstring(address):
                result = bytearray()
                while True:
                    byte = bytes(uc.mem_read(address + len(result), 1))
                    if byte == b'\0':
                        return bytes(result)
                    result.extend(byte)
                    self.assertLess(len(result), 256)
            def hook(uc, addr, size, data):
                if addr == t.BASE + 0xD1A18:
                    opened.append((cstring(t.reg(uc, 4)), t.reg(uc, 5), t.reg(uc, 6)))
                    t.reg(uc, 2, 7)
                    uc.reg_write(UC_MIPS_REG_PC, t.reg(uc, 31))
            uc.hook_add(UC_HOOK_CODE, hook)
            pointer = 0x08E00000
            uc.mem_write(pointer, b'disc0:/PSP_GAME/USRDIR/frame.bin\0')
            t.run(uc, 0x24C4, (pointer, 1, 0x1FF))
            self.assertEqual(opened, [(wanted, 1, 0x1FF)])
            self.assertEqual(t.reg(uc, 2), 7)
            if image == self.patched:
                sector, size = wanted.split(b'sce_lbn')[1].split(b'_size')
                self.assertEqual(int(sector, 16) * 2048, int(p.LAYOUT['destination_offset'], 0))
                self.assertEqual(int(size, 16), p.OUTPUT_SIZE)

    def test_native_loader_selection_size_footer_retry_and_cleanup(self):
        for value in range(4):
            for failure in (None, 'short', 'long', 'old-size', 'footer'):
                uc = t.machine(self.patched); events = []; reads = 0
                pointer = 0x08E00000
                def hook(uc, addr, size, data):
                    nonlocal reads
                    elf = addr - t.BASE
                    if elf == 0x2174:
                        reads += 1; events.append('read')
                        size = p.OUTPUT_SIZE
                        if reads == 1:
                            size = {'short': size - 1, 'long': size + 1, 'old-size': p.SOURCE_SIZE}.get(failure, size)
                        uc.mem_write(t.reg(uc, 5), struct.pack('<I', pointer))
                        uc.mem_write(t.reg(uc, 6), struct.pack('<I', size))
                    elif elf == 0x2290:
                        self.assertEqual((t.reg(uc, 4), t.reg(uc, 5)), (pointer, 4))
                        events.append('footer'); t.reg(uc, 2, int(not (failure == 'footer' and reads == 1)))
                    elif elf == 0x2844:
                        self.assertEqual(tuple(t.reg(uc, i) for i in (4, 5, 6)), (pointer, 1, value))
                        events.append('decode')
                    elif elf in (0x1818, 0x2200):
                        self.assertEqual(t.reg(uc, 4), pointer)
                        events.append('reject-free' if elf == 0x1818 else 'archive-free')
                    elif elf == 0xD1B20:
                        events.append('wait')
                    else:
                        return
                    uc.reg_write(UC_MIPS_REG_PC, t.reg(uc, 31))
                uc.hook_add(UC_HOOK_CODE, hook)
                t.run(uc, 0x37084, (value,))
                retry = ['read', 'footer', 'reject-free', 'wait'] if failure else []
                self.assertEqual(events, retry + ['read', 'footer', 'decode', 'archive-free'])
                self.assertEqual(t.reg(uc, 29), t.STACK)

    def test_native_initialize_accept_and_cancel_preserve_frame_byte(self):
        for value in range(4):
            uc = t.machine(self.patched)
            calls = []
            def hook(uc, addr, size, data):
                if addr in (t.BASE + 0x37010, t.BASE + 0x37084):
                    calls.append((addr - t.BASE, t.reg(uc, 4)))
                    uc.reg_write(UC_MIPS_REG_PC, t.reg(uc, 31))
            uc.hook_add(UC_HOOK_CODE, hook)
            uc.mem_write(SAVED + 0xCC, bytes([1, 5, 2, value]))
            t.run(uc, 0x3552C)
            self.assertEqual(bytes(uc.mem_read(CONFIG + 9, 1)), bytes([value]))
            # Native accept transfers the temporary frame byte directly.
            t.reg(uc, 29, t.STACK); t.reg(uc, 19, (CONFIG + 0x8000) & 0xFFFF0000)
            uc.mem_write(t.STACK + 0x1A0, bytes([0, 1, 2]))
            uc.mem_write(CONFIG + 8, bytes([2, 3]))
            uc.emu_start(t.BASE + 0x36CE4, t.BASE + 0x3661C, count=1000)
            self.assertEqual(bytes(uc.mem_read(SAVED + 0xCC, 4)), bytes([1, 5, 2, 3]))
            # Native cancel reloads the saved byte, not the edited temporary one.
            uc.mem_write(SAVED + 0xCF, bytes([value])); uc.mem_write(CONFIG + 9, b'\x03')
            calls.clear()
            uc.emu_start(t.BASE + 0x36DCC, t.BASE + 0x362E4, count=1000)
            self.assertEqual(calls, [(0x37010, 2), (0x37084, value)])


if __name__ == '__main__':
    unittest.main()
