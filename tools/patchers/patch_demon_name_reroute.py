#!/usr/bin/env python3
"""RR12: layer setup-time English DNAME injection onto the RR05/06/options EBOOT.

Only the existing relocated DNAME jump-table slot and two source-zero ranges
change. Name IDs come from the same BSS halfword as the original handler.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import json
import struct
from pathlib import Path

import encode_english_eve as eve
import extract_demon_names as names
import patch_dialogue_reroute as r

CAVE_FILE = 0x140000
CAVE_ELF = CAVE_FILE - r.FILE_BIAS
CAVE_LIMIT = 0x1400B0
TABLE_FILE = 0x16F400
TABLE_VMA = r.LOAD_BASE + TABLE_FILE - r.FILE_BIAS
SLOT_BYTES = 32
TABLE_SIZE = (names.NAME_COUNT + 1) * SLOT_BYTES
DNAME_SLOT_FILE = r.SETUP_TABLE_FILE + 25 * 4
ORIGINAL_HANDLER_ELF = 0x73EB8
DATA_SEGMENT_ELF = 0x17A5C0
DEMON_ID_VMA = r.LOAD_BASE + DATA_SEGMENT_ELF + 0x3F62DC
FALLBACK = "??"


def load_names(path: Path = names.DEFAULT_NAMES) -> list[dict]:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    entries = catalog["names"]
    if [entry["id"] for entry in entries] != list(range(1, names.NAME_COUNT + 1)):
        raise ValueError("name IDs must be exactly 1..319, in source order")
    for entry in entries:
        text = entry["en_name"]
        if entry["lookup"] == "dynamic-buffer" and text:
            raise ValueError("IDs 0x100..0x104 use a dynamic buffer, not the static table")
        if len(text) >= SLOT_BYTES or any(c not in eve.CHAR_TO_CODE for c in text):
            raise ValueError(f"invalid English name for ID {entry['id']}: {text!r}")
    return entries


def maximum_name_width() -> int:
    return max(len(entry["en_name"] or FALLBACK) for entry in load_names())


def build_table(entries: list[dict]) -> bytes:
    strings = [FALLBACK] + [entry["en_name"] or FALLBACK for entry in entries]
    return b"".join(bytes(eve.CHAR_TO_CODE[c] for c in text).ljust(SLOT_BYTES, b"\0")
                    for text in strings)


def build_cave() -> list[r.Instruction]:
    a = r.Assembler(CAVE_ELF)
    def emit(word, text):
        a.emit(word, text)
    def branch(reg, label):
        a.beqz(reg, label, text=f"beqz ${reg},{label}")
        a.emit(r.nop(), "nop", delay_slot=True)
    # No calls, stack changes, or saved-register writes. s0 is the context
    # established by the native setup dispatcher. Preserve the RR16/17 rule.
    emit(r.lw("t6", 0x20, "s0"), "lw $t6,0x20($s0) # native current row")
    emit(r.sltiu("t7", "t6", 12), "sltiu $t7,$t6,12")
    branch("t7", "return")
    emit(r.sll("t3", "t6", 2), "sll $t3,$t6,2")
    emit(r.addu("t3", "s0", "t3"), "addu $t3,$s0,$t3")
    emit(r.addiu("t3", "t3", 0x38), "addiu $t3,$t3,0x38 # row-count address")
    emit(r.lw("t5", 0, "t3"), "lw $t5,0($t3) # active columns")
    emit(r.sll("t4", "t6", 7), "sll $t4,$t6,7")
    emit(r.sll("t0", "t6", 5), "sll $t0,$t6,5")
    emit(r.addu("t4", "t4", "t0"), "addu $t4,$t4,$t0 # row * 160")
    emit(r.addu("t4", "t4", "s0"), "addu $t4,$t4,$s0")
    emit(r.sll("t0", "t5", 2), "sll $t0,$t5,2")
    emit(r.addu("t4", "t4", "t0"), "addu $t4,$t4,$t0")
    emit(r.addiu("t4", "t4", 0xA4), "addiu $t4,$t4,0xA4 # first new cell")
    emit(r.lui("t1", DEMON_ID_VMA >> 16), "lui $t1,demon_id_hi")
    emit(r.ori("t1", "t1", DEMON_ID_VMA & 0xFFFF), "ori $t1,$t1,demon_id_lo")
    emit(r.lhu("t2", 0, "t1"), "lhu $t2,0($t1) # native demon ID")
    emit(r.sltiu("t7", "t2", names.NAME_COUNT + 1), "sltiu $t7,$t2,320")
    a.bnez("t7", "id_ok", text="bnez $t7,id_ok")
    a.emit(r.nop(), "nop", delay_slot=True)
    emit(r.addu("t2", "zero", "zero"), "move $t2,$zero # invalid ID -> ??")
    a.label("id_ok")
    emit(r.sll("t2", "t2", 5), "sll $t2,$t2,5 # ID * 32")
    emit(r.lui("t1", TABLE_VMA >> 16), "lui $t1,table_hi")
    emit(r.ori("t1", "t1", TABLE_VMA & 0xFFFF), "ori $t1,$t1,table_lo")
    emit(r.addu("t1", "t1", "t2"), "addu $t1,$t1,$t2")
    emit(r.addiu("t2", "zero", SLOT_BYTES - 1), "addiu $t2,$zero,31 # bounded string read")
    a.label("loop")
    emit(r.sltiu("t7", "t5", 40), "sltiu $t7,$t5,40 # no row spill")
    branch("t7", "done")
    emit(r.i(0x24, "t1", "t0", 0), "lbu $t0,0($t1) # type-11 glyph")
    branch("t0", "done")
    emit(r.ori("t0", "t0", 0x100), "ori $t0,$t0,0x100 # replay cell tag")
    emit(r.sw("t0", 0, "t4"), "sw $t0,0($t4)")
    emit(r.addiu("t4", "t4", 4), "addiu $t4,$t4,4")
    emit(r.addiu("t1", "t1", 1), "addiu $t1,$t1,1")
    emit(r.addiu("t5", "t5", 1), "addiu $t5,$t5,1")
    emit(r.addiu("t2", "t2", -1), "addiu $t2,$t2,-1")
    a.bnez("t2", "loop", text="bnez $t2,loop")
    a.emit(r.nop(), "nop", delay_slot=True)
    a.label("done")
    emit(r.sw("t5", 0, "t3"), "sw $t5,0($t3) # publish new count")
    a.label("return")
    a.emit(r.j(2, r.LOAD_BASE + r.SETUP_COMMON_RETURN_ELF), "j setup_common_return",
           jump_target=r.SETUP_COMMON_RETURN_ELF)
    a.emit(r.nop(), "nop", delay_slot=True)
    return a.assemble()


def apply_patch(source: bytes, original: bytes, regdata: bytes) -> tuple[bytes, dict]:
    if r.sha256(original) != r.EXPECTED_SOURCE_SHA256 or len(source) != len(original):
        raise ValueError("unexpected original JP EBOOT or patched EBOOT size")
    if source[r.GRID_GUARD_FILE:r.GRID_GUARD_FILE + 4] != r.PATCHED_GRID_GUARD:
        raise ValueError("RR12 requires the existing RR05 40-column renderer")
    entries = load_names()
    extracted = names.extract(regdata)
    for actual, translated in zip(extracted["names"], entries):
        for key in ("id", "jp_name", "raw_hex", "lookup", "source_offset"):
            if actual[key] != translated[key]:
                raise ValueError(f"name catalog source mismatch: ID {actual['id']}, {key}")
    cave = build_cave()
    code = b"".join(ins.little_endian for ins in cave)
    table = build_table(entries)
    if CAVE_FILE + len(code) > CAVE_LIMIT or len(table) != TABLE_SIZE:
        raise ValueError("RR12 cave or table exceeds its allocation")
    regions = [(CAVE_FILE, code, True), (TABLE_FILE, table, False)]
    for start, blob, executable in regions:
        if source[start:start + len(blob)] != bytes(len(blob)):
            raise ValueError(f"RR12 allocated range at {start:#x} is occupied")
        if original[start:start + len(blob)] != bytes(len(blob)):
            raise ValueError("RR12 source range was not originally zero")
        segments = [h for h in r.program_headers(original) if h["type"] == 1
                    and (not executable or h["flags"] & 1)
                    and h["offset"] <= start and start + len(blob) <= h["offset"] + h["filesz"]]
        if len(segments) != 1:
            raise ValueError("RR12 allocation is not wholly inside a suitable PT_LOAD")
    # PSP relocation entries encode the source segment in bits 8..15.
    # Reject loader writes into our allocations and verify that the existing
    # jump-table slot really will receive the module-base relocation.
    headers = r.program_headers(original)
    section_table = struct.unpack_from("<I", original, 32)[0]
    section_count = struct.unpack_from("<H", original, 48)[0]
    slot_relocations = []
    for index in range(section_count):
        section = struct.unpack_from("<10I", original, section_table + index * 40)
        if section[1] != 0x700000A0:
            continue
        for offset in range(section[4], section[4] + section[5], 8):
            relative, info = struct.unpack_from("<II", original, offset)
            location = headers[(info >> 8) & 0xFF]["offset"] + relative
            if any(start <= location < start + len(blob) for start, blob, _ in regions):
                raise ValueError("PSP relocation would corrupt an RR12 allocation")
            if location == DNAME_SLOT_FILE:
                slot_relocations.append(info)
            if info & 0xFF == 2:
                target = struct.unpack_from("<I", original, location)[0] + r.FILE_BIAS
                if any(start <= target < start + len(blob) for start, blob, _ in regions):
                    raise ValueError("existing relocated pointer references an RR12 allocation")
    if slot_relocations != [2]:
        raise ValueError("DNAME slot must have exactly its original segment-0 R_MIPS_32 relocation")
    old_slot = struct.pack("<I", ORIGINAL_HANDLER_ELF)
    if source[DNAME_SLOT_FILE:DNAME_SLOT_FILE + 4] != old_slot:
        raise ValueError("unexpected DNAME setup handler; refusing to replace another patch")
    # Existing R_MIPS_32 relocation on this slot will add the module base.
    regions.append((DNAME_SLOT_FILE, struct.pack("<I", CAVE_ELF), False))
    output = bytearray(source)
    for start, blob, _ in regions:
        output[start:start + len(blob)] = blob
    changed = [i for i, (before, after) in enumerate(zip(source, output)) if before != after]
    if any(not any(start <= i < start + len(blob) for start, blob, _ in regions) for i in changed):
        raise AssertionError("RR12 changed bytes outside declared regions")
    for index, ins in enumerate(cave):
        if ins.branch_target is not None or ins.jump_target is not None:
            if not cave[index + 1].delay_slot:
                raise AssertionError("RR12 branch/jump has no declared delay slot")
        if ins.jump_target is not None and r.jump_target(r.LOAD_BASE + ins.address, ins.word) != r.LOAD_BASE + ins.jump_target:
            raise AssertionError("RR12 absolute jump encoding mismatch")
    report = {
        "status": "static-pass-runtime-pending", "runtime_tested": False,
        "name_count": len(entries), "translated_count": sum(bool(e["en_name"]) for e in entries),
        "fallback_ids": [e["id"] for e in entries if not e["en_name"]],
        "maximum_name_width": maximum_name_width(), "demon_id_vma": hex(DEMON_ID_VMA),
        "cave_vma": hex(r.LOAD_BASE + CAVE_ELF), "cave_bytes": len(code),
        "regions": [{"file_offset": hex(start), "size": len(blob), "sha256": r.sha256(blob)}
                    for start, blob, _ in regions],
        "regdata_sha256": extracted["regdata_sha256"],
        "output_eboot_sha256": r.sha256(bytes(output)), "changed_byte_count": len(changed),
        "checks": ["original JP source verified", "all catalog IDs and raw names match JP regdata",
                   "allocations occupy source zeros in suitable PT_LOAD segments",
                   "only DNAME slot, RR12 code, and name table differ",
                   "branch delay slots and absolute return checked",
                   "DNAME slot relocation verified; no relocations into allocations"],
    }
    return bytes(output), report
