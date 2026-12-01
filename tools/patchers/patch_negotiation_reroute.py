#!/usr/bin/env python3
"""Apply and verify the combined RR05+RR06 JP EBOOT re-route patch."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import importlib.util
import json
import struct
import sys
from pathlib import Path
import base_files


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = base_files.SOURCE_EBOOT
DEFAULT_OUTPUT = Path("/tmp/eboot_rr0506.bin")
DEFAULT_REPORT = REPO_ROOT / "artifacts/tools/rr06_negotiation_patch/verification.json"

_RR05_PATH = Path(__file__).with_name("patch_dialogue_reroute.py")
_SPEC = importlib.util.spec_from_file_location("rr05_dialogue_patch", _RR05_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"cannot load RR05 patcher: {_RR05_PATH}")
rr05 = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rr05
_SPEC.loader.exec_module(rr05)

LOAD_BASE = rr05.LOAD_BASE
FILE_BIAS = rr05.FILE_BIAS
DRAW_ELF = rr05.DRAW_ELF
WIDTH_WRAPPER_ELF = rr05.WIDTH_WRAPPER_ELF
WIDTH_WRAPPER_VMA = rr05.WIDTH_WRAPPER_VMA

HOOK_ELF = 0xAB780
HOOK_FILE = HOOK_ELF + FILE_BIAS
RETURN_ELF = 0xAB790  # skip original handle store; resume at outer x increment
CURSOR_FILE = RETURN_ELF + FILE_BIAS
ORIGINAL_CURSOR_ADVANCE = bytes.fromhex("0F 00 73 26")
PATCHED_CURSOR_ADVANCE = rr05.nop().to_bytes(4, "little")
ORIGINAL_HOOK = bytes.fromhex("AA 7B 02 0C")
ORIGINAL_DELAY = bytes.fromhex("21 50 00 00")  # move t2,zero
ORIGINAL_POST = bytes.fromhex(
    "15 00 23 2A "  # slti v1,s1,0x15
    "00 00 02 AE "  # sw v0,0(s0) -- deliberately skipped
    "0F 00 73 26 "  # addiu s3,s3,15
    "E7 FF 60 14 "  # bnez v1,loop
    "04 00 10 26"   # delay: addiu s0,s0,4
)

# The variable-advance cave is kept in the same confirmed executable zero run.
CAVE_FILE = 0x13F680
CAVE_ELF = CAVE_FILE - FILE_BIAS
CAVE_VMA = LOAD_BASE + CAVE_ELF


def slti(rt: str, rs: str, imm: int) -> int:
    return rr05.i(0x0A, rs, rt, imm)


def build_cave() -> list[rr05.Instruction]:
    a = rr05.Assembler(CAVE_ELF)

    def emit_neutralize_type8_offsets() -> None:
        # glyph_draw_helper adds these runtime offsets internally (X=72, Y=24
        # from BSS 0x088F014C/0x150).  Remove them from coordinates first.
        a.emit(rr05.lui("v1", 0x088F), "lui $v1,0x088F")
        a.emit(rr05.i(0x31, "v1", "zero", 0x14C), "lwc1 $f0,0x14C($v1)")
        a.emit(0x46000024, "cvt.w.s $f0,$f0")
        a.emit((0x11 << 26) | (rr05.REG["v0"] << 16), "mfc1 $v0,$f0")
        a.emit(rr05.subu("a0", "a0", "v0"), "subu $a0,$a0,$v0")
        a.emit(rr05.i(0x31, "v1", "zero", 0x150), "lwc1 $f0,0x150($v1)")
        a.emit(0x46000024, "cvt.w.s $f0,$f0")
        a.emit((0x11 << 26) | (rr05.REG["v0"] << 16), "mfc1 $v0,$f0")
        a.emit(rr05.subu("a1", "a1", "v0"), "subu $a1,$a1,$v0")

    a.emit(rr05.addiu("sp", "sp", -0x20), "addiu $sp,$sp,-0x20")
    a.emit(rr05.sw("ra", 0x1C, "sp"), "sw $ra,0x1C($sp)")
    a.emit(rr05.sw("a0", 0x00, "sp"), "sw $a0,0x00($sp)  # x1")
    a.emit(rr05.sw("a1", 0x04, "sp"), "sw $a1,0x04($sp)  # y")
    a.emit(rr05.sw("a2", 0x08, "sp"), "sw $a2,0x08($sp)  # packed code")

    # One original input word owns one handle-array entry.  No slot is
    # allocated by either direct draw, so that entry receives the sentinel.
    a.emit(rr05.addiu("t0", "zero", -1), "addiu $t0,$zero,-1")
    a.emit(rr05.sw("t0", 0, "s0"), "sw $t0,0($s0)  # handle sentinel")

    a.emit(rr05.srl("a3", "a2", 8), "srl $a3,$a2,8  # high-byte code")
    a.emit(rr05.j(0x03, rr05.ADVANCE_HELPER_VMA), "jal shared_glyph_advance  # high", jump_target=rr05.ADVANCE_HELPER_ELF)
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.emit(rr05.sw("v0", 0x10, "sp"), "sw $v0,0x10($sp)  # high advance")
    a.emit(rr05.sw("v0", 0x14, "sp"), "sw $v0,0x14($sp)  # packed total")
    a.emit(rr05.addiu("a2", "zero", 5), "addiu $a2,$zero,5  # type-11 mode")
    a.emit(rr05.addu("t0", "s7", "zero"), "move $t0,$s7  # row color")
    a.emit(rr05.sltiu("v1", "a3", 0x60), "sltiu $v1,$a3,0x60  # skip draw if space (code>=96)")
    a.beqz("v1", "skip_neg_high_draw", text="beqz $v1,skip_neg_high_draw")
    a.emit(rr05.nop(), "nop", delay_slot=True)
    emit_neutralize_type8_offsets()
    a.emit(
        rr05.j(0x03, WIDTH_WRAPPER_VMA),
        "jal patched_geometry_wrapper",
        jump_target=WIDTH_WRAPPER_ELF,
    )
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.label("skip_neg_high_draw")

    a.emit(rr05.lw("v0", 0x08, "sp"), "lw $v0,0x08($sp)  # packed code")
    a.emit(rr05.andi("v0", "v0", 0xFF), "andi $v0,$v0,0xFF  # low-byte code")
    a.beqz("v0", "done", text="beqz $v0,done  # null padding")
    a.emit(rr05.sw("v0", 0x0C, "sp"), "sw $v0,0x0C($sp)", delay_slot=True)

    a.emit(rr05.addu("a3", "v0", "zero"), "move $a3,$v0  # low-byte code")
    a.emit(rr05.j(0x03, rr05.ADVANCE_HELPER_VMA), "jal shared_glyph_advance  # low", jump_target=rr05.ADVANCE_HELPER_ELF)
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.emit(rr05.lw("v1", 0x10, "sp"), "lw $v1,0x10($sp)  # high advance")
    a.emit(rr05.addu("v0", "v0", "v1"), "addu $v0,$v0,$v1  # packed total")
    a.emit(rr05.sw("v0", 0x14, "sp"), "sw $v0,0x14($sp)  # packed total")

    a.emit(rr05.lw("a0", 0x00, "sp"), "lw $a0,0x00($sp)  # x1")
    a.emit(rr05.lw("v1", 0x10, "sp"), "lw $v1,0x10($sp)  # first glyph advance")
    a.emit(rr05.addu("a0", "a0", "v1"), "addu $a0,$a0,$v1  # x2 uses first glyph advance")
    a.emit(rr05.lw("a1", 0x04, "sp"), "lw $a1,0x04($sp)  # y")
    a.emit(rr05.addiu("a2", "zero", 5), "addiu $a2,$zero,5  # type-11 mode")
    a.emit(rr05.lw("a3", 0x0C, "sp"), "lw $a3,0x0C($sp)  # low-byte code")
    a.emit(rr05.addu("t0", "s7", "zero"), "move $t0,$s7  # row color")
    a.emit(rr05.sltiu("v1", "a3", 0x60), "sltiu $v1,$a3,0x60  # skip draw if space (code>=96)")
    a.beqz("v1", "skip_neg_low_draw", text="beqz $v1,skip_neg_low_draw")
    a.emit(rr05.nop(), "nop", delay_slot=True)
    emit_neutralize_type8_offsets()
    a.emit(
        rr05.j(0x03, WIDTH_WRAPPER_VMA),
        "jal patched_geometry_wrapper",
        jump_target=WIDTH_WRAPPER_ELF,
    )
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.label("skip_neg_low_draw")

    a.label("done")
    a.emit(rr05.lw("v0", 0x14, "sp"), "lw $v0,0x14($sp)  # packed total")
    a.emit(rr05.addu("s3", "s3", "v0"), "addu $s3,$s3,$v0  # actual packed cursor advance")
    # The original slti at AB788 cannot be resumed without also executing its
    # following handle store, so reproduce it before returning at AB790.
    a.emit(slti("v1", "s1", 0x15), "slti $v1,$s1,0x15  # loop predicate")
    a.emit(rr05.lw("ra", 0x1C, "sp"), "lw $ra,0x1C($sp)")
    a.emit(rr05.addiu("sp", "sp", 0x20), "addiu $sp,$sp,0x20")
    a.emit(
        rr05.j(0x02, LOAD_BASE + RETURN_ELF),
        "j return_to_original",
        jump_target=RETURN_ELF,
    )
    a.emit(rr05.nop(), "nop", delay_slot=True)
    return a.assemble()


def relocation_entries(data: bytes) -> list[dict[str, int | str]]:
    shoff = struct.unpack_from("<I", data, 0x20)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    sections = [
        struct.unpack_from("<IIIIIIIIII", data, shoff + i * shentsize)
        for i in range(shnum)
    ]
    strings = sections[shstrndx]
    names = data[strings[4]:strings[4] + strings[5]]

    def name_at(offset: int) -> str:
        end = names.find(b"\0", offset)
        return names[offset:end].decode("ascii")

    result: list[dict[str, int | str]] = []
    for section in sections:
        name = name_at(section[0])
        if not name.startswith(".rel"):
            continue
        entry_size = section[9] or 8
        for file_offset in range(section[4], section[4] + section[5], entry_size):
            offset, info = struct.unpack_from("<II", data, file_offset)
            result.append({
                "section": name,
                "file_offset": file_offset,
                "target_elf": offset,
                "type": info & 0xFF,
                "symbol": info >> 8,
            })
    return result


def verify_rr06(source: bytes, patched: bytes, cave: list[rr05.Instruction]) -> dict[str, object]:
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    checks: list[str] = []
    if source[HOOK_FILE:HOOK_FILE + 4] != ORIGINAL_HOOK:
        raise ValueError("unexpected negotiation decode JAL")
    if source[HOOK_FILE + 4:HOOK_FILE + 8] != ORIGINAL_DELAY:
        raise ValueError("unexpected negotiation hook delay slot")
    if source[HOOK_FILE + 8:HOOK_FILE + 8 + len(ORIGINAL_POST)] != ORIGINAL_POST:
        raise ValueError("unexpected negotiation post-call loop bytes")
    checks.append("hook, delay slot, handle store, cursor update, branch, and branch delay match JP source")

    rr05_end = rr05.CAVE_FILE + len(b"".join(x.little_endian for x in rr05.build_cave()))
    if source[CAVE_FILE:CAVE_FILE + len(cave_bytes)] != bytes(len(cave_bytes)):
        raise ValueError("RR06 source cave range is not all zero")
    checks.append("RR06 occupies executable source zeros without overlapping RR05")

    rr06_range = (CAVE_FILE, CAVE_FILE + len(cave_bytes))
    other_ranges = {
        "RR05 ingest": (rr05.CAVE_FILE, rr05_end),
        "geometry wrapper": (rr05.WIDTH_WRAPPER_FILE, rr05.WIDTH_WRAPPER_FILE + len(b"".join(x.little_endian for x in rr05.build_width_wrapper()))),
        "vertex recorder": (rr05.VERTEX_HOOK_FILE, rr05.VERTEX_HOOK_FILE + len(b"".join(x.little_endian for x in rr05.build_vertex_hook()))),
        "patched-call state": (rr05.PATCH_STATE_FILE, rr05.PATCH_STATE_FILE + 8),
        "shared advance helper": (rr05.ADVANCE_HELPER_FILE, rr05.ADVANCE_HELPER_FILE + len(b"".join(x.little_endian for x in rr05.build_advance_helper()))),
        "RR05 replay": (rr05.REPLAY_CAVE_FILE, rr05.REPLAY_CAVE_FILE + len(b"".join(x.little_endian for x in rr05.build_replay_cave()))),
    }
    for name, (start, end) in other_ranges.items():
        if max(rr06_range[0], start) < min(rr06_range[1], end):
            raise AssertionError(f"RR06 cave overlaps {name}")
    checks.append("RR06 cave does not overlap RR05 ingest, geometry wrapper, vertex recorder/state, or replay regions")

    segments = [h for h in rr05.program_headers(source) if h["type"] == 1 and h["flags"] & 1 and h["offset"] <= CAVE_FILE and CAVE_FILE + len(cave_bytes) <= h["offset"] + h["filesz"]]
    if len(segments) != 1:
        raise AssertionError("RR06 cave is not wholly in one executable PT_LOAD")
    checks.append("RR06 cave is wholly inside one executable PT_LOAD")

    relocs = [x for x in relocation_entries(source) if x["target_elf"] in (rr05.CALL_ELF, HOOK_ELF)]
    expected = {(rr05.CALL_ELF, 4), (HOOK_ELF, 4)}
    if {(int(x["target_elf"]), int(x["type"])) for x in relocs} != expected:
        raise AssertionError(f"unexpected hook relocations: {relocs}")
    cave_relocs = [x for x in relocation_entries(source) if CAVE_ELF <= int(x["target_elf"]) < CAVE_ELF + len(cave_bytes)]
    if cave_relocs:
        raise AssertionError(f"unexpected relocations in RR06 cave: {cave_relocs}")
    checks.append("both original hooks have R_MIPS_26 relocations; injected cave words have none")

    hook_word = int.from_bytes(patched[HOOK_FILE:HOOK_FILE + 4], "little")
    if rr05.jump_target(HOOK_ELF, hook_word) != CAVE_ELF:
        raise AssertionError("RR06 relocation-bearing hook does not encode cave ELF target")
    if patched[HOOK_FILE + 4:HOOK_FILE + 8] != ORIGINAL_DELAY:
        raise AssertionError("RR06 hook delay slot changed")
    if patched[CURSOR_FILE:CURSOR_FILE + 4] != PATCHED_CURSOR_ADVANCE:
        raise AssertionError("RR06 fixed outer cursor advance was not neutralized")
    checks.append(
        "RR06 hook encodes the ELF cave target, preserves move t2,zero, and neutralizes the fixed outer advance"
    )

    calls = [ins.jump_target for ins in cave if ins.text == "jal patched_geometry_wrapper"]
    if calls != [WIDTH_WRAPPER_ELF, WIDTH_WRAPPER_ELF]:
        raise AssertionError(f"RR06 draw calls do not both target geometry wrapper: {calls}")
    helper_calls = [ins.text for ins in cave if ins.jump_target == rr05.ADVANCE_HELPER_ELF]
    if helper_calls != ["jal shared_glyph_advance  # high", "jal shared_glyph_advance  # low"]:
        raise AssertionError("RR06 does not use the shared rule for both packed glyphs")
    if not any("x2 uses first glyph advance" in ins.text for ins in cave):
        raise AssertionError("RR06 second glyph is not positioned from the first glyph advance")
    if not any("actual packed cursor advance" in ins.text for ins in cave):
        raise AssertionError("RR06 cursor does not use the actual packed total")
    null_branch = next(i for i, ins in enumerate(cave) if "null padding" in ins.text)
    low_helper = next(i for i, ins in enumerate(cave) if ins.text.endswith("# low"))
    if cave[null_branch].branch_target is None or cave[null_branch].branch_target <= cave[low_helper].address:
        raise AssertionError("RR06 null low byte does not bypass its advance helper call")
    checks.append(
        "RR06 uses the shared rule for both glyphs, offsets glyph two by glyph one's advance, sums the actual packed total, and skips null-low advance"
    )

    for index, ins in enumerate(cave):
        if ins.jump_target is not None:
            actual = rr05.jump_target(LOAD_BASE + ins.address, ins.word)
            if actual != LOAD_BASE + ins.jump_target:
                raise AssertionError(f"bad cave jump at ELF 0x{ins.address:X}")
            if index + 1 >= len(cave) or not cave[index + 1].delay_slot:
                raise AssertionError(f"unmarked jump delay at ELF 0x{ins.address:X}")
        if ins.branch_target is not None:
            if rr05.branch_target(ins.address, ins.word) != ins.branch_target:
                raise AssertionError(f"bad cave branch at ELF 0x{ins.address:X}")
            if index + 1 >= len(cave) or not cave[index + 1].delay_slot:
                raise AssertionError(f"unmarked branch delay at ELF 0x{ins.address:X}")
    checks.append("all RR06 cave J/JAL/branch targets and delay slots decode correctly")

    if cave[-2].jump_target != RETURN_ELF:
        raise AssertionError("RR06 return path is wrong")
    checks.append("return resumes at ELF 0xAB790 after reproducing slti and skipping the handle store")
    return {"checks": checks, "executable_segment": segments[0], "hook_relocations": relocs}


def apply_patch(source: bytes) -> tuple[bytes, list[rr05.Instruction], dict[str, object]]:
    rr05_patched, _, rr05_verification = rr05.apply_patch(source)
    cave = build_cave()
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    output = bytearray(rr05_patched)
    output[HOOK_FILE:HOOK_FILE + 4] = rr05.j(0x02, CAVE_ELF).to_bytes(4, "little")
    output[CURSOR_FILE:CURSOR_FILE + 4] = PATCHED_CURSOR_ADVANCE
    output[CAVE_FILE:CAVE_FILE + len(cave_bytes)] = cave_bytes
    patched = bytes(output)
    rr06_verification = verify_rr06(source, patched, cave)
    allowed = (
        set(range(rr05.GUARD_FILE, rr05.GUARD_FILE + 4))
        | set(range(rr05.GRID_INDEX_FILE, rr05.GRID_INDEX_FILE + len(rr05.PATCHED_GRID_INDEX)))
        | set(range(rr05.GRID_GUARD_FILE, rr05.GRID_GUARD_FILE + 4))
        | set(range(rr05.CALL_FILE, rr05.CALL_FILE + 4))
        | set(range(rr05.CAVE_FILE, rr05.CAVE_FILE + len(b"".join(x.little_endian for x in rr05.build_cave()))))
        | set(range(rr05.WIDTH_WRAPPER_FILE, rr05.WIDTH_WRAPPER_FILE + len(b"".join(x.little_endian for x in rr05.build_width_wrapper()))))
        | set(range(rr05.VERTEX_ALLOC_RETURN_FILE, rr05.VERTEX_ALLOC_RETURN_FILE + 4))
        | set(range(rr05.VERTEX_HOOK_FILE, rr05.VERTEX_HOOK_FILE + len(b"".join(x.little_endian for x in rr05.build_vertex_hook()))))
        | set(range(rr05.ADVANCE_HELPER_FILE, rr05.ADVANCE_HELPER_FILE + len(b"".join(x.little_endian for x in rr05.build_advance_helper()))))
        | set(range(rr05.FRAME_HOOK_FILE, rr05.FRAME_HOOK_FILE + 8))
        | set(range(rr05.REPLAY_CAVE_FILE, rr05.REPLAY_CAVE_FILE + len(b"".join(x.little_endian for x in rr05.build_replay_cave()))))
        | set(range(rr05.NAME_HANDLER_FILE, rr05.NAME_HANDLER_FILE + len(b"".join(x.little_endian for x in rr05.build_name_handler()))))
        | set(range(rr05.MARKER_HANDLER_FILE, rr05.MARKER_HANDLER_FILE + len(b"".join(x.little_endian for x in rr05.build_marker_handler()))))
        | set(range(rr05.SETUP_SKIP_FILE, rr05.SETUP_SKIP_FILE + len(b"".join(x.little_endian for x in rr05.build_setup_skip_stub()))))
        | set(range(rr05.SETUP_INJECT_FILE, rr05.SETUP_INJECT_FILE + len(b"".join(x.little_endian for x in rr05.build_setup_inject_handler()))))
        | set(range(rr05.DISTRICT_SETUP_TABLE_FILE, rr05.DISTRICT_SETUP_TABLE_FILE + 4))
        | set(range(rr05.CITY_SETUP_TABLE_FILE, rr05.CITY_SETUP_TABLE_FILE + 4))
        | set(range(rr05.LNAME_SETUP_TABLE_FILE, rr05.LNAME_SETUP_TABLE_FILE + 4))
        | set(range(rr05.FNAME_SETUP_TABLE_FILE, rr05.FNAME_SETUP_TABLE_FILE + 4))
        | set(range(rr05.NNAME_SETUP_TABLE_FILE, rr05.NNAME_SETUP_TABLE_FILE + 4))
        | set(range(HOOK_FILE, HOOK_FILE + 4))
        | set(range(CURSOR_FILE, CURSOR_FILE + 4))
        | set(range(CAVE_FILE, CAVE_FILE + len(cave_bytes)))
    )
    actual = {entry["file_offset"] for entry in rr05.changed_bytes(source, patched)}
    if not actual <= allowed:
        raise AssertionError(f"bytes changed outside declared regions: {sorted(actual - allowed)}")
    rr06_verification["checks"].append("every changed byte is inside a declared hook, guard, or cave region")
    return patched, cave, {"rr05": rr05_verification, "rr06": rr06_verification}


def make_report(source_path: Path, output_path: Path, source: bytes, patched: bytes, cave: list[rr05.Instruction], verification: dict[str, object]) -> dict[str, object]:
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    return {
        "packet": "RR06 (combined RR05+RR06)",
        "source": str(source_path),
        "output": str(output_path),
        "source_size": len(source),
        "output_size": len(patched),
        "source_sha256": rr05.sha256(source),
        "output_sha256": rr05.sha256(patched),
        "rr06_cave": {
            "file_offset": CAVE_FILE,
            "elf_address": CAVE_ELF,
            "vma": CAVE_VMA,
            "size": len(cave_bytes),
            "instructions": [{
                "elf_address": ins.address,
                "vma": LOAD_BASE + ins.address,
                "file_offset": ins.address + FILE_BIAS,
                "word": f"0x{ins.word:08X}",
                "little_endian_hex": ins.little_endian.hex(" "),
                "text": ins.text,
                **({"branch_target_elf": ins.branch_target} if ins.branch_target is not None else {}),
                **({"jump_target_elf": ins.jump_target, "jump_target_vma": LOAD_BASE + ins.jump_target} if ins.jump_target is not None else {}),
                **({"delay_slot": True} if ins.delay_slot else {}),
            } for ins in cave],
        },
        "patched_regions": [
            {"name": "rr05_dialogue_hook", "file_offset": rr05.CALL_FILE},
            {"name": "rr05_glyph_guard", "file_offset": rr05.GUARD_FILE},
            {"name": "rr05_dialogue_cave", "file_offset": rr05.CAVE_FILE, "size": len(b"".join(x.little_endian for x in rr05.build_cave()))},
            {"name": "rr05_frame_replay_hook", "file_offset": rr05.FRAME_HOOK_FILE, "size": 8},
            {"name": "rr05_frame_replay_cave", "file_offset": rr05.REPLAY_CAVE_FILE, "size": len(b"".join(x.little_endian for x in rr05.build_replay_cave()))},
            {"name": "rr06_negotiation_hook", "file_offset": HOOK_FILE, "elf_address": HOOK_ELF, "old_hex": source[HOOK_FILE:HOOK_FILE + 4].hex(" "), "new_hex": patched[HOOK_FILE:HOOK_FILE + 4].hex(" ")},
            {"name": "rr06_type8_cursor_advance", "file_offset": CURSOR_FILE, "elf_address": RETURN_ELF, "old_hex": source[CURSOR_FILE:CURSOR_FILE + 4].hex(" "), "new_hex": patched[CURSOR_FILE:CURSOR_FILE + 4].hex(" ")},
            {"name": "rr06_negotiation_cave", "file_offset": CAVE_FILE, "elf_address": CAVE_ELF, "size": len(cave_bytes), "old_hex": source[CAVE_FILE:CAVE_FILE + len(cave_bytes)].hex(" "), "new_hex": cave_bytes.hex(" ")},
        ],
        "actual_changed_byte_count": len(rr05.changed_bytes(source, patched)),
        "changed_bytes": rr05.changed_bytes(source, patched),
        "changed_runs": rr05.changed_runs(source, patched),
        "verification": verification,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    source_path, output_path, report_path = args.input.resolve(), args.output.resolve(), args.report.resolve()
    if len({source_path, output_path, report_path}) != 3:
        raise ValueError("input, output, and report paths must be distinct")
    source = source_path.read_bytes()
    patched, cave, verification = apply_patch(source)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(patched)
    report = make_report(source_path, output_path, source, patched, cave, verification)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"source SHA-256:  {report['source_sha256']}")
    print(f"patched SHA-256: {report['output_sha256']}")
    print(f"RR06 cave: file 0x{CAVE_FILE:X}, ELF 0x{CAVE_ELF:X}, {report['rr06_cave']['size']} bytes")
    print(f"changed bytes: {report['actual_changed_byte_count']}")
    print(f"wrote: {output_path}")
    print(f"report: {report_path}")


if __name__ == "__main__":
    main()
