#!/usr/bin/env python3
"""Add a fourth black frame; pure asset/EBOOT transforms and guarded ISO writes.

Apply after patch_config_text. No retail file is ever written by this module.
The renderer, texture slot, screen modes and save layout remain native.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import toolpath  # noqa: E402,F401

import hashlib
import json
import struct
import base_files
import iso9660
import mig
import patch_config_text as config

r = config.r
LAYOUT = base_files.LAYOUT['frame_type4']
TEXTURE_SIZE = 0x20320
SOURCE_SIZE, OUTPUT_SIZE = 0x60990, 0x80CB0
COPY_START, COPY_END = 0x35930, 0x359A0  # ELF offsets
FRAME_ROWS = (0xEFC7C, 0xEFC88, 0xEFC94)
FOOTER = b'PSPCHECK\r\n'
RAW_PATH_FILE = 0xD2EBC
RAW_PATH_SOURCE = b'disc0:/sce_lbn0xc830_size0x60990\0'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def pack_sections(sections):
    out = bytearray(struct.pack('<I', len(sections)))
    out.extend(struct.pack('<' + 'I' * len(sections), *map(len, sections)))
    out.extend(bytes((-len(out)) % 16))
    for section in sections:
        out.extend(section)
        out.extend(bytes((-len(out)) % 16))
    return bytes(out)


def parse_archive(data, textures=3):
    if textures not in (3, 4):
        raise ValueError('unsupported frame texture count')
    sizes = [TEXTURE_SIZE] * textures + [len(FOOTER)]
    if len(data) != (SOURCE_SIZE if textures == 3 else OUTPUT_SIZE):
        raise ValueError('frame archive length mismatch')
    count = struct.unpack_from('<I', data)[0]
    if count != len(sizes) or list(struct.unpack_from('<' + 'I' * count, data, 4)) != sizes:
        raise ValueError('frame section table mismatch')
    offset = mig.align(4 + 4 * count, 16)
    sections, offsets = [], []
    for size in sizes:
        sections.append(data[offset:offset + size])
        offsets.append(offset)
        offset = mig.align(offset + size, 16)
    if sections[-1] != FOOTER or pack_sections(sections) != data:
        raise ValueError('frame footer/padding/round-trip mismatch')
    for section in sections[:-1]:
        layout = mig.parse_layout(section)
        expected = dict(mig_start=0, width=480, height=272, stride=480, bpp=8,
                        pixel_offset=0x80, pixel_size=130560, palette_format='rgba8888')
        if (not section.startswith(mig.MIG_MAGIC)
                or struct.unpack_from('<HH', section, 0x44) != (5, 1)
                or any(layout[k] != v for k, v in expected.items())):
            raise ValueError('unexpected frame MIG layout')
    return sections, offsets


def build_archive(source):
    sections, _ = parse_archive(source)
    if sha256(source) != LAYOUT['source_sha256']:
        raise ValueError('source frame SHA-256 mismatch')
    decoded = mig.decode(sections[0])
    if decoded['palette'][0] != (0, 0, 0, 255):
        raise ValueError('frame palette index zero is not opaque black')
    black = bytearray(sections[0])
    black[0x80:0x80 + 130560] = bytes(130560)
    result = pack_sections([*sections[:3], bytes(black), sections[3]])
    rebuilt, offsets = parse_archive(result, 4)
    decoded = mig.decode(rebuilt[3])
    if (len(decoded['indices']) != 130560
            or any(decoded['palette'][i] != (0, 0, 0, 255) for i in decoded['indices'])
            or rebuilt[:3] != sections[:3]
            or offsets != [0x20, 0x20340, 0x40660, 0x60980, 0x80CA0]):
        raise ValueError('black frame verification failed')
    return result, dict(source_sha256=sha256(source), output_sha256=sha256(result),
                       source_size=len(source), output_size=len(result),
                       section_offsets=offsets, section_sha256=list(map(sha256, rebuilt)),
                       black_pixels=130560, temporary_allocation_increase=TEXTURE_SIZE,
                       runtime_status='pending-PPSSPP-and-PSP')


def label_rows():
    entries = json.loads(config.CATALOG.read_text())['entries']
    rows = [next(e for e in entries if int(e['source_offset'], 16) == off) for off in FRAME_ROWS]
    if any(e['cells'] != 6 for e in rows):
        raise ValueError('frame labels must have six cells')
    return [*rows, dict(en='Type 4', cells=6, max_pixels=rows[0]['max_pixels'])]


def build_label_copy():
    # Incoming a2 is the native relocated, aligned Type 1 source. Copy exactly
    # 36 translated bytes to sp+130..153, then write Type 4 to sp+154..15f.
    # Only v0 is clobbered; the next native instruction reinitializes it.
    # a2/a3 are reinitialized by the next copy. s2, sp, ra and t2 are preserved.
    # No new addresses/jumps/relocations or executable cave are needed.
    words = []
    for off in range(0, 36, 4):
        words.extend((r.lw('v0', off, 'a2'), r.sw('v0', 0x130 + off, 'sp')))
    for i, word in enumerate(struct.unpack('<III', config.encode_row(label_rows()[3]))):
        words.extend((r.lui('v0', word >> 16), r.ori('v0', 'v0', word & 0xFFFF),
                      r.sw('v0', 0x154 + 4 * i, 'sp')))
    raw = struct.pack('<' + 'I' * len(words), *words)
    if len(raw) > COPY_END - COPY_START:
        raise ValueError('frame copy exceeds native code allocation')
    return raw.ljust(COPY_END - COPY_START, b'\0')


def raw_frame_path():
    # Native open at ELF 24c4 substitutes this raw-sector path for frame.bin.
    # Keep its storage and relocation-target address fixed.
    lba = int(LAYOUT['destination_offset'], 0) // iso9660.SECTOR
    raw = f'disc0:/sce_lbn0x{lba:04x}_size0x{OUTPUT_SIZE:x}'.encode() + b'\0'
    if len(raw) > len(RAW_PATH_SOURCE):
        raise ValueError('frame raw-sector path exceeds original storage')
    return raw.ljust(len(RAW_PATH_SOURCE), b'\0')


def apply_patch(source, original):
    if sha256(original) != base_files.KNOWN_EBOOT_SHA256 or len(source) != len(original):
        raise ValueError('frame EBOOT source revision/size mismatch')
    code, stubs = config.build_code()
    if source[config.CODE_FILE:config.CODE_FILE + len(code)] != code:
        raise ValueError('frame requires config wrapper first')
    call = 0x36178 + r.FILE_BIAS
    if source[call:call + 4] != struct.pack('<I', r.j(3, stubs[config.CALLS[0x36178]])):
        raise ValueError('frame config glyph hook changed')
    for off, row in zip(FRAME_ROWS, label_rows()):
        if source[off:off + 12] != config.encode_row(row):
            raise ValueError('frame requires translated native labels')
    if original[RAW_PATH_FILE:RAW_PATH_FILE + len(RAW_PATH_SOURCE)] != RAW_PATH_SOURCE:
        raise ValueError('frame raw-sector source path mismatch')
    patches = [(COPY_START + r.FILE_BIAS, build_label_copy()),
               (RAW_PATH_FILE, raw_frame_path())]
    for elf, before, after in (
        (0x36BB0, 0x24020002, 0x24020003),
        (0x36C2C, 0x2C420002, 0x2C420003),
        (0x370B4, 0x24050003, 0x24050004),
        (0x370B8, 0x3C030006, 0x3C030008),
        (0x370C0, 0x34630990, 0x34630CB0),
    ):
        off = elf + r.FILE_BIAS
        if original[off:off + 4] != struct.pack('<I', before):
            raise ValueError(f'frame original opcode mismatch at {elf:#x}')
        patches.append((off, struct.pack('<I', after)))
    for off, raw in patches:
        if source[off:off + len(raw)] != original[off:off + len(raw)]:
            raise ValueError(f'frame patch conflict at {off:#x}')
    # The source HI16/LO16 at 35928/3592c remains intact. None of the
    # replaced copy instructions or immediate loader/limit words is relocated.
    for loc, _, _ in config.menu.relocations(original):
        if any(off <= loc < off + len(raw) for off, raw in patches):
            raise ValueError(f'unexpected frame relocation at {loc:#x}')
    output = bytearray(source)
    for off, raw in patches:
        output[off:off + len(raw)] = raw
    return bytes(output), dict(
        raw_sector_path=raw_frame_path().rstrip(b'\0').decode(),
        labels=[e['en'] for e in label_rows()],
        regions=[dict(offset=hex(off), size=len(raw), before_sha256=sha256(original[off:off + len(raw)]),
                      after_sha256=sha256(raw)) for off, raw in patches],
        label_storage='native stack sp+0x130..0x15f; next buffer sp+0x160',
        relocation_audit='no modified relocations; native source pointer and glyph JAL retained',
        persistence='native byte at saved_settings+0xCF retained; actual save/restart pending')


def read_at(path, offset, size):
    with path.open('rb') as stream:
        stream.seek(offset)
        data = stream.read(size)
    if len(data) != size:
        raise ValueError('short ISO read')
    return data


def update_record(raw, lba, size):
    if (len(raw) < 34 or raw[0] != len(raw)
            or raw[33:33 + raw[32]].lower() != b'frame.bin'
            or raw[25] != 0
            or struct.unpack_from('<I', raw, 2)[0] != struct.unpack_from('>I', raw, 6)[0]
            or struct.unpack_from('<I', raw, 10)[0] != struct.unpack_from('>I', raw, 14)[0]):
        raise ValueError('invalid frame directory record')
    out = bytearray(raw)
    struct.pack_into('<I', out, 2, lba)
    struct.pack_into('>I', out, 6, lba)
    struct.pack_into('<I', out, 10, size)
    struct.pack_into('>I', out, 14, size)
    return bytes(out)


def validate_destination(path, offset, size, occupied):
    if offset % iso9660.SECTOR or size % iso9660.SECTOR or offset < 0 or size <= 0:
        raise ValueError('frame destination must be sector aligned')
    if offset + size > path.stat().st_size:
        raise ValueError('frame destination outside ISO')
    if any(offset < end and start < offset + size for start, end in occupied):
        raise ValueError('frame destination overlaps occupied/planned extent')
    if any(read_at(path, offset, size)):
        raise ValueError('frame destination is not zero')


def plan_iso_writes(path, archive, planned_regions=()):
    parse_archive(archive, 4)
    index = iso9660.index_iso(path)
    entry = iso9660.lookup(index, LAYOUT['iso_path'])
    old_offset, old_size = int(LAYOUT['source_offset'], 0), int(LAYOUT['source_size'], 0)
    if (entry['lba'] * iso9660.SECTOR, entry['size']) != (old_offset, old_size):
        raise ValueError('frame source extent mismatch')
    source = read_at(path, old_offset, old_size)
    expected, _ = build_archive(source)
    if archive != expected:
        raise ValueError('unexpected generated frame archive')
    record_offset = entry['record_offset']
    raw = read_at(path, record_offset, entry['length'])
    if sha256(raw) != LAYOUT['directory_record_sha256']:
        raise ValueError('frame directory record hash mismatch')
    occupied = [(e['lba'] * iso9660.SECTOR,
                 e['lba'] * iso9660.SECTOR + mig.align(e['size'], iso9660.SECTOR)) for e in index.values()]
    occupied.extend(planned_regions)
    # Account for the root directory, descriptors, and every optional path
    # table. Reject unfamiliar descriptors rather than overlooking extents.
    pvd = read_at(path, 16 * iso9660.SECTOR, iso9660.SECTOR)
    if struct.unpack_from('<I', pvd, 80)[0] * iso9660.SECTOR != path.stat().st_size:
        raise ValueError('ISO volume size mismatch')
    root = iso9660.record(pvd, 156)
    occupied.append((root['lba'] * iso9660.SECTOR,
                     root['lba'] * iso9660.SECTOR + mig.align(root['size'], iso9660.SECTOR)))
    table_size = struct.unpack_from('<I', pvd, 132)[0]
    for off, endian in ((140, '<'), (144, '<'), (148, '>'), (152, '>')):
        lba = struct.unpack_from(endian + 'I', pvd, off)[0]
        if lba:
            occupied.append((lba * iso9660.SECTOR, lba * iso9660.SECTOR + mig.align(table_size, iso9660.SECTOR)))
    terminator = read_at(path, 17 * iso9660.SECTOR, iso9660.SECTOR)
    if terminator[:7] != b'\xffCD001\x01':
        raise ValueError('unexpected supplementary ISO descriptors')
    occupied.append((0, 18 * iso9660.SECTOR))
    offset, reserved = int(LAYOUT['destination_offset'], 0), int(LAYOUT['reserved_size'], 0)
    if len(archive) > reserved:
        raise ValueError('frame archive exceeds reserved destination')
    validate_destination(path, offset, reserved, occupied)
    if any(record_offset < end and start < record_offset + len(raw) for start, end in planned_regions):
        raise ValueError('frame directory record overlaps planned write')
    updated = update_record(raw, offset // iso9660.SECTOR, len(archive))
    writes = [(offset, archive.ljust(reserved, b'\0')), (record_offset, updated)]
    return writes, dict(destination_offset=offset, reserved_size=reserved,
                        destination_end=offset + reserved, directory_record_offset=record_offset,
                        directory_record_before_sha256=sha256(raw), directory_record_after_sha256=sha256(updated),
                        source_offset=old_offset, source_size=old_size)


def verify_iso(source, candidate, archive, planned_relocations=()):
    before, after = iso9660.index_iso(source), iso9660.index_iso(candidate)
    expected = dict(before[LAYOUT['iso_path']], lba=int(LAYOUT['destination_offset'], 0) // iso9660.SECTOR,
                    size=len(archive))
    if after.get(LAYOUT['iso_path']) != expected or set(before) != set(after):
        raise ValueError('candidate frame directory re-index failed')
    expected_index = dict(before)
    expected_index[LAYOUT['iso_path']] = expected
    # Existing launcher artwork can also relocate. Verify each exact declared
    # source/destination rather than exempting launcher entries from checking.
    for change in planned_relocations:
        name = change['iso_path'].upper()
        old = before[name]
        if (name == LAYOUT['iso_path']
                or (old['lba'] * iso9660.SECTOR, old['size'], old['record_offset']) !=
                (change['source_offset'], change['source_size'], change['directory_record_offset'])):
            raise ValueError('invalid planned ISO relocation')
        expected_index[name] = dict(old, lba=change['offset'] // iso9660.SECTOR, size=change['size'])
    if after != expected_index:
        raise ValueError('unrelated ISO index entry changed')
    old_offset, old_size = int(LAYOUT['source_offset'], 0), int(LAYOUT['source_size'], 0)
    if (candidate.stat().st_size != source.stat().st_size
            or read_at(candidate, int(LAYOUT['destination_offset'], 0), len(archive)) != archive
            or read_at(candidate, old_offset, old_size) != read_at(source, old_offset, old_size)):
        raise ValueError('candidate frame read-back/source preservation failed')
    return 'pass; declared relocations verified; all other index entries and original frame extent unchanged'
