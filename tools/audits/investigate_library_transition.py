#!/usr/bin/env python3
"""Read an ISO and reproduce map-marker corruption / conditional glyph persistence.

This is an offline investigation, not a full hardware transition reproduction.
Requires the project's Unicorn test environment. Does not modify the ISO.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import toolpath  # noqa: F401
import base_files
import test_menu_ui as t
import test_overworld_names as ow

MAP_FILE = 0x172F18
MAP_CELLS = 6 * 35 * 35


def markers(image):
    result = {}
    for index, value in enumerate(struct.unpack_from(f'<{MAP_CELLS}H', image, MAP_FILE)):
        if value & 0xF0 in (0x10, 0x20):
            result.setdefault(value >> 8, (index // 1225, index % 35, index % 1225 // 35))
    return result


def native_scan(image, ident):
    """Run the native six-map return-position search, stopping before follow-up work."""
    uc = t.machine(image)
    t.reg(uc, 5, ident)
    t.reg(uc, 29, t.STACK)
    def stop(uc, address, size, data):
        if address in (t.BASE + 0xA1D70, t.BASE + 0xA1D48):
            uc.emu_stop()
    uc.hook_add(t.UC_HOOK_CODE, stop, begin=t.BASE+0xA1D48, end=t.BASE+0xA1D70)
    uc.emu_start(t.BASE + 0xA1C9C, t.STOP, count=1000000)
    pc = uc.reg_read(t.UC_MIPS_REG_PC)
    assert pc in (t.BASE + 0xA1D70, t.BASE + 0xA1D48), hex(pc)
    if pc == t.BASE + 0xA1D48:
        return None
    return list(struct.unpack('<I', uc.mem_read(ow.p.STATE - 0x20, 4))) + [t.reg(uc, 8), t.reg(uc, 9)]


def glyph_case(image, release_slot, expect_fixed=False):
    case = ow.OverworldTests()
    case.patched = image
    uc = case.machine()
    if release_slot is not None:
        t.run(uc, 0x9EFA0, (release_slot,))
    # Do not use banner(): it resets the queue, masking the lifecycle condition.
    uc.mem_write(ow.p.STATE + 0x10, struct.pack('<I', 0))
    case.execute(uc, 0xA3678, stop=0xA380C, skip=(0xA3F90,))
    before = [list(row) for row in t.queued(uc) if row[3] == 0x5252]
    for _ in range(3):
        t.run(uc, 0x9EFD0)
    after = [list(row) for row in t.queued(uc) if row[3] == 0x5252]
    assert len(before) == 21
    if release_slot is None or expect_fixed:
        assert after == []
    else:
        assert len(after) == 1 and after[0][6] == t.CODES['H']
        assert after[0][:2] == [84, 226]
    return {'released_slot': release_slot, 'english_before_clear': len(before),
            'english_after_three_clears': after}


def investigate(iso, expect_fixed=False):
    offset, size = base_files.extent('eboot')
    with iso.open('rb') as stream:
        stream.seek(offset)
        image = stream.read(size)
    assert len(image) == size
    original = t.p.r.DEFAULT_INPUT.read_bytes()
    old, new = markers(original), markers(image)
    changed = []
    for ident in sorted(old.keys() | new.keys()):
        if old.get(ident) != new.get(ident):
            a, b = native_scan(original, ident), native_scan(image, ident)
            assert a == (list(old[ident]) if ident in old else None)
            assert b == (list(new[ident]) if ident in new else None), (ident, b, new.get(ident))
            changed.append({'destination_id': ident, 'original': a, 'patched': b})
    if expect_fixed:
        import overworld_integrity
        overworld_integrity.verify(image, original)
        assert changed == []
        for ident in old:
            assert native_scan(image, ident) == list(old[ident])
    end = MAP_FILE + MAP_CELLS * 2
    return {'iso': str(iso.resolve()), 'eboot_sha256': hashlib.sha256(image).hexdigest(),
            'map_file_range': [hex(MAP_FILE), hex(end)],
            'changed_map_bytes': sum(a != b for a, b in zip(original[MAP_FILE:end], image[MAP_FILE:end])),
            'native_destination_scan_differences': changed,
            'glyph_lifecycle': [glyph_case(image, slot, expect_fixed) for slot in (None, 0, 1)],
            'limitations': ['Reserved-slot release is an injected precondition; its exact in-game caller is not yet identified.',
                            'Destination IDs are native marker IDs; the library ID has not yet been resolved.',
                            'No hardware execution or full scene-transition emulation is claimed.']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument("--expect-fixed", action="store_true")
    args = parser.parse_args()
    print(json.dumps(investigate(args.iso, args.expect_fixed), indent=2))
