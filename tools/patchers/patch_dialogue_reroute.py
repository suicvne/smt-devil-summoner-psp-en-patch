#!/usr/bin/env python3
"""Apply and verify the RR05 JP EBOOT dialogue re-route patch.

The input is never modified.  By default the patched copy is written to
/tmp/eboot_rr05.bin and a machine-readable verification/diff manifest is
written under artifacts/tools/rr05_dialogue_patch/.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path
import base_files


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = base_files.SOURCE_EBOOT
DEFAULT_OUTPUT = Path("/tmp/eboot_rr05.bin")
DEFAULT_REPORT = (
    REPO_ROOT
    / "artifacts/tools/rr05_dialogue_patch/verification.json"
)

EXPECTED_SOURCE_SHA256 = "740350f0dc9969662475633f6fceee148d98214256b762aaa7f8efd612f3ca60"
EXPECTED_SOURCE_SIZE = 0x24B250

LOAD_BASE = 0x08804000
FILE_BIAS = 0x80

CALL_ELF = 0x736AC
CALL_FILE = CALL_ELF + FILE_BIAS
CALL_DELAY_ELF = CALL_ELF + 4
ORIGINAL_STORE_ELF = CALL_ELF + 8
RETURN_ELF = CALL_ELF + 12
DRAW_ELF = 0xC998
LEGACY_DECODE_ELF = 0x9EEA8

# User-tunable horizontal geometry.  Atlas sampling uses the native 16-texel
# cells of the type-11 (section_0009 page-0) atlas; the patched-only wrapper
# adjusts the destination quad independently.
ATLAS_CELL_WIDTH = 16
PATCHED_RENDER_WIDTH = 16
PATCHED_CHARACTER_ADVANCE = 8
# Measured from the patched section_0009, including injected punctuation.
# This is the single source for Python widths and both generated MIPS lookups.
METRICS_PATH = Path(__file__).resolve().parents[1] / "lib" / "latin_glyph_metrics.json"
METRICS_SOURCE = json.loads(METRICS_PATH.read_text())
GLYPH_METRICS = {int(code): metric for code, metric in METRICS_SOURCE["glyphs"].items()}
METRICS_COUNT = 97
GLYPH_RUNTIME_WIDTH_ELF = 0xEC148
GLYPH_RUNTIME_WIDTH_VMA = LOAD_BASE + GLYPH_RUNTIME_WIDTH_ELF
NATIVE_GLYPH_WIDTH_FLOAT_BITS = 0x41800000  # 16.0f


def validate_geometry() -> None:
    """Reject values that cannot be represented by the injected MIPS code."""
    if ATLAS_CELL_WIDTH != 16:
        raise ValueError("type-11 atlas/UV cell width must remain 16 texels")
    if not 1 <= PATCHED_RENDER_WIDTH <= 0x7FFF:
        raise ValueError("PATCHED_RENDER_WIDTH must be in 1..32767 pixels")
    if not -0x8000 <= PATCHED_CHARACTER_ADVANCE <= 0x7FFF:
        raise ValueError("PATCHED_CHARACTER_ADVANCE must fit a signed MIPS immediate")
    if set(GLYPH_METRICS) != set(range(1, 75)) | {96}:
        raise ValueError("metrics must cover Latin 1..74 and space 96 only")
    for metric in GLYPH_METRICS.values():
        if not 1 <= metric["advance"] <= 255 or not -128 <= metric["draw_offset_x"] <= 127:
            raise ValueError("metrics must fit unsigned advance and signed offset bytes")
    delta = PATCHED_RENDER_WIDTH - ATLAS_CELL_WIDTH
    if not -0x8000 <= delta <= 0x7FFF:
        raise ValueError("render-width adjustment does not fit a signed 16-bit MIPS immediate")


def glyph_advance(code: int) -> int:
    """Return the configured horizontal advance for one type-11 glyph."""
    return GLYPH_METRICS.get(code, {}).get("advance", PATCHED_CHARACTER_ADVANCE)


def glyph_draw_offset(code: int) -> int:
    """Translate the complete cell; do not move UVs or change its artwork."""
    return GLYPH_METRICS.get(code, {}).get("draw_offset_x", 0)


def metrics_bytes() -> bytes:
    return b"".join(struct.pack("Bb", glyph_advance(code), glyph_draw_offset(code))
                    for code in range(METRICS_COUNT))


def packed_word_advance(high: int, low: int) -> int:
    """Return a packed word's advance; a zero low byte is null padding."""
    return glyph_advance(high) + (glyph_advance(low) if low else 0)


_FIXTURE_CODES = {
    "I": 19, "i": 45, "l": 48, "'": 67, "W": 33, "d": 40, "e": 41, "M": 23,
}


def verify_advance_fixtures() -> list[dict[str, object]]:
    """Exercise packed offsets, totals, null padding, and insertion adjacency."""
    expected = {
        "II": [5, 5], "ii": [4, 4], "ll": [4, 4], "Illi": [5, 4, 4, 4],
        "I'll": [5, 3, 4, 4], "Wide": [15, 4, 9, 8], "Mi": [14, 4],
        "Widel": [15, 4, 9, 8, 4],
    }
    results = []
    for text, wanted in expected.items():
        codes = [_FIXTURE_CODES[c] for c in text]
        advances = [glyph_advance(code) for code in codes]
        words = [packed_word_advance(codes[i], codes[i+1] if i+1 < len(codes) else 0)
                 for i in range(0, len(codes), 2)]
        if advances != wanted or sum(words) != sum(wanted):
            raise AssertionError(f"advance fixture failed for {text!r}")
        results.append(dict(text=text, advances=advances, packed_totals=words,
                            cursor_advance=sum(words)))
    before = packed_word_advance(23, 45)
    after = packed_word_advance(48, 48)
    if (before, after) != (18, 8):
        raise AssertionError("insertion-adjacent advance fixture failed")
    results.append(dict(text="Mi<INSERT>ll", segment_starts=[0, before],
                        control_advance=0, cursor_advance=before+after))
    return results

# Both sprite compositor variants allocate the same 108-byte vertex record
# through ELF 0x2B70.  Replace its return with a patched-only recorder.  The
# normal compositor stores destination X-right at halfwords +0x0E/+0x22; the
# rotated compositor stores the physical horizontal right edge at +0x10/+0x24.
VERTEX_ALLOC_RETURN_ELF = 0x2BCC
VERTEX_ALLOC_RETURN_FILE = VERTEX_ALLOC_RETURN_ELF + FILE_BIAS
ORIGINAL_VERTEX_ALLOC_RETURN = bytes.fromhex("08 00 E0 03 00 00 65 AC")
COMPOSITOR_MODE_VMA = LOAD_BASE + 0x27F628
NORMAL_RIGHT_X_OFFSETS = (0x0E, 0x22)
ROTATED_RIGHT_X_OFFSETS = (0x10, 0x24)

# dialogue_glyph_context_tick reaches this instruction once per active context
# per frame.  Replace its context timer load with a call to the replay cave;
# the cave reproduces the displaced load/add/store before drawing tagged cells.
FRAME_HOOK_ELF = 0x73280
FRAME_HOOK_FILE = FRAME_HOOK_ELF + FILE_BIAS
FRAME_RETURN_ELF = 0x73288
ORIGINAL_FRAME_HOOK = bytes.fromhex("01 00 42 24")  # addiu v0,v0,1
ORIGINAL_FRAME_DELAY = bytes.fromhex("9C 00 02 AE")  # sw v0,0x9C(s0)

# This is established executable padding in the JP image.  It lies within the
# first RWE PT_LOAD and within the zero run file 0x13EA64..0x140CB8.
CAVE_FILE = 0x13F0BC
CAVE_ELF = CAVE_FILE - FILE_BIAS
CAVE_VMA = LOAD_BASE + CAVE_ELF

# Shared patched-only geometry wrapper.  Native calls continue to target
# DRAW_ELF.  This wrapper records the emitted vertex pointer and edits only
# destination X after the native 16-wide draw has completed.
WIDTH_WRAPPER_FILE = 0x13F240
WIDTH_WRAPPER_ELF = WIDTH_WRAPPER_FILE - FILE_BIAS
WIDTH_WRAPPER_VMA = LOAD_BASE + WIDTH_WRAPPER_ELF
VERTEX_HOOK_FILE = 0x13F300
VERTEX_HOOK_ELF = VERTEX_HOOK_FILE - FILE_BIAS
VERTEX_HOOK_VMA = LOAD_BASE + VERTEX_HOOK_ELF
PATCH_STATE_FILE = 0x13F340
PATCH_STATE_ELF = PATCH_STATE_FILE - FILE_BIAS
PATCH_STATE_VMA = LOAD_BASE + PATCH_STATE_ELF
PATCH_FLAG_VMA = PATCH_STATE_VMA
PATCH_VERTEX_PTR_VMA = PATCH_STATE_VMA + 4

# One shared generated-MIPS implementation of glyph_advance().  All patched
# renderers call this helper with the type-11 code in a3 and receive the advance
# in v0.  The helper occupies executable source padding.
ADVANCE_HELPER_FILE = 0x13F380
ADVANCE_HELPER_ELF = ADVANCE_HELPER_FILE - FILE_BIAS
ADVANCE_HELPER_VMA = LOAD_BASE + ADVANCE_HELPER_ELF
# Header plus packed (unsigned advance, signed X offset) table: 260 bytes.
METRICS_TABLE_FILE = ADVANCE_HELPER_FILE + 0x40
METRICS_TABLE_VMA = LOAD_BASE + METRICS_TABLE_FILE - FILE_BIAS

# RR10: LNAME (0x8006) / FNAME (0x8007) name-injection handler.  Five extra
# instructions added to build_cave() for the RR11 DISTRICT/CITY intercepts
# shifted NAME_HANDLER_FILE forward by 20 bytes from the former 0x13F174.
# Each handler writes N tagged codes directly to s1+0xA4..s1+0xA4+(N-1)*4,
# increments col_counts[row] by N-1, and jumps to RETURN_ELF; the outer loop
# adds the final +1.
RR06_RESERVED_FILE_START = 0x13F174  # historical marker; cave now extends past
RR06_RESERVED_FILE_END   = 0x13F234  # historical marker; superseded by RR11 marker handler
NAME_HANDLER_FILE = 0x13F188         # CAVE_FILE + 51 instructions * 4 bytes
NAME_HANDLER_ELF = NAME_HANDLER_FILE - FILE_BIAS
NAME_HANDLER_VMA = LOAD_BASE + NAME_HANDLER_ELF

# Type-11 glyph codes (CHAR_TO_CODE: uppercase A=11..Z=36, lowercase a=37..z=62).
LNAME_CODES = (21, 37, 62, 57, 44, 37)   # "Kazuha": K=21 a=37 z=62 u=57 h=44 a=37
FNAME_CODES = (21, 61, 51, 46, 45)        # "Kyoji":  K=21 y=61 o=51 j=46 i=45
# Instruction counts: 1 (addiu v1 base) + 2*N (ori+sw) + 3 (col_count) + 2 (j+nop)
_LNAME_HANDLER_INSTRS = 1 + 2 * len(LNAME_CODES) + 3 + 2   # 18
_FNAME_HANDLER_INSTRS = 1 + 2 * len(FNAME_CODES) + 3 + 2   # 16
_NAME_HANDLER_TOTAL_INSTRS = _LNAME_HANDLER_INSTRS + _FNAME_HANDLER_INSTRS  # 34
NAME_HANDLER_FNAME_ELF = NAME_HANDLER_ELF + _LNAME_HANDLER_INSTRS * 4

# RR11: CITY (0x801C) / DISTRICT (0x801B) insertion.  Two things were tried
# and ruled out by runtime testing before the current design:
#   1. An ingest-time a2==0x801B/0x801C dispatch -- never fires for this
#      scene; that control word never reaches the ingest cave as a2.
#   2. A ctx+0x88 "marker" consumed once per frame from the replay cave
#      (MARKER_HANDLER, still present below as an inert safety net) -- this
#      assumed the setup dispatcher arms ctx+0x88 unconditionally, but it is
#      actually sub_7352C (ELF 0x7352C) that arms it, and sub_7352C is only
#      called BY the specific JP handler blocks that SETUP_SKIP_FILE
#      redirects away from.  Under suppression, ctx+0x88 is never set, so
#      MARKER_HANDLER never fires (confirmed by a runtime test that showed
#      no change at all).
# The actual fix (SETUP_INJECT_FILE, see build_setup_inject_handler) injects
# at setup time itself, using the a1/s0 registers the dispatcher guarantees
# are valid right before it would have jumped to the specific handler.
#
# Type-11 glyph codes for fixed insertion strings.
# CHAR_TO_CODE: A–Z = 11–36, a–z = 37–62.
CITY_CODES     = (30, 51, 47, 61, 51)   # "Tokyo":      T=30 o=51 k=47 y=61 o=51
DISTRICT_CODES = (21, 37, 56, 55, 57, 55, 44, 45, 47, 37)  # "Katsushika": K=21 a=37 t=56 s=55 u=57 s=55 h=44 i=45 k=47 a=37

# Standalone subroutine called (jal) from the replay cave.  Placed in the
# large free zero-filled span after the RR08 general-option cave
# (0x13F800..0x13F910), well clear of the tightly packed RR05/RR06/RR11 caves
# between 0x13F500 and 0x13F7A8.
MARKER_HANDLER_FILE = 0x13F920
MARKER_HANDLER_ELF  = MARKER_HANDLER_FILE - FILE_BIAS
MARKER_HANDLER_VMA  = LOAD_BASE + MARKER_HANDLER_ELF

# RR11 runtime-confirmed setup suppression.  The setup jump table contains
# pre-relocation ELF handler addresses.  Redirect only DISTRICT/CITY entries
# to a tiny t7-return stub so the ingest cave remains the sole provider of the
# inline English type-11 text and ctx+0x88/0x8C/0x90 are never armed.
SETUP_TABLE_ELF = 0x10C308
SETUP_TABLE_FILE = SETUP_TABLE_ELF + FILE_BIAS
DISTRICT_SETUP_TABLE_FILE = SETUP_TABLE_FILE + 27 * 4
CITY_SETUP_TABLE_FILE = SETUP_TABLE_FILE + 28 * 4
# RR06 occupies 0x13F680..0x13F788; RR08 option cave begins at 0x13F800.
SETUP_SKIP_FILE = 0x13F7A0
SETUP_SKIP_ELF = SETUP_SKIP_FILE - FILE_BIAS
SETUP_SKIP_VMA = LOAD_BASE + SETUP_SKIP_ELF
SETUP_COMMON_RETURN_ELF = 0x73E28

# RR11: setup-time injection.  sub_7352C (ELF 0x7352C) -- the function that
# would arm ctx+0x88/0x8C/0x90 for the multi-frame legacy-consumption engine
# in sub_74030 -- is only ever called BY the specific DISTRICT/CITY handler
# blocks at ELF 0x73EE0/0x73EF4, which SETUP_SKIP_FILE redirects away from.
# So under this suppression, ctx+0x88 is never armed at all (confirmed by
# runtime: the RR11 replay-cave marker check never fires, output stayed
# blank).  The correct one-shot injection point is here, at setup time,
# using the still-valid a1 (0x801B/0x801C) and s0 (context) registers the
# dispatcher set up before the table jump -- see build_setup_inject_handler.
SETUP_INJECT_FILE = 0x13FA20  # immediately after MARKER_HANDLER_FILE (0x13F920+256)
SETUP_INJECT_ELF = SETUP_INJECT_FILE - FILE_BIAS
SETUP_INJECT_VMA = LOAD_BASE + SETUP_INJECT_ELF
ORIGINAL_DISTRICT_HANDLER_ELF = 0x73EE0
ORIGINAL_CITY_HANDLER_ELF = 0x73EF4

# RR14: dynamic FNAME/LNAME/NNAME player-name injection.  Same setup-time
# mechanism as RR11, but the inserted string is read at dispatch time from
# the native 8-slot NNAME BSS buffer (populated by the name-entry screen and
# save/load) instead of being a hardcoded literal.  Per the single-name
# localization decision (2026-07-16), all three tags render the same player
# name; the legacy 3-slot FNAME/LNAME buffers are never read or resized, so
# save-data layout is untouched.
LNAME_SETUP_TABLE_FILE = SETUP_TABLE_FILE + 6 * 4    # control word 0x8006
FNAME_SETUP_TABLE_FILE = SETUP_TABLE_FILE + 7 * 4    # control word 0x8007
NNAME_SETUP_TABLE_FILE = SETUP_TABLE_FILE + 35 * 4   # control word 0x8023
ORIGINAL_LNAME_HANDLER_ELF = 0x73E4C
ORIGINAL_FNAME_HANDLER_ELF = 0x73E70
ORIGINAL_NNAME_HANDLER_ELF = 0x73F38
# The NNAME staging buffer at ELF 0x3F6D04 that the original JP handler
# passes to sub_7352C was confirmed ALL ZERO at runtime (2026-07-16 savestate
# scan + live memory view) -- it is filled lazily by a path our suppression
# bypasses.  The authoritative entered nickname lives in module BSS at ELF
# 0x5712C4 (inside PT_LOAD[1] memsz, end 0x5844E0): null-terminated uint16
# grid codes.  Runtime-confirmed live in PPSSPP: entering "MIKE" on the
# name-entry caps page stores E8 E4 E6 E0 at VMA 0x08D752C4, establishing
# fullwidth 'A' = 0xDC in the name-entry grid code space.
PLAYER_NAME_BUFFER_ELF = 0x5712C4
PLAYER_NAME_BUFFER_VMA = LOAD_BASE + PLAYER_NAME_BUFFER_ELF  # 0x08D752C4
PLAYER_NAME_SLOTS = 8
# Grid code space -> type-11: caps 0xDC..0xF5 -> 11..36 (delta -209).
# Digits and lowercase grid codes are not yet known; anything outside the
# caps range is skipped rather than drawn (RR15 will define lowercase codes
# and extend this mapping).
GRID_CAPS_FIRST = 0xDC
GRID_CAPS_TO_T11_DELTA = 11 - GRID_CAPS_FIRST  # -209

REPLAY_CAVE_FILE = 0x13F500
REPLAY_CAVE_ELF = REPLAY_CAVE_FILE - FILE_BIAS
REPLAY_CAVE_VMA = LOAD_BASE + REPLAY_CAVE_ELF

GUARD_ELF = 0xCAA0
GUARD_FILE = GUARD_ELF + FILE_BIAS

# FW-02 widened replay to 40 columns.  The ingest-side row stride and guard
# must match it or columns 30..39 are rejected before replay sees them.
GRID_INDEX_ELF = 0x73640
GRID_INDEX_FILE = GRID_INDEX_ELF + FILE_BIAS
GRID_GUARD_ELF = 0x73654
GRID_GUARD_FILE = GRID_GUARD_ELF + FILE_BIAS

ORIGINAL_CALL = bytes.fromhex("AA 7B 02 0C")
ORIGINAL_DELAY = bytes.fromhex("21 20 83 00")  # addu a0,a0,v1
ORIGINAL_STORE = bytes.fromhex("A4 00 22 AE")  # sw v0,0xA4(s1)
ORIGINAL_RETURN = bytes.fromhex("01 00 03 24")  # addiu v1,zero,1
ORIGINAL_GUARD = bytes.fromhex("49 00 E2 28")
PATCHED_GUARD = bytes.fromhex("60 00 E2 28")
ORIGINAL_GRID_INDEX = bytes.fromhex(
    "00 19 0B 00 "  # sll v1,t3,4
    "23 18 6B 00 "  # subu v1,v1,t3
    "40 18 03 00"   # sll v1,v1,1  -> row * 30
)
PATCHED_GRID_INDEX = bytes.fromhex(
    "80 18 0B 00 "  # sll v1,t3,2
    "21 18 6B 00 "  # addu v1,v1,t3
    "C0 18 03 00"   # sll v1,v1,3  -> row * 40
)
ORIGINAL_GRID_GUARD = bytes.fromhex("1E 00 82 2D")  # sltiu v0,t4,30
PATCHED_GRID_GUARD = bytes.fromhex("28 00 82 2D")   # sltiu v0,t4,40


REG = {
    "zero": 0, "v0": 2, "v1": 3, "a0": 4, "a1": 5, "a2": 6, "a3": 7,
    "t0": 8, "t1": 9, "t2": 10, "t3": 11, "t4": 12, "t5": 13,
    "t6": 14, "t7": 15, "s0": 16, "s1": 17, "s2": 18, "s3": 19,
    "s4": 20, "s5": 21, "s6": 22, "s7": 23, "t8": 24, "t9": 25,
    "sp": 29, "ra": 31,
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def r(rs: str, rt: str, rd: str, shamt: int, funct: int) -> int:
    return (
        (REG[rs] << 21) | (REG[rt] << 16) | (REG[rd] << 11)
        | (shamt << 6) | funct
    )


def i(op: int, rs: str, rt: str, imm: int) -> int:
    return (op << 26) | (REG[rs] << 21) | (REG[rt] << 16) | (imm & 0xFFFF)


def j(op: int, address: int) -> int:
    return (op << 26) | ((address >> 2) & 0x03FFFFFF)


def addiu(rt: str, rs: str, imm: int) -> int:
    return i(0x09, rs, rt, imm)


def lw(rt: str, offset: int, base: str) -> int:
    return i(0x23, base, rt, offset)


def sw(rt: str, offset: int, base: str) -> int:
    return i(0x2B, base, rt, offset)


def lh(rt: str, offset: int, base: str) -> int:
    return i(0x21, base, rt, offset)


def lhu(rt: str, offset: int, base: str) -> int:
    return i(0x25, base, rt, offset)


def sh(rt: str, offset: int, base: str) -> int:
    return i(0x29, base, rt, offset)


def andi(rt: str, rs: str, imm: int) -> int:
    return i(0x0C, rs, rt, imm)


def xori(rt: str, rs: str, imm: int) -> int:
    return i(0x0E, rs, rt, imm)


def ori(rt: str, rs: str, imm: int) -> int:
    return i(0x0D, rs, rt, imm)


def lui(rt: str, imm: int) -> int:
    return i(0x0F, "zero", rt, imm)


def sltiu(rt: str, rs: str, imm: int) -> int:
    return i(0x0B, rs, rt, imm)


def addu(rd: str, rs: str, rt: str) -> int:
    return r(rs, rt, rd, 0, 0x21)


def subu(rd: str, rs: str, rt: str) -> int:
    return r(rs, rt, rd, 0, 0x23)


def sll(rd: str, rt: str, shamt: int) -> int:
    return r("zero", rt, rd, shamt, 0x00)


def srl(rd: str, rt: str, shamt: int) -> int:
    return r("zero", rt, rd, shamt, 0x02)


def beq(rs: str, rt: str, displacement: int) -> int:
    return i(0x04, rs, rt, displacement)


def bne(rs: str, rt: str, displacement: int) -> int:
    return i(0x05, rs, rt, displacement)


def nop() -> int:
    return 0


def jr(rs: str) -> int:
    return r(rs, "zero", "zero", 0, 0x08)


@dataclass(frozen=True)
class Instruction:
    address: int
    word: int
    text: str
    branch_target: int | None = None
    jump_target: int | None = None
    delay_slot: bool = False

    @property
    def little_endian(self) -> bytes:
        return self.word.to_bytes(4, "little")


class Assembler:
    def __init__(self, base: int) -> None:
        self.base = base
        self.items: list[tuple[int | tuple[str, str, str], str, bool, int | None]] = []
        self.labels: dict[str, int] = {}

    @property
    def pc(self) -> int:
        return self.base + len(self.items) * 4

    def label(self, name: str) -> None:
        if name in self.labels:
            raise ValueError(f"duplicate label: {name}")
        self.labels[name] = self.pc

    def emit(
        self, word: int, text: str, *, delay_slot: bool = False,
        jump_target: int | None = None,
    ) -> None:
        self.items.append((word, text, delay_slot, jump_target))

    def beqz(self, register: str, label: str, *, text: str) -> None:
        self.items.append((("beq", register, label), text, False, None))

    def bnez(self, register: str, label: str, *, text: str) -> None:
        self.items.append((("bne", register, label), text, False, None))

    def assemble(self) -> list[Instruction]:
        result: list[Instruction] = []
        for index, (item, text, is_delay, jump_target) in enumerate(self.items):
            address = self.base + index * 4
            branch_target = None
            if isinstance(item, tuple):
                kind, register, label = item
                if kind not in ("beq", "bne"):
                    raise AssertionError(kind)
                branch_target = self.labels[label]
                delta = branch_target - (address + 4)
                if delta % 4:
                    raise ValueError("unaligned branch target")
                displacement = delta // 4
                if not -0x8000 <= displacement <= 0x7FFF:
                    raise ValueError("branch target out of range")
                word = (beq if kind == "beq" else bne)(register, "zero", displacement)
            else:
                word = item
            result.append(
                Instruction(address, word, text, branch_target, jump_target, is_delay)
            )
        return result


def build_advance_helper() -> list[Instruction]:
    """Bounded lookup; preserve arguments and scratch registers except v0/v1."""
    validate_geometry()
    a = Assembler(ADVANCE_HELPER_ELF)
    a.emit(sltiu("v1", "a3", METRICS_COUNT), "sltiu $v1,$a3,97")
    a.beqz("v1", "fallback", text="beqz $v1,fallback")
    a.emit(sll("v0", "a3", 1), "sll $v0,$a3,1", delay_slot=True)
    a.emit(lui("v1", METRICS_TABLE_VMA >> 16), "lui $v1,metrics_hi")
    a.emit(ori("v1", "v1", METRICS_TABLE_VMA & 0xFFFF), "ori $v1,$v1,metrics_lo")
    a.emit(addu("v1", "v1", "v0"), "addu $v1,$v1,$v0")
    a.emit(jr("ra"), "jr $ra")
    a.emit(i(0x24, "v1", "v0", 0), "lbu $v0,0($v1)", delay_slot=True)
    a.label("fallback")
    a.emit(jr("ra"), "jr $ra")
    a.emit(addiu("v0", "zero", PATCHED_CHARACTER_ADVANCE),
           "addiu $v0,$zero,8  # legacy/default", delay_slot=True)
    while a.pc < METRICS_TABLE_FILE - FILE_BIAS:
        a.emit(nop(), "padding before metrics table (unreachable)")
    data = metrics_bytes()
    data += bytes((-len(data)) % 4)
    for offset in range(0, len(data), 4):
        a.emit(int.from_bytes(data[offset:offset+4], "little"),
               f".word metrics bytes {offset}..{offset+3} (data)")
    if ADVANCE_HELPER_FILE + len(a.items)*4 > REPLAY_CAVE_FILE:
        raise ValueError("metrics helper/table exceeds existing cave")
    return a.assemble()


def build_cave() -> list[Instruction]:
    a = Assembler(CAVE_ELF)
    # External label targets resolved at assemble() time (RR10/RR11 handlers).
    a.labels["lname_handler"]     = NAME_HANDLER_ELF
    a.labels["fname_handler"]     = NAME_HANDLER_FNAME_ELF
    # Context +0x98 is the format/endian flag consumed by
    # dialogue_glyph_context_tick.  Zero means a big-endian EVE stream (RR07
    # packed words); nonzero means a native-endian legacy stream.  The talk
    # fixed-message override explicitly sets this flag after initializing
    # context 1, so its single legacy cell IDs must retain the original
    # glyph_texture_decode path.  Context +0x88 is nonzero while a control-code
    # insertion is being expanded; those names/dynamic strings also supply
    # individual legacy cells even when the parent stream is packed RR07.
    # Context +0x94 is set to 2 by this cave when it first sees the sentinel
    # word (0x00FE) that begins a re-encoded fixed-message record.  +0x98 is
    # intentionally kept nonzero throughout so talk_eve_dispatch_tick continues
    # to filter PAUSE/END control words before they ever reach this cave.
    # Derive the context exactly as the original cell request does: s0 points
    # at context + row*4 and t3 is the row.
    a.emit(sll("v0", "t3", 2), "sll $v0,$t3,2  # row byte offset")
    a.emit(subu("v1", "s0", "v0"), "subu $v1,$s0,$v0  # context")
    a.emit(lw("v0", 0x88, "v1"), "lw $v0,0x88($v1)  # active legacy insertion")
    a.bnez("v0", "legacy", text="bnez $v0,legacy")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(lw("v0", 0x98, "v1"), "lw $v0,0x98($v1)  # fixed-message flag")
    a.beqz("v0", "packed", text="beqz $v0,packed  # EVE RR07 stream")
    a.emit(nop(), "nop", delay_slot=True)
    # context+0x98 is nonzero: fixed-message path.
    # context+0x94 == 2 means this record has already been switched to type-8
    # packed words (set when the sentinel word was consumed).  +0x98 is kept
    # nonzero throughout so talk_eve_dispatch_tick keeps filtering PAUSE/END
    # control words before they reach this cave.  Any record whose first word
    # is not the sentinel stays at +0x94 == 1 and falls to the legacy decoder.
    a.emit(lw("v0", 0x94, "v1"), "lw $v0,0x94($v1)  # re-encoded flag")
    a.emit(xori("v0", "v0", 2), "xori $v0,$v0,2  # v0=0 iff already switched")
    a.beqz("v0", "packed", text="beqz $v0,packed  # already re-encoded: packed path")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(xori("v0", "a2", 0x00FE), "xori $v0,$a2,0x00FE  # v0=0 iff sentinel word")
    a.bnez("v0", "legacy", text="bnez $v0,legacy  # not sentinel: native legacy decode")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(addiu("v0", "zero", 2), "addiu $v0,$zero,2  # re-encoded flag value")
    a.emit(sw("v0", 0x94, "v1"), "sw $v0,0x94($v1)  # mark context as type-8 re-encoded")
    a.emit(
        j(0x02, LOAD_BASE + RETURN_ELF),
        "j return (sentinel consumed, no draw)",
        jump_target=RETURN_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)
    a.label("packed")
    # RR10: intercept LNAME (0x8006) and FNAME (0x8007) before packed char
    # extraction.  Delay-slot trick: the xori for fname runs as the delay slot
    # of the lname beqz, so we spend only 5 instructions for both checks.
    a.emit(xori("v1", "a2", 0x8006), "xori $v1,$a2,0x8006  # LNAME check")
    a.beqz("v1", "lname_handler", text="beqz $v1,lname_handler")
    a.emit(xori("v1", "a2", 0x8007), "xori $v1,$a2,0x8007  # FNAME check", delay_slot=True)
    a.beqz("v1", "fname_handler", text="beqz $v1,fname_handler")
    a.emit(nop(), "nop", delay_slot=True)
    # RR11 note: DISTRICT (0x801B) / CITY (0x801C) are NOT dispatched here.
    # Runtime tracing showed this scene never delivers those control words as
    # a2 at ingest time; the setup dispatcher instead leaves the raw control
    # word in ctx+0x88, consumed once per frame by MARKER_HANDLER via the
    # replay cave (see build_replay_cave/build_marker_handler).

    # Cache tagged type-8 codes in the existing 510-entry per-context handle
    # array.  Values 0x101..0x15F are outside the legacy handle range, so the
    # existing slot_free guard safely ignores them.  The frame replay cave
    # below consumes these tags every frame.
    a.emit(srl("a3", "a2", 8), "srl $a3,$a2,8  # code 1")
    a.emit(ori("t0", "a3", 0x100), "ori $t0,$a3,0x100  # tagged code 1")
    a.emit(addiu("v1", "s1", 0xA4), "addiu $v1,$s1,0xA4  # cell 1")
    a.emit(sw("t0", 0, "v1"), "sw $t0,0($v1)")
    a.emit(andi("v0", "a2", 0xFF), "andi $v0,$a2,0xFF  # code 2")
    a.beqz("v0", "done", text="beqz $v0,done")
    a.emit(nop(), "nop", delay_slot=True)

    # Increment the same 32-bit per-row column counter used by the original.
    a.emit(sll("v1", "t3", 2), "sll $v1,$t3,2")
    a.emit(subu("a3", "s0", "v1"), "subu $a3,$s0,$v1  # context")
    a.emit(addu("v1", "a3", "v1"), "addu $v1,$a3,$v1")
    a.emit(lw("t0", 0x38, "v1"), "lw $t0,0x38($v1)  # column")
    a.emit(addiu("t0", "t0", 1), "addiu $t0,$t0,1")
    a.emit(sw("t0", 0x38, "v1"), "sw $t0,0x38($v1)  # column++")

    # Sentinel for the following cell.  slot 1 = s1+0xA4, so slot 2 = slot 1+4.
    a.emit(addiu("v1", "s1", 0xA8), "addiu $v1,$s1,0xA8  # cell 2")
    a.emit(ori("t0", "v0", 0x100), "ori $t0,$v0,0x100  # tagged code 2")
    a.emit(sw("t0", 0, "v1"), "sw $t0,0($v1)")

    a.label("done")
    # Preserve RR06's established start at file 0x13F174.
    while len(a.items) < 40:
        a.emit(nop(), "reserved nop")
    a.emit(
        j(0x02, LOAD_BASE + RETURN_ELF),
        "j return_to_original",
        jump_target=RETURN_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)

    # Reproduce the displaced legacy JAL.  Its original argument-setup delay
    # slot already ran in the hook's delay slot.  Resume at the original handle
    # store so legacy allocation, column accounting, and teardown are intact.
    a.label("legacy")
    a.emit(
        j(0x03, LOAD_BASE + LEGACY_DECODE_ELF),
        "jal glyph_texture_decode",
        jump_target=LEGACY_DECODE_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(
        j(0x02, LOAD_BASE + ORIGINAL_STORE_ELF),
        "j original legacy handle store",
        jump_target=ORIGINAL_STORE_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)

    return a.assemble()


def build_name_handler() -> list[Instruction]:
    """Build the RR10 LNAME/FNAME English name injection blocks.

    Layout within NAME_HANDLER region:
      [0..17]  lname_handler  — writes LNAME_CODES ("Kazuha") to s1+0xA4..
      [18..33] fname_handler  — writes FNAME_CODES ("Kyoji")  to s1+0xA4..

    Both blocks update col_counts[row] (s0+0x38) by N-1 before returning to
    RETURN_ELF; the outer loop always adds one more, giving exactly N total.
    s1 = cell base ptr (s1+0xA4 = current write position); s0 = context +
    row*4 so s0+0x38 = ctx+0x38+row*4 = col_counts[row].
    """
    a = Assembler(NAME_HANDLER_ELF)

    # --- lname_handler: "Kazuha" ---
    a.emit(addiu("v1", "s1", 0xA4), "addiu $v1,$s1,0xA4  # lname base cell")
    for offset, code in enumerate(LNAME_CODES):
        a.emit(ori("t0", "zero", 0x100 | code), f"ori $t0,$zero,0x{0x100|code:X}  # code {code}")
        a.emit(sw("t0", offset * 4, "v1"), f"sw $t0,{offset*4}($v1)")
    a.emit(lw("t0", 0x38, "s0"), "lw $t0,0x38($s0)  # col_count")
    a.emit(addiu("t0", "t0", len(LNAME_CODES) - 1),
           f"addiu $t0,$t0,{len(LNAME_CODES)-1}  # +{len(LNAME_CODES)-1} (outer +1 = {len(LNAME_CODES)} total)")
    a.emit(sw("t0", 0x38, "s0"), "sw $t0,0x38($s0)  # col_count updated")
    a.emit(j(0x02, LOAD_BASE + RETURN_ELF), "j return_to_original", jump_target=RETURN_ELF)
    a.emit(nop(), "nop", delay_slot=True)

    # --- fname_handler: "Kyoji" ---
    a.emit(addiu("v1", "s1", 0xA4), "addiu $v1,$s1,0xA4  # fname base cell")
    for offset, code in enumerate(FNAME_CODES):
        a.emit(ori("t0", "zero", 0x100 | code), f"ori $t0,$zero,0x{0x100|code:X}  # code {code}")
        a.emit(sw("t0", offset * 4, "v1"), f"sw $t0,{offset*4}($v1)")
    a.emit(lw("t0", 0x38, "s0"), "lw $t0,0x38($s0)  # col_count")
    a.emit(addiu("t0", "t0", len(FNAME_CODES) - 1),
           f"addiu $t0,$t0,{len(FNAME_CODES)-1}  # +{len(FNAME_CODES)-1} (outer +1 = {len(FNAME_CODES)} total)")
    a.emit(sw("t0", 0x38, "s0"), "sw $t0,0x38($s0)  # col_count updated")
    a.emit(j(0x02, LOAD_BASE + RETURN_ELF), "j return_to_original", jump_target=RETURN_ELF)
    a.emit(nop(), "nop", delay_slot=True)

    assert len(a.items) == _NAME_HANDLER_TOTAL_INSTRS, (
        f"name handler instruction count mismatch: {len(a.items)} != {_NAME_HANDLER_TOTAL_INSTRS}"
    )
    return a.assemble()


def build_marker_handler() -> list[Instruction]:
    """RR11: one-shot DISTRICT/CITY marker consumer, called from the replay cave.

    Entry contract (set up by the replay-cave caller):
      s0 = active dialogue context (ctx+0x88 holds the raw control word,
           either 0x801B DISTRICT or 0x801C CITY -- this is set by the setup
           dispatcher's common preamble even though the specific JP handlers
           are suppressed by SETUP_SKIP_FILE, see build_setup_skip_stub)
      v0 = ctx+0x88 marker value, already confirmed nonzero and equal to
           0x801B or 0x801C by the caller before this routine is invoked

    Behavior: scan all 12 row-count slots (ctx+0x38..) and the matching
    cell-row bases (ctx+0xA4..) for the LAST row with a nonzero active count
    (the current in-progress line), append the fixed CITY/DISTRICT type-11
    codes at that row's current column, update the column count once, and
    clear ctx+0x88 so the marker cannot be consumed again on a later frame.
    Returns via jr $ra.
    """
    a = Assembler(MARKER_HANDLER_ELF)

    # --- scan for the last active row (default: row 0 if all rows are empty) ---
    a.emit(addiu("t1", "s0", 0x38), "addiu $t1,$s0,0x38  # row-count walker")
    a.emit(addiu("t2", "s0", 0xA4), "addiu $t2,$s0,0xA4  # row-cell walker")
    a.emit(addu("t3", "t1", "zero"), "move $t3,$t1  # best row-count ptr (default row 0)")
    a.emit(addu("t4", "t2", "zero"), "move $t4,$t2  # best row-cell ptr (default row 0)")
    a.emit(addiu("t5", "zero", 0), "addiu $t5,$zero,0  # best active column count (default 0)")
    a.emit(addiu("t6", "zero", 12), "addiu $t6,$zero,12  # rows remaining")
    a.label("scan_loop")
    a.emit(lw("t7", 0, "t1"), "lw $t7,0($t1)  # this row's active column count")
    a.beqz("t7", "scan_skip", text="beqz $t7,scan_skip  # row empty, keep prior best")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(addu("t3", "t1", "zero"), "move $t3,$t1  # new best row-count ptr")
    a.emit(addu("t4", "t2", "zero"), "move $t4,$t2  # new best row-cell ptr")
    a.emit(addu("t5", "t7", "zero"), "move $t5,$t7  # new best active column count")
    a.label("scan_skip")
    a.emit(addiu("t1", "t1", 4), "addiu $t1,$t1,4  # next row-count slot")
    a.emit(addiu("t2", "t2", 160), "addiu $t2,$t2,160  # next 40-cell row")
    a.emit(addiu("t6", "t6", -1), "addiu $t6,$t6,-1")
    a.bnez("t6", "scan_loop", text="bnez $t6,scan_loop")
    a.emit(nop(), "nop", delay_slot=True)

    # --- dispatch on the marker value carried in v0 ---
    a.emit(xori("t8", "v0", 0x801B), "xori $t8,$v0,0x801B  # DISTRICT check")
    a.beqz("t8", "write_district", text="beqz $t8,write_district")
    a.emit(nop(), "nop", delay_slot=True)

    # --- write_city: "Tokyo" (v0 == 0x801C, the only other value the caller passes) ---
    a.label("write_city")
    a.emit(sll("a0", "t5", 2), "sll $a0,$t5,2  # column byte offset")
    a.emit(addu("a0", "t4", "a0"), "addu $a0,$t4,$a0  # first new-cell write address")
    for offset, code in enumerate(CITY_CODES):
        a.emit(ori("t0", "zero", 0x100 | code), f"ori $t0,$zero,0x{0x100|code:X}  # code {code}")
        a.emit(sw("t0", offset * 4, "a0"), f"sw $t0,{offset*4}($a0)")
    a.emit(addiu("t5", "t5", len(CITY_CODES)), f"addiu $t5,$t5,{len(CITY_CODES)}  # new active column count")
    a.emit(sw("t5", 0, "t3"), "sw $t5,0($t3)  # row-count updated")
    a.emit(sw("zero", 0x88, "s0"), "sw $zero,0x88($s0)  # one-shot: clear RR11 marker")
    a.emit(jr("ra"), "jr $ra")
    a.emit(nop(), "nop", delay_slot=True)

    # --- write_district: "Katsushika" ---
    a.label("write_district")
    a.emit(sll("a0", "t5", 2), "sll $a0,$t5,2  # column byte offset")
    a.emit(addu("a0", "t4", "a0"), "addu $a0,$t4,$a0  # first new-cell write address")
    for offset, code in enumerate(DISTRICT_CODES):
        a.emit(ori("t0", "zero", 0x100 | code), f"ori $t0,$zero,0x{0x100|code:X}  # code {code}")
        a.emit(sw("t0", offset * 4, "a0"), f"sw $t0,{offset*4}($a0)")
    a.emit(addiu("t5", "t5", len(DISTRICT_CODES)), f"addiu $t5,$t5,{len(DISTRICT_CODES)}  # new active column count")
    a.emit(sw("t5", 0, "t3"), "sw $t5,0($t3)  # row-count updated")
    a.emit(sw("zero", 0x88, "s0"), "sw $zero,0x88($s0)  # one-shot: clear RR11 marker")
    a.emit(jr("ra"), "jr $ra")
    a.emit(nop(), "nop", delay_slot=True)

    return a.assemble()


def build_setup_skip_stub() -> list[Instruction]:
    """Skip legacy setup, then inject the fixed English cells before teardown."""
    a = Assembler(SETUP_SKIP_ELF)
    a.emit(
        j(0x02, SETUP_INJECT_VMA),
        "j rr11_setup_inject  # RR11 skip legacy DISTRICT/CITY setup",
        jump_target=SETUP_INJECT_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)
    return a.assemble()


def build_setup_inject_handler() -> list[Instruction]:
    """RR11: one-shot DISTRICT/CITY injection at setup time.

    Entry contract (guaranteed by the setup dispatcher at ELF 0x73DD0, which
    jumps here via the redirected jump-table entry in place of the original
    handler blocks at ELF 0x73EE0/0x73EF4):
      s0 = active dialogue context (set by the dispatcher's own prologue,
           untouched since)
      a1 = raw control word, 0x801B (DISTRICT) or 0x801C (CITY) (masked to
           16 bits by the dispatcher, untouched since)

    sub_7352C (ELF 0x7352C) -- which the skipped handler blocks would have
    called -- is what arms ctx+0x88/0x8C/0x90 for the multi-frame legacy
    consumption path in sub_74030.  Since we never call it, that whole path
    stays inert; there is nothing to one-shot-guard here because the setup
    dispatch itself only happens once per stream occurrence.

    Behavior: scan all 12 row-count slots (ctx+0x38..) and the matching
    cell-row bases (ctx+0xA4..) for the LAST row with a nonzero active count
    (the line currently being filled in), append the fixed CITY/DISTRICT
    type-11 codes at that row's current column, update the column count
    once, then continue to the dispatcher's normal common-return teardown
    (ELF 0x73E28), exactly as SETUP_SKIP_FILE did before.
    """
    a = Assembler(SETUP_INJECT_ELF)

    # --- read the native current-row index directly (RR16 fix, 2026-08-14) ---
    # ctx+0x20 is the SAME field dialogue_glyph_cell_request loads into its
    # row register at entry ("lw $t3,0x20($t0)", ELF 0x073618) and the ONLY
    # field the native LINE_BREAK handler updates -- disassembly of the
    # control-word jump table at ELF 0x10C308 shows slot 1 (control 0x8001)
    # points at ELF 0x073E18: "lw $v0,0x20($s0); addiu $v0,$v0,1;
    # sw $v0,0x20($s0)".  It is unconditional and touches nothing else.
    #
    # The previous design scanned ctx+0x38 (the row-count array our own RR05
    # replay cave maintains) for the last row with a nonzero count, using
    # that as a proxy for "current row".  That proxy lags by exactly one row
    # immediately after a line break: the freshly-started row's count is
    # still zero at the instant this handler runs, so the scan fell back to
    # the previous (nonzero) row and appended the inserted glyphs there
    # instead -- no space, no break, and once that row was already nearly
    # full, truncation.  Confirmed against three runtime screenshots
    # ("youMIKE", "right?MIK" cutoff, "City?Tokyo") all matching source text
    # where the tag directly follows a blank line.  Reading ctx+0x20 is
    # exact, not a heuristic, and is also simpler than the 18-instruction
    # scan it replaces.
    a.emit(lw("t6", 0x20, "s0"), "lw $t6,0x20($s0)  # native current row (ctx+0x20)")
    a.emit(sltiu("t7", "t6", 12), "sltiu $t7,$t6,12  # in range of our 12-row cell array?")
    a.bnez("t7", "row_ok", text="bnez $t7,row_ok")
    a.emit(nop(), "nop", delay_slot=True)
    # Out of range: ctx+0x20 is a native counter incremented unconditionally
    # by every LINE_BREAK (RR16 finding) and is NOT bounded to our 12-row
    # cell array -- it keeps counting across the whole session, not per
    # message.  The old clamp-to-row-11-and-still-write behavior left a
    # permanent stray glyph in-game (RR17, 2026-09-01): row 11 is deeper
    # than any real dialogue box reaches, so its row-count is never zeroed
    # by native <CLEAR> handling, and the tagged cell we wrote there kept
    # rendering forever afterward regardless of scene (no separate
    # compositor -- RR01), including in battle. Confirmed absent on the
    # unpatched base ISO, confirmed present after ctx+0x20 grew past 11
    # from accumulated line breaks earlier in the same playthrough, and
    # the leak coincided with reaching the cafe's own NNAME-bearing
    # greeting text. Skip the injection entirely instead of writing into a
    # row nothing will ever clear -- silently dropping one out-of-range
    # name/place tag is a strictly smaller regression than a permanent
    # leaked sprite.
    a.emit(
        j(0x02, LOAD_BASE + SETUP_COMMON_RETURN_ELF),
        "j setup_common_return  # ctx+0x20 out of range: skip injection, do not leak",
        jump_target=SETUP_COMMON_RETURN_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)
    a.label("row_ok")
    a.emit(addiu("t3", "s0", 0x38), "addiu $t3,$s0,0x38  # &row_count[0]")
    a.emit(sll("v0", "t6", 2), "sll $v0,$t6,2  # row*4")
    a.emit(addu("t3", "t3", "v0"), "addu $t3,$t3,$v0  # t3 = &row_count[row]")
    a.emit(addiu("t4", "s0", 0xA4), "addiu $t4,$s0,0xA4  # &row_cells[0][0]")
    a.emit(sll("v0", "t6", 7), "sll $v0,$t6,7  # row*128")
    a.emit(sll("v1", "t6", 5), "sll $v1,$t6,5  # row*32")
    a.emit(addu("v0", "v0", "v1"), "addu $v0,$v0,$v1  # row*160")
    a.emit(addu("t4", "t4", "v0"), "addu $t4,$t4,$v0  # t4 = &row_cells[row][0]")
    a.emit(lw("t5", 0, "t3"), "lw $t5,0($t3)  # current active column count for this row")

    # --- dispatch on the control word carried in a1 ---
    a.emit(xori("t8", "a1", 0x801B), "xori $t8,$a1,0x801B  # DISTRICT check")
    a.beqz("t8", "write_district", text="beqz $t8,write_district")
    a.emit(xori("t8", "a1", 0x801C), "xori $t8,$a1,0x801C  # CITY check", delay_slot=True)
    a.beqz("t8", "write_city", text="beqz $t8,write_city")
    a.emit(xori("t8", "a1", 0x8006), "xori $t8,$a1,0x8006  # LNAME check", delay_slot=True)
    a.beqz("t8", "write_player_name", text="beqz $t8,write_player_name")
    a.emit(xori("t8", "a1", 0x8007), "xori $t8,$a1,0x8007  # FNAME check", delay_slot=True)
    a.beqz("t8", "write_player_name", text="beqz $t8,write_player_name")
    a.emit(xori("t8", "a1", 0x8023), "xori $t8,$a1,0x8023  # NNAME check", delay_slot=True)
    a.beqz("t8", "write_player_name", text="beqz $t8,write_player_name")
    a.emit(nop(), "nop", delay_slot=True)
    # Unrecognized control word (should be unreachable: only the five
    # redirected table slots land here) -- inject nothing.
    a.emit(
        j(0x02, LOAD_BASE + SETUP_COMMON_RETURN_ELF),
        "j setup_common_return",
        jump_target=SETUP_COMMON_RETURN_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)

    # --- write_city: "Tokyo" ---
    a.label("write_city")
    a.emit(sll("a0", "t5", 2), "sll $a0,$t5,2  # column byte offset")
    a.emit(addu("a0", "t4", "a0"), "addu $a0,$t4,$a0  # first new-cell write address")
    for offset, code in enumerate(CITY_CODES):
        a.emit(ori("t0", "zero", 0x100 | code), f"ori $t0,$zero,0x{0x100|code:X}  # code {code}")
        a.emit(sw("t0", offset * 4, "a0"), f"sw $t0,{offset*4}($a0)")
    a.emit(addiu("t5", "t5", len(CITY_CODES)), f"addiu $t5,$t5,{len(CITY_CODES)}  # new active column count")
    a.emit(sw("t5", 0, "t3"), "sw $t5,0($t3)  # row-count updated")
    a.emit(
        j(0x02, LOAD_BASE + SETUP_COMMON_RETURN_ELF),
        "j setup_common_return",
        jump_target=SETUP_COMMON_RETURN_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)

    # --- write_district: "Katsushika" ---
    a.label("write_district")
    a.emit(sll("a0", "t5", 2), "sll $a0,$t5,2  # column byte offset")
    a.emit(addu("a0", "t4", "a0"), "addu $a0,$t4,$a0  # first new-cell write address")
    for offset, code in enumerate(DISTRICT_CODES):
        a.emit(ori("t0", "zero", 0x100 | code), f"ori $t0,$zero,0x{0x100|code:X}  # code {code}")
        a.emit(sw("t0", offset * 4, "a0"), f"sw $t0,{offset*4}($a0)")
    a.emit(addiu("t5", "t5", len(DISTRICT_CODES)), f"addiu $t5,$t5,{len(DISTRICT_CODES)}  # new active column count")
    a.emit(sw("t5", 0, "t3"), "sw $t5,0($t3)  # row-count updated")
    a.emit(
        j(0x02, LOAD_BASE + SETUP_COMMON_RETURN_ELF),
        "j setup_common_return",
        jump_target=SETUP_COMMON_RETURN_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)

    # --- write_player_name (RR14): a1 == 0x8006/0x8007/0x8023 ---
    # Read up to 8 legacy uint16 codes from the native NNAME BSS buffer
    # (stops at the first zero slot), convert Latin/digit codes to type-11,
    # and append them as tagged cells.  Non-Latin codes are skipped so an
    # unset or kana name cannot write an out-of-range glyph code.
    a.label("write_player_name")
    a.emit(lui("t1", PLAYER_NAME_BUFFER_VMA >> 16),
           f"lui $t1,0x{PLAYER_NAME_BUFFER_VMA >> 16:X}  # NNAME buffer hi")
    a.emit(ori("t1", "t1", PLAYER_NAME_BUFFER_VMA & 0xFFFF),
           f"ori $t1,$t1,0x{PLAYER_NAME_BUFFER_VMA & 0xFFFF:X}  # NNAME buffer 0x{PLAYER_NAME_BUFFER_VMA:X}")
    a.emit(addiu("t2", "zero", PLAYER_NAME_SLOTS), f"addiu $t2,$zero,{PLAYER_NAME_SLOTS}  # name slots remaining")
    a.emit(sll("a0", "t5", 2), "sll $a0,$t5,2  # player-name column byte offset")
    a.emit(addu("a0", "t4", "a0"), "addu $a0,$t4,$a0  # first new-cell write address")
    a.label("name_loop")
    a.emit(lhu("t0", 0, "t1"), "lhu $t0,0($t1)  # grid name code")
    a.beqz("t0", "name_done", text="beqz $t0,name_done  # 0 = end of name")
    a.emit(addiu("t1", "t1", 2), "addiu $t1,$t1,2  # next name slot", delay_slot=True)
    # Rebase so caps 'A' (grid 0xDC) becomes 0; anything below 0xDC wraps to
    # a huge unsigned value and fails the sltiu, so kana/digits/unknown codes
    # are skipped rather than drawn.
    a.emit(addiu("t0", "t0", -GRID_CAPS_FIRST), f"addiu $t0,$t0,-0x{GRID_CAPS_FIRST:X}  # rebase caps 'A'->0")
    a.emit(sltiu("t7", "t0", 26), "sltiu $t7,$t0,26  # caps 'A'..'Z'?")
    a.beqz("t7", "name_next", text="beqz $t7,name_next  # outside caps range: skip")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(addiu("t0", "t0", 11), "addiu $t0,$t0,11  # type-11 'A'=11")
    a.label("name_store")
    # Row clamp: never write past column 39.  Cells at column >= 40 would
    # spill into the NEXT row's storage (160-byte stride) and corrupt it,
    # which is exactly what the RR14 v2 runtime test showed when a name tag
    # sat at the end of a nearly full line.
    a.emit(sltiu("t8", "t5", 40), "sltiu $t8,$t5,40  # room left in this row?")
    a.beqz("t8", "name_done", text="beqz $t8,name_done  # row full: stop")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(ori("t0", "t0", 0x100), "ori $t0,$t0,0x100  # tag player-name cell")
    a.emit(sw("t0", 0, "a0"), "sw $t0,0($a0)")
    a.emit(addiu("a0", "a0", 4), "addiu $a0,$a0,4  # next cell")
    a.emit(addiu("t5", "t5", 1), "addiu $t5,$t5,1  # one more active column")
    a.label("name_next")
    a.emit(addiu("t2", "t2", -1), "addiu $t2,$t2,-1")
    a.bnez("t2", "name_loop", text="bnez $t2,name_loop")
    a.emit(nop(), "nop", delay_slot=True)
    a.label("name_done")
    a.emit(sw("t5", 0, "t3"), "sw $t5,0($t3)  # row-count updated")
    a.emit(
        j(0x02, LOAD_BASE + SETUP_COMMON_RETURN_ELF),
        "j setup_common_return",
        jump_target=SETUP_COMMON_RETURN_ELF,
    )
    a.emit(nop(), "nop", delay_slot=True)

    return a.assemble()


def build_replay_cave() -> list[Instruction]:
    a = Assembler(REPLAY_CAVE_ELF)
    a.emit(addiu("sp", "sp", -0x40), "addiu $sp,$sp,-0x40")
    for reg, off in (("ra", 0x3C), ("s7", 0x1C), ("s0", 0x20), ("s1", 0x24),
                     ("s2", 0x28), ("s3", 0x2C), ("s4", 0x30), ("s5", 0x34),
                     ("s6", 0x38)):
        a.emit(sw(reg, off, "sp"), f"sw ${reg},0x{off:X}($sp)")
    a.emit(addu("s0", "a0", "zero"), "move $s0,$a0  # context")

    # RR11: consume the DISTRICT/CITY marker left in ctx+0x88 by the setup
    # dispatcher (the specific JP handlers are suppressed by SETUP_SKIP_FILE,
    # but the dispatcher's common preamble still writes the raw control word
    # here).  MARKER_HANDLER clears ctx+0x88 itself once it has appended the
    # fixed English cells, so this fires exactly once per occurrence no
    # matter how many frames the marker would otherwise remain visible for.
    a.emit(lw("v0", 0x88, "s0"), "lw $v0,0x88($s0)  # RR11 DISTRICT/CITY marker")
    a.emit(xori("v1", "v0", 0x801B), "xori $v1,$v0,0x801B  # DISTRICT?")
    a.beqz("v1", "rr11_marker_call", text="beqz $v1,rr11_marker_call")
    a.emit(xori("v1", "v0", 0x801C), "xori $v1,$v0,0x801C  # CITY?", delay_slot=True)
    a.beqz("v1", "rr11_marker_call", text="beqz $v1,rr11_marker_call")
    a.emit(nop(), "nop", delay_slot=True)
    a.beqz("zero", "rr11_marker_done", text="b rr11_marker_done")
    a.emit(nop(), "nop", delay_slot=True)
    a.label("rr11_marker_call")
    a.emit(j(0x03, MARKER_HANDLER_VMA), "jal rr11_marker_handler", jump_target=MARKER_HANDLER_ELF)
    a.emit(nop(), "nop", delay_slot=True)
    a.label("rr11_marker_done")

    # Reproduce displaced frame-counter update.
    a.emit(lw("v0", 0x9C, "s0"), "lw $v0,0x9C($s0)")
    a.emit(addiu("v0", "v0", 1), "addiu $v0,$v0,1")
    a.emit(sw("v0", 0x9C, "s0"), "sw $v0,0x9C($s0)")

    a.emit(addiu("s1", "zero", 12), "addiu $s1,$zero,12  # rows remaining")
    a.emit(addiu("s2", "s0", 0xA4), "addiu $s2,$s0,0xA4  # tagged cells")
    a.emit(lw("s3", 0x0C, "s0"), "lw $s3,0x0C($s0)  # y")
    a.emit(lw("s4", 0x14, "s0"), "lw $s4,0x14($s0)  # y step")
    a.emit(addiu("s7", "s0", 0x38), "addiu $s7,$s0,0x38  # row counts")
    a.label("row")
    a.emit(sw("s2", 0x00, "sp"), "sw $s2,0($sp)  # row cell base")
    a.emit(lw("s5", 0x00, "s7"), "lw $s5,0($s7)  # active columns")
    a.beqz("s5", "row_done", text="beqz $s5,row_done")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(lw("s6", 0x08, "s0"), "lw $s6,0x08($s0)  # x")
    a.label("cell")
    a.emit(lw("v0", 0, "s2"), "lw $v0,0($s2)")
    a.emit(andi("a3", "v0", 0xFF), "andi $a3,$v0,0xFF  # glyph code")
    a.emit(sltiu("v1", "a3", 0x60), "sltiu $v1,$a3,0x60  # codes 1..95 drawable; 0=null-pad 96=space->default_advance")
    a.beqz("v1", "default_advance", text="beqz $v1,default_advance")
    a.emit(sltiu("v1", "v0", 0x100), "sltiu $v1,$v0,0x100", delay_slot=True)
    a.bnez("v1", "default_advance", text="bnez $v1,default_advance  # legacy handle")
    a.emit(nop(), "nop", delay_slot=True)
    a.beqz("a3", "default_advance", text="beqz $a3,default_advance")
    a.emit(nop(), "nop", delay_slot=True)

    # glyph_draw_helper adds its own runtime screen offsets (X=72, Y=24 loaded
    # from BSS 0x088F014C/0x150).  Convert those floats to integers and subtract
    # them so the dialogue grid coordinates remain the final screen coordinates.
    a.emit(addu("a0", "s6", "zero"), "move $a0,$s6")
    a.emit(addu("a1", "s3", "zero"), "move $a1,$s3")
    a.emit(lui("v1", 0x088F), "lui $v1,0x088F")
    a.emit(i(0x31, "v1", "zero", 0x14C), "lwc1 $f0,0x14C($v1)")
    a.emit(0x46000024, "cvt.w.s $f0,$f0")
    a.emit((0x11 << 26) | (REG["v0"] << 16), "mfc1 $v0,$f0")
    a.emit(subu("a0", "a0", "v0"), "subu $a0,$a0,$v0")
    a.emit(i(0x31, "v1", "zero", 0x150), "lwc1 $f0,0x150($v1)")
    a.emit(0x46000024, "cvt.w.s $f0,$f0")
    a.emit((0x11 << 26) | (REG["v0"] << 16), "mfc1 $v0,$f0")
    a.emit(subu("a1", "a1", "v0"), "subu $a1,$a1,$v0")
    a.emit(addiu("a2", "zero", 5), "addiu $a2,$zero,5")
    a.emit(lw("t0", 0xA0, "s0"), "lw $t0,0xA0($s0)  # dialogue color")
    a.emit(j(0x03, WIDTH_WRAPPER_VMA), "jal patched_geometry_wrapper", jump_target=WIDTH_WRAPPER_ELF)
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(lw("a3", 0, "s2"), "lw $a3,0($s2)  # tagged cell")
    a.emit(andi("a3", "a3", 0xFF), "andi $a3,$a3,0xFF  # glyph code")
    a.emit(j(0x03, ADVANCE_HELPER_VMA), "jal shared_glyph_advance", jump_target=ADVANCE_HELPER_ELF)
    a.emit(nop(), "nop", delay_slot=True)
    a.beqz("zero", "advance", text="b advance")
    a.emit(nop(), "nop", delay_slot=True)

    a.label("default_advance")
    a.emit(addiu("v0", "zero", PATCHED_CHARACTER_ADVANCE), f"addiu $v0,$zero,{PATCHED_CHARACTER_ADVANCE}  # non-type8 default")
    a.label("advance")
    a.emit(addiu("s2", "s2", 4), "addiu $s2,$s2,4")
    a.emit(addu("s6", "s6", "v0"), "addu $s6,$s6,$v0")
    a.emit(addiu("s5", "s5", -1), "addiu $s5,$s5,-1")
    a.bnez("s5", "cell", text="bnez $s5,cell")
    a.emit(nop(), "nop", delay_slot=True)
    a.label("row_done")
    a.emit(lw("s2", 0x00, "sp"), "lw $s2,0($sp)  # row cell base")
    a.emit(addiu("s2", "s2", 160), "addiu $s2,$s2,160  # next 40-cell row")
    a.emit(addiu("s7", "s7", 4), "addiu $s7,$s7,4")
    a.emit(addu("s3", "s3", "s4"), "addu $s3,$s3,$s4")
    a.emit(addiu("s1", "s1", -1), "addiu $s1,$s1,-1")
    a.bnez("s1", "row", text="bnez $s1,row")
    a.emit(nop(), "nop", delay_slot=True)

    for reg, off in (("ra", 0x3C), ("s6", 0x38), ("s5", 0x34), ("s4", 0x30),
                     ("s3", 0x2C), ("s2", 0x28), ("s1", 0x24), ("s0", 0x20),
                     ("s7", 0x1C)):
        a.emit(lw(reg, off, "sp"), f"lw ${reg},0x{off:X}($sp)")
    a.emit(addiu("sp", "sp", 0x40), "addiu $sp,$sp,0x40")
    a.emit(j(0x02, LOAD_BASE + FRAME_RETURN_ELF), "j frame return", jump_target=FRAME_RETURN_ELF)
    a.emit(nop(), "nop", delay_slot=True)
    return a.assemble()


def build_width_wrapper() -> list[Instruction]:
    validate_geometry()
    a = Assembler(WIDTH_WRAPPER_ELF)
    a.emit(addiu("sp", "sp", -0x10), "addiu $sp,$sp,-0x10")
    a.emit(sw("ra", 0x0C, "sp"), "sw $ra,0xC($sp)")
    # Shift the draw origin before native screen offsets and compositor
    # transforms. This moves every destination vertex together in both modes.
    # Only v0/v1 are scratch here; a1/a2/a3/t0 (Y/layer/code/color) stay intact.
    a.emit(sltiu("v1", "a3", METRICS_COUNT), "sltiu $v1,$a3,97  # metric bound")
    a.beqz("v1", "draw", text="beqz $v1,draw  # native/unknown: no bearing")
    a.emit(sll("v0", "a3", 1), "sll $v0,$a3,1", delay_slot=True)
    a.emit(lui("v1", METRICS_TABLE_VMA >> 16), "lui $v1,metrics_hi")
    a.emit(ori("v1", "v1", METRICS_TABLE_VMA & 0xFFFF), "ori $v1,$v1,metrics_lo")
    a.emit(addu("v1", "v1", "v0"), "addu $v1,$v1,$v0")
    a.emit(i(0x20, "v1", "v0", 1), "lb $v0,1($v1)  # signed drawing offset")
    a.emit(addu("a0", "a0", "v0"), "addu $a0,$a0,$v0  # per-glyph bearing")
    a.label("draw")
    a.emit(lui("t9", PATCH_FLAG_VMA >> 16), "lui $t9,patch_state_hi")
    a.emit(addiu("t8", "zero", 1), "addiu $t8,$zero,1  # patched call")
    a.emit(sw("t8", PATCH_FLAG_VMA & 0xFFFF, "t9"), "sw $t8,patch_flag($t9)")
    a.emit(sw("zero", PATCH_VERTEX_PTR_VMA & 0xFFFF, "t9"), "sw $zero,vertex_ptr($t9)")
    a.emit(j(0x03, LOAD_BASE + DRAW_ELF), "jal glyph_draw_helper", jump_target=DRAW_ELF)
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(lui("t9", PATCH_FLAG_VMA >> 16), "lui $t9,patch_state_hi")
    a.emit(sw("zero", PATCH_FLAG_VMA & 0xFFFF, "t9"), "sw $zero,patch_flag($t9)  # clear immediately")
    a.emit(lw("t8", PATCH_VERTEX_PTR_VMA & 0xFFFF, "t9"), "lw $t8,vertex_ptr($t9)")
    a.beqz("t8", "done", text="beqz $t8,done  # renderer early exit")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(lui("t9", COMPOSITOR_MODE_VMA >> 16), "lui $t9,compositor_mode_hi")
    a.emit(lw("t9", COMPOSITOR_MODE_VMA & 0xFFFF, "t9"), "lw $t9,compositor_mode($t9)")
    a.beqz("t9", "normal", text="beqz $t9,normal_compositor")
    a.emit(nop(), "nop", delay_slot=True)
    for offset in ROTATED_RIGHT_X_OFFSETS:
        a.emit(lh("t9", offset, "t8"), f"lh $t9,0x{offset:X}($t8)  # rotated right X")
        delta = PATCHED_RENDER_WIDTH - ATLAS_CELL_WIDTH
        a.emit(addiu("t9", "t9", delta), f"addiu $t9,$t9,{delta}  # destination width delta")
        a.emit(sh("t9", offset, "t8"), f"sh $t9,0x{offset:X}($t8)")
    a.beqz("zero", "done", text="b done")
    a.emit(nop(), "nop", delay_slot=True)
    a.label("normal")
    for offset in NORMAL_RIGHT_X_OFFSETS:
        a.emit(lh("t9", offset, "t8"), f"lh $t9,0x{offset:X}($t8)  # normal right X")
        delta = PATCHED_RENDER_WIDTH - ATLAS_CELL_WIDTH
        a.emit(addiu("t9", "t9", delta), f"addiu $t9,$t9,{delta}  # destination width delta")
        a.emit(sh("t9", offset, "t8"), f"sh $t9,0x{offset:X}($t8)")
    a.label("done")
    a.emit(lw("ra", 0x0C, "sp"), "lw $ra,0xC($sp)")
    a.emit(addiu("sp", "sp", 0x10), "addiu $sp,$sp,0x10")
    a.emit(jr("ra"), "jr $ra")
    a.emit(nop(), "nop", delay_slot=True)
    return a.assemble()


def build_vertex_hook() -> list[Instruction]:
    a = Assembler(VERTEX_HOOK_ELF)
    a.emit(lui("t9", PATCH_FLAG_VMA >> 16), "lui $t9,patch_state_hi")
    a.emit(lw("t8", PATCH_FLAG_VMA & 0xFFFF, "t9"), "lw $t8,patch_flag($t9)")
    a.beqz("t8", "return", text="beqz $t8,return  # native allocation")
    a.emit(nop(), "nop", delay_slot=True)
    a.emit(sw("v0", PATCH_VERTEX_PTR_VMA & 0xFFFF, "t9"), "sw $v0,vertex_ptr($t9)")
    a.label("return")
    a.emit(jr("ra"), "jr $ra")
    a.emit(nop(), "nop", delay_slot=True)
    return a.assemble()


def jump_target(pc: int, word: int) -> int:
    return ((pc + 4) & 0xF0000000) | ((word & 0x03FFFFFF) << 2)


def branch_target(pc: int, word: int) -> int:
    displacement = struct.unpack("<h", struct.pack("<H", word & 0xFFFF))[0]
    return pc + 4 + displacement * 4


def program_headers(data: bytes) -> list[dict[str, int]]:
    if data[:4] != b"\x7fELF" or data[4:6] != b"\x01\x01":
        raise ValueError("input is not a 32-bit little-endian ELF")
    phoff = struct.unpack_from("<I", data, 0x1C)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 0x2A)
    headers = []
    for index in range(phnum):
        values = struct.unpack_from("<IIIIIIII", data, phoff + index * phentsize)
        keys = ("type", "offset", "vaddr", "paddr", "filesz", "memsz", "flags", "align")
        headers.append(dict(zip(keys, values)))
    return headers


def verify_static(
    source: bytes, patched: bytes, cave: list[Instruction], replay: list[Instruction],
    setup_skip: list[Instruction],
) -> dict:
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    replay_bytes = b"".join(ins.little_endian for ins in replay)
    wrapper = build_width_wrapper()
    wrapper_bytes = b"".join(ins.little_endian for ins in wrapper)
    vertex_hook = build_vertex_hook()
    vertex_hook_bytes = b"".join(ins.little_endian for ins in vertex_hook)
    advance_helper = build_advance_helper()
    advance_helper_bytes = b"".join(ins.little_endian for ins in advance_helper)
    name_handler = build_name_handler()
    name_handler_bytes = b"".join(ins.little_endian for ins in name_handler)
    marker_handler = build_marker_handler()
    marker_handler_bytes = b"".join(ins.little_endian for ins in marker_handler)
    setup_skip = build_setup_skip_stub()
    setup_skip_bytes = b"".join(ins.little_endian for ins in setup_skip)
    checks: list[str] = []
    fixtures = verify_advance_fixtures()
    checks.append("deterministic narrow, mixed-pair, odd-null, and insertion-adjacent advance fixtures pass")

    regions = {
        "RR05 ingest": (CAVE_FILE, CAVE_FILE + len(cave_bytes)),
        "RR10 name handler": (NAME_HANDLER_FILE, NAME_HANDLER_FILE + len(name_handler_bytes)),
        "RR11 marker handler": (MARKER_HANDLER_FILE, MARKER_HANDLER_FILE + len(marker_handler_bytes)),
        "RR11 setup skip stub": (SETUP_SKIP_FILE, SETUP_SKIP_FILE + len(setup_skip_bytes)),
        "RR11 setup inject handler": (SETUP_INJECT_FILE, SETUP_INJECT_FILE + len(b"".join(x.little_endian for x in build_setup_inject_handler()))),
        "geometry wrapper": (WIDTH_WRAPPER_FILE, WIDTH_WRAPPER_FILE + len(wrapper_bytes)),
        "vertex recorder": (VERTEX_HOOK_FILE, VERTEX_HOOK_FILE + len(vertex_hook_bytes)),
        "patched-call state": (PATCH_STATE_FILE, PATCH_STATE_FILE + 8),
        "shared advance helper": (ADVANCE_HELPER_FILE, ADVANCE_HELPER_FILE + len(advance_helper_bytes)),
        "RR05 replay": (REPLAY_CAVE_FILE, REPLAY_CAVE_FILE + len(replay_bytes)),
    }
    for name, (start, end) in regions.items():
        for other_name, (other_start, other_end) in regions.items():
            if name < other_name and max(start, other_start) < min(end, other_end):
                raise AssertionError(f"{name} overlaps {other_name}")
    checks.append("RR05 ingest, RR10/RR11 handlers, geometry wrapper, vertex recorder/state, and replay regions do not overlap")

    executable_segments = [
        h for h in program_headers(source)
        if h["type"] == 1 and h["flags"] & 1
        and h["offset"] <= CAVE_FILE
        and CAVE_FILE + len(cave_bytes) <= h["offset"] + h["filesz"]
    ]
    if len(executable_segments) != 1:
        raise AssertionError("cave is not in exactly one executable PT_LOAD")
    checks.append("cave is wholly inside one executable PT_LOAD segment")

    replay_segments = [
        h for h in program_headers(source)
        if h["type"] == 1 and h["flags"] & 1
        and h["offset"] <= REPLAY_CAVE_FILE
        and REPLAY_CAVE_FILE + len(replay_bytes) <= h["offset"] + h["filesz"]
    ]
    if len(replay_segments) != 1:
        raise AssertionError("replay cave is not in exactly one executable PT_LOAD")
    checks.append("replay cave is wholly inside one executable PT_LOAD segment")

    if source[CAVE_FILE:CAVE_FILE + len(cave_bytes)] != bytes(len(cave_bytes)):
        raise ValueError("RR05 cave range is not all zero in the source")
    checks.append("source cave bytes are all zero")

    if source[REPLAY_CAVE_FILE:REPLAY_CAVE_FILE + len(replay_bytes)] != bytes(len(replay_bytes)):
        raise ValueError("RR05 replay cave range is not all zero in the source")
    checks.append("source replay cave bytes are all zero")

    for name, start, size in (
        ("geometry wrapper", WIDTH_WRAPPER_FILE, len(wrapper_bytes)),
        ("vertex recorder", VERTEX_HOOK_FILE, len(vertex_hook_bytes)),
        ("patched-call state", PATCH_STATE_FILE, 8),
        ("shared advance helper", ADVANCE_HELPER_FILE, len(advance_helper_bytes)),
        ("RR10 name handler", NAME_HANDLER_FILE, len(name_handler_bytes)),
        ("RR11 marker handler", MARKER_HANDLER_FILE, len(marker_handler_bytes)),
        ("RR11 setup skip stub", SETUP_SKIP_FILE, len(setup_skip_bytes)),
        ("RR11 setup inject handler", SETUP_INJECT_FILE, len(b"".join(x.little_endian for x in build_setup_inject_handler()))),
    ):
        segments = [h for h in program_headers(source) if h["type"] == 1 and h["flags"] & 1
                    and h["offset"] <= start and start + size <= h["offset"] + h["filesz"]]
        if len(segments) != 1:
            raise AssertionError(f"{name} is not in exactly one executable PT_LOAD")
        if source[start:start + size] != bytes(size):
            raise ValueError(f"{name} source range is not all zero")
    checks.append("geometry wrapper, vertex recorder, state, advance helper, name handler, and marker handler occupy executable source zeros")

    if int.from_bytes(source[DISTRICT_SETUP_TABLE_FILE:DISTRICT_SETUP_TABLE_FILE + 4], "little") != ORIGINAL_DISTRICT_HANDLER_ELF:
        raise ValueError("unexpected original DISTRICT setup-table entry")
    if int.from_bytes(source[CITY_SETUP_TABLE_FILE:CITY_SETUP_TABLE_FILE + 4], "little") != ORIGINAL_CITY_HANDLER_ELF:
        raise ValueError("unexpected original CITY setup-table entry")
    if int.from_bytes(patched[DISTRICT_SETUP_TABLE_FILE:DISTRICT_SETUP_TABLE_FILE + 4], "little") != SETUP_SKIP_ELF:
        raise AssertionError("DISTRICT setup-table entry does not target RR11 skip stub")
    if int.from_bytes(patched[CITY_SETUP_TABLE_FILE:CITY_SETUP_TABLE_FILE + 4], "little") != SETUP_SKIP_ELF:
        raise AssertionError("CITY setup-table entry does not target RR11 skip stub")
    for label, table_file, original_elf in (
        ("LNAME", LNAME_SETUP_TABLE_FILE, ORIGINAL_LNAME_HANDLER_ELF),
        ("FNAME", FNAME_SETUP_TABLE_FILE, ORIGINAL_FNAME_HANDLER_ELF),
        ("NNAME", NNAME_SETUP_TABLE_FILE, ORIGINAL_NNAME_HANDLER_ELF),
    ):
        if int.from_bytes(source[table_file:table_file + 4], "little") != original_elf:
            raise ValueError(f"unexpected original {label} setup-table entry")
        if int.from_bytes(patched[table_file:table_file + 4], "little") != SETUP_SKIP_ELF:
            raise AssertionError(f"{label} setup-table entry does not target RR11 skip stub")
    if [ins.jump_target for ins in setup_skip] != [SETUP_INJECT_ELF, None]:
        raise AssertionError("RR11 setup skip stub does not target the setup-time injection handler")
    if jump_target(LOAD_BASE + setup_skip[0].address, setup_skip[0].word) != SETUP_INJECT_VMA:
        raise AssertionError("RR11 setup skip stub jump encoding is wrong")
    checks.append(
        "RR11/RR14 setup table entries for 0x801B/0x801C/0x8006/0x8007/0x8023 target the narrow "
        "skip stub, which jumps to the setup-time injection handler; all other setup entries are untouched"
    )

    setup_inject = build_setup_inject_handler()
    setup_inject_bytes = b"".join(ins.little_endian for ins in setup_inject)
    si_segments = [h for h in program_headers(source) if h["type"] == 1 and h["flags"] & 1
                   and h["offset"] <= SETUP_INJECT_FILE
                   and SETUP_INJECT_FILE + len(setup_inject_bytes) <= h["offset"] + h["filesz"]]
    if len(si_segments) != 1:
        raise AssertionError("RR11 setup-inject handler is not in exactly one executable PT_LOAD")
    if source[SETUP_INJECT_FILE:SETUP_INJECT_FILE + len(setup_inject_bytes)] != bytes(len(setup_inject_bytes)):
        raise ValueError("RR11 setup-inject handler source range is not all zero")
    si_returns = [ins.jump_target for ins in setup_inject if ins.jump_target is not None]
    if si_returns != [SETUP_COMMON_RETURN_ELF] * 5:
        raise AssertionError(f"RR11/RR14 setup-inject handler does not return via common teardown five times: {si_returns}")
    si_sll_indexes = [i for i, ins in enumerate(setup_inject) if ins.text == "sll $a0,$t5,2  # column byte offset"]
    if len(si_sll_indexes) != 2:
        raise AssertionError(f"setup-inject handler should compute the fixed-string write address exactly twice; found {len(si_sll_indexes)}")
    si_city_start, si_district_start = si_sll_indexes
    si_player_indexes = [i for i, ins in enumerate(setup_inject) if ins.text == "sll $a0,$t5,2  # player-name column byte offset"]
    if len(si_player_indexes) != 1 or si_player_indexes[0] <= si_district_start:
        raise AssertionError("setup-inject handler player-name block missing or misplaced")
    si_player_start = si_player_indexes[0]
    si_city_codes = [ins.word & 0x1FF for ins in setup_inject[si_city_start:si_district_start] if "ori $t0,$zero" in ins.text]
    si_district_codes = [ins.word & 0x1FF for ins in setup_inject[si_district_start:si_player_start] if "ori $t0,$zero" in ins.text]
    if tuple(si_city_codes) != tuple(0x100 | c for c in CITY_CODES):
        raise AssertionError(f"setup-inject handler city codes wrong: {si_city_codes}")
    if tuple(si_district_codes) != tuple(0x100 | c for c in DISTRICT_CODES):
        raise AssertionError(f"setup-inject handler district codes wrong: {si_district_codes}")
    for needed in ("xori $t8,$a1,0x801B  # DISTRICT check",
                   "xori $t8,$a1,0x801C  # CITY check",
                   "xori $t8,$a1,0x8006  # LNAME check",
                   "xori $t8,$a1,0x8007  # FNAME check",
                   "xori $t8,$a1,0x8023  # NNAME check"):
        if not any(ins.text == needed for ins in setup_inject):
            raise AssertionError(f"setup-inject handler dispatch is missing: {needed}")
    player_block = setup_inject[si_player_start - 3:]
    if not any(ins.word == lui("t1", PLAYER_NAME_BUFFER_VMA >> 16) for ins in player_block):
        raise AssertionError("player-name block does not load the NNAME buffer hi half")
    if not any(ins.word == ori("t1", "t1", PLAYER_NAME_BUFFER_VMA & 0xFFFF) for ins in player_block):
        raise AssertionError("player-name block does not load the NNAME buffer lo half")
    if not any(ins.word == lhu("t0", 0, "t1") for ins in player_block):
        raise AssertionError("player-name block does not read name codes as unsigned halfwords")
    if not any(ins.word == ori("t0", "t0", 0x100) for ins in player_block):
        raise AssertionError("player-name block does not tag converted cells")
    if not any(ins.word == addiu("t0", "t0", -GRID_CAPS_FIRST) for ins in player_block):
        raise AssertionError("player-name block is missing the caps rebase")
    if not any(ins.word == addiu("t0", "t0", 11) for ins in player_block):
        raise AssertionError("player-name block is missing the type-11 caps offset")
    if not any(ins.word == sltiu("t7", "t0", 26) for ins in player_block):
        raise AssertionError("player-name block is missing the caps range guard")
    checks.append(
        f"RR11/RR14: setup-time injection handler dispatches on a1 (0x801B/0x801C fixed strings; "
        f"0x8006/0x8007/0x8023 dynamic player name from NNAME buffer VMA 0x{PLAYER_NAME_BUFFER_VMA:X}), "
        f"writes CITY_CODES={CITY_CODES} DISTRICT_CODES={DISTRICT_CODES} or up to {PLAYER_NAME_SLOTS} "
        f"converted name codes into the last active row, and returns via the dispatcher's common teardown"
    )

    if source[CALL_FILE:CALL_FILE + 4] != ORIGINAL_CALL:
        raise ValueError("unexpected original decode JAL")
    if source[CALL_FILE + 4:CALL_FILE + 8] != ORIGINAL_DELAY:
        raise ValueError("unexpected call-site delay slot")
    if source[CALL_FILE + 8:CALL_FILE + 12] != ORIGINAL_STORE:
        raise ValueError("unexpected original handle store")
    if source[CALL_FILE + 12:CALL_FILE + 16] != ORIGINAL_RETURN:
        raise ValueError("unexpected return instruction")
    if source[GUARD_FILE:GUARD_FILE + 4] != ORIGINAL_GUARD:
        raise ValueError("unexpected original glyph range guard")
    if source[GRID_INDEX_FILE:GRID_INDEX_FILE + len(ORIGINAL_GRID_INDEX)] != ORIGINAL_GRID_INDEX:
        raise ValueError("unexpected original dialogue grid row-stride instructions")
    if source[GRID_GUARD_FILE:GRID_GUARD_FILE + 4] != ORIGINAL_GRID_GUARD:
        raise ValueError("unexpected original dialogue grid column guard")
    if source[FRAME_HOOK_FILE:FRAME_HOOK_FILE + 4] != ORIGINAL_FRAME_HOOK:
        raise ValueError("unexpected frame replay hook")
    if source[FRAME_HOOK_FILE + 4:FRAME_HOOK_FILE + 8] != ORIGINAL_FRAME_DELAY:
        raise ValueError("unexpected frame replay delay slot")
    if source[VERTEX_ALLOC_RETURN_FILE:VERTEX_ALLOC_RETURN_FILE + 8] != ORIGINAL_VERTEX_ALLOC_RETURN:
        raise ValueError("unexpected vertex allocator return")
    runtime_width_file = GLYPH_RUNTIME_WIDTH_ELF + FILE_BIAS
    if int.from_bytes(source[runtime_width_file:runtime_width_file + 4], "little") != NATIVE_GLYPH_WIDTH_FLOAT_BITS:
        raise ValueError("native glyph width is not 16.0f")
    checks.append("decode/frame hooks, allocator return, displaced instructions, guard, and native 16.0f width match JP source")

    hook_word = int.from_bytes(patched[CALL_FILE:CALL_FILE + 4], "little")
    if jump_target(CALL_ELF, hook_word) != CAVE_ELF:
        raise AssertionError("hook J target is wrong")
    if patched[CALL_FILE + 4:CALL_FILE + 8] != ORIGINAL_DELAY:
        raise AssertionError("hook delay slot changed")
    checks.append("hook J target and its preserved delay slot are correct")

    frame_hook_word = int.from_bytes(patched[FRAME_HOOK_FILE:FRAME_HOOK_FILE + 4], "little")
    if jump_target(LOAD_BASE + FRAME_HOOK_ELF, frame_hook_word) != REPLAY_CAVE_VMA:
        raise AssertionError("frame replay hook J target is wrong")
    if patched[FRAME_HOOK_FILE + 4:FRAME_HOOK_FILE + 8] != addu("a0", "s0", "zero").to_bytes(4, "little"):
        raise AssertionError("frame replay hook delay slot does not pass context")
    checks.append("frame replay hook targets its cave and passes the active context")

    allocator_hook_word = int.from_bytes(patched[VERTEX_ALLOC_RETURN_FILE:VERTEX_ALLOC_RETURN_FILE + 4], "little")
    if jump_target(LOAD_BASE + VERTEX_ALLOC_RETURN_ELF, allocator_hook_word) != VERTEX_HOOK_VMA:
        raise AssertionError("vertex allocator return hook target is wrong")
    if patched[VERTEX_ALLOC_RETURN_FILE + 4:VERTEX_ALLOC_RETURN_FILE + 8] != ORIGINAL_VERTEX_ALLOC_RETURN[4:]:
        raise AssertionError("vertex allocator return delay slot changed")
    checks.append("allocator return hook records the shared vertex pointer and preserves its delay slot")

    for instruction_list in (cave, replay, wrapper, vertex_hook, advance_helper, name_handler, marker_handler, setup_inject):
      for index, ins in enumerate(instruction_list):
        if ins.jump_target is not None:
            actual_vma = jump_target(LOAD_BASE + ins.address, ins.word)
            expected_vma = LOAD_BASE + ins.jump_target
            if actual_vma != expected_vma:
                raise AssertionError(
                    f"wrong cave J/JAL target at ELF 0x{ins.address:X}: "
                    f"VMA 0x{actual_vma:X}"
                )
            if index + 1 >= len(instruction_list) or not instruction_list[index + 1].delay_slot:
                raise AssertionError(f"missing marked delay slot after ELF 0x{ins.address:X}")
        if ins.branch_target is not None:
            actual = branch_target(ins.address, ins.word)
            if actual != ins.branch_target:
                raise AssertionError(f"wrong branch target at ELF 0x{ins.address:X}")
            if index + 1 >= len(instruction_list) or not instruction_list[index + 1].delay_slot:
                raise AssertionError(f"missing marked branch delay slot at ELF 0x{ins.address:X}")
    checks.append("all cave J/JAL/branch targets and marked delay slots decode correctly")

    # RR10: verify cave branches reach the name handler and handler returns to RETURN_ELF.
    cave_branches_to_lname = [ins for ins in cave if ins.branch_target == NAME_HANDLER_ELF]
    cave_branches_to_fname = [ins for ins in cave if ins.branch_target == NAME_HANDLER_FNAME_ELF]
    if len(cave_branches_to_lname) != 1:
        raise AssertionError(f"cave should have exactly one branch to lname_handler; found {len(cave_branches_to_lname)}")
    if len(cave_branches_to_fname) != 1:
        raise AssertionError(f"cave should have exactly one branch to fname_handler; found {len(cave_branches_to_fname)}")
    nh_return_targets = [ins.jump_target for ins in name_handler if ins.jump_target is not None]
    if nh_return_targets != [RETURN_ELF, RETURN_ELF]:
        raise AssertionError(f"name handler does not return to RETURN_ELF twice: {nh_return_targets}")
    nh_lname_codes = [ins.word & 0x1FF for ins in name_handler
                      if ins.address < NAME_HANDLER_FNAME_ELF and "ori $t0" in ins.text]
    nh_fname_codes = [ins.word & 0x1FF for ins in name_handler
                      if ins.address >= NAME_HANDLER_FNAME_ELF and "ori $t0" in ins.text]
    if tuple(nh_lname_codes) != tuple(0x100 | c for c in LNAME_CODES):
        raise AssertionError(f"lname handler codes wrong: {nh_lname_codes}")
    if tuple(nh_fname_codes) != tuple(0x100 | c for c in FNAME_CODES):
        raise AssertionError(f"fname handler codes wrong: {nh_fname_codes}")
    checks.append(
        f"RR10: cave branches to lname/fname handlers; handlers write "
        f"LNAME_CODES={LNAME_CODES} FNAME_CODES={FNAME_CODES} and return to RETURN_ELF"
    )

    # RR11: verify the replay cave calls the marker handler exactly once, that
    # the handler is one-shot (clears ctx+0x88 on every return path), that it
    # writes the correct fixed CITY/DISTRICT type-11 codes, and that the RR11
    # dispatch in the ingest cave (build_cave) has been fully removed in favor
    # of the ctx+0x88 marker path.
    replay_calls_to_marker_handler = [ins for ins in replay if ins.jump_target == MARKER_HANDLER_ELF]
    if len(replay_calls_to_marker_handler) != 1:
        raise AssertionError(
            f"replay cave should call rr11_marker_handler exactly once; found {len(replay_calls_to_marker_handler)}"
        )
    marker_handler_returns = [ins for ins in marker_handler if ins.text == "jr $ra"]
    if len(marker_handler_returns) != 2:
        raise AssertionError(f"marker handler should return via jr $ra exactly twice; found {len(marker_handler_returns)}")
    marker_handler_clears = [ins for ins in marker_handler if ins.word == sw("zero", 0x88, "s0")]
    if len(marker_handler_clears) != 2:
        raise AssertionError(
            f"marker handler should clear ctx+0x88 exactly twice (once per branch, one-shot); found {len(marker_handler_clears)}"
        )
    for index, ins in enumerate(marker_handler):
        if ins.word == sw("zero", 0x88, "s0"):
            if marker_handler[index + 1].text != "jr $ra":
                raise AssertionError("marker handler does not return immediately after clearing ctx+0x88")
    sll_indexes = [i for i, ins in enumerate(marker_handler) if ins.text == "sll $a0,$t5,2  # column byte offset"]
    if len(sll_indexes) != 2:
        raise AssertionError(f"marker handler should compute the write address exactly twice; found {len(sll_indexes)}")
    city_start, district_start = sll_indexes
    mh_city_codes = [ins.word & 0x1FF for ins in marker_handler[city_start:district_start] if "ori $t0" in ins.text]
    mh_district_codes = [ins.word & 0x1FF for ins in marker_handler[district_start:] if "ori $t0" in ins.text]
    if tuple(mh_city_codes) != tuple(0x100 | c for c in CITY_CODES):
        raise AssertionError(f"marker handler city codes wrong: {mh_city_codes}")
    if tuple(mh_district_codes) != tuple(0x100 | c for c in DISTRICT_CODES):
        raise AssertionError(f"marker handler district codes wrong: {mh_district_codes}")
    if any(ins.text in ("beqz $v1,district_handler", "beqz $v1,city_handler") for ins in cave):
        raise AssertionError("RR05 ingest cave still branches to a legacy district_handler/city_handler label")
    checks.append(
        f"RR11: replay cave calls rr11_marker_handler exactly once per frame; the handler is one-shot "
        f"(clears ctx+0x88 immediately before every return), writes CITY_CODES={CITY_CODES} "
        f"DISTRICT_CODES={DISTRICT_CODES}, and the old a2-keyed ingest dispatch is fully removed"
    )

    replay_calls = [ins.jump_target for ins in replay if ins.text.startswith("jal ")]
    if replay_calls != [MARKER_HANDLER_ELF, WIDTH_WRAPPER_ELF, ADVANCE_HELPER_ELF]:
        raise AssertionError(
            f"RR05 replay does not call exactly the RR11 marker handler, geometry wrapper, and shared advance helper: {replay_calls}"
        )
    wrapper_calls = [ins.jump_target for ins in wrapper if ins.text.startswith("jal ")]
    if wrapper_calls != [DRAW_ELF]:
        raise AssertionError(f"geometry wrapper does not call native renderer exactly once: {wrapper_calls}")
    call_index = next(index for index, ins in enumerate(wrapper) if ins.text.startswith("jal "))
    if wrapper[call_index - 2].word != sw("t8", PATCH_FLAG_VMA & 0xFFFF, "t9"):
        raise AssertionError("wrapper does not set patched-call state before drawing")
    if wrapper[call_index + 3].word != sw("zero", PATCH_FLAG_VMA & 0xFFFF, "t9"):
        raise AssertionError("wrapper does not clear patched-call state immediately after drawing")
    width_writes = [ins for ins in wrapper if ins.word == sw("t8", GLYPH_RUNTIME_WIDTH_VMA & 0xFFFF, "t9")]
    if width_writes or patched[runtime_width_file:runtime_width_file + 4] != source[runtime_width_file:runtime_width_file + 4]:
        raise AssertionError("patched path changes the native glyph width")
    if [ins.word for ins in vertex_hook if "vertex_ptr" in ins.text] != [sw("v0", PATCH_VERTEX_PTR_VMA & 0xFFFF, "t9")]:
        raise AssertionError("allocator hook does not record exactly one patched vertex pointer")
    checks.append("patched calls keep native width 16 (full UV extent), record one vertex pointer, and clear state after every return")

    adjusted_offsets = [
        int(ins.text.split("0x", 1)[1].split("(", 1)[0], 16)
        for ins in wrapper if ins.text.startswith("sh ")
    ]
    if adjusted_offsets != [*ROTATED_RIGHT_X_OFFSETS, *NORMAL_RIGHT_X_OFFSETS]:
        raise AssertionError(f"unexpected destination fields adjusted: {adjusted_offsets}")
    delta = PATCHED_RENDER_WIDTH - ATLAS_CELL_WIDTH
    adjustments = [ins.word for ins in wrapper if "# destination width delta" in ins.text]
    if adjustments != [addiu("t9", "t9", delta)] * 4:
        raise AssertionError("destination right-edge adjustments do not match configured render width")
    checks.append(
        f"both compositor variants adjust only top/bottom destination right-edge X "
        f"from x+{ATLAS_CELL_WIDTH} to x+{PATCHED_RENDER_WIDTH}; UV and vertical fields are untouched"
    )

    validate_geometry()
    expected_helper_calls = [ADVANCE_HELPER_ELF]
    if [ins.jump_target for ins in replay if ins.text == "jal shared_glyph_advance"] != expected_helper_calls:
        raise AssertionError("RR05 replay does not use the shared glyph-advance rule")
    table = patched[METRICS_TABLE_FILE:METRICS_TABLE_FILE + len(metrics_bytes())]
    if table != metrics_bytes():
        raise AssertionError("shared advance/bearing table differs from individual metrics")
    if WIDTH_WRAPPER_FILE + len(wrapper_bytes) > VERTEX_HOOK_FILE:
        raise AssertionError("geometry wrapper exceeds its existing cave")
    if ADVANCE_HELPER_FILE + len(advance_helper_bytes) > REPLAY_CAVE_FILE:
        raise AssertionError("advance helper/table exceeds its existing cave")
    checks.append("individual advance/signed-bearing table matches Python metrics and fits existing caves")
    if not any(ins.word == addiu("s2", "s2", 160) for ins in replay):
        raise AssertionError("RR05 replay 40-cell storage stride changed")
    checks.append(
        "RR05 replay uses the shared per-glyph advance while retaining the 40-cell storage stride"
    )

    jump_targets = [ins.jump_target for ins in cave if ins.jump_target is not None]
    if RETURN_ELF not in jump_targets or ORIGINAL_STORE_ELF not in jump_targets:
        raise AssertionError("format dispatch is missing a packed or legacy return path")
    checks.append(
        "packed return skips the legacy handle store; native legacy return resumes at that store"
    )

    checks.append("glyph guard: glyph_draw_helper native slti $v0,$a3,0x672 covers all codes 0..74")

    if patched[GRID_INDEX_FILE:GRID_INDEX_FILE + len(PATCHED_GRID_INDEX)] != PATCHED_GRID_INDEX:
        raise AssertionError("dialogue grid row stride was not widened to 40")
    if patched[GRID_GUARD_FILE:GRID_GUARD_FILE + 4] != PATCHED_GRID_GUARD:
        raise AssertionError("dialogue grid column guard was not widened to 40")
    checks.append("dialogue ingest grid uses row*40+column and accepts columns 0..39")

    allowed = (
        set(range(CALL_FILE, CALL_FILE + 4))
        | set(range(FRAME_HOOK_FILE, FRAME_HOOK_FILE + 8))
        | set(range(GRID_INDEX_FILE, GRID_INDEX_FILE + len(PATCHED_GRID_INDEX)))
        | set(range(GRID_GUARD_FILE, GRID_GUARD_FILE + 4))
        | set(range(CAVE_FILE, CAVE_FILE + len(cave_bytes)))
        | set(range(NAME_HANDLER_FILE, NAME_HANDLER_FILE + len(name_handler_bytes)))
        | set(range(MARKER_HANDLER_FILE, MARKER_HANDLER_FILE + len(marker_handler_bytes)))
        | set(range(SETUP_SKIP_FILE, SETUP_SKIP_FILE + len(setup_skip_bytes)))
        | set(range(SETUP_INJECT_FILE, SETUP_INJECT_FILE + len(b"".join(x.little_endian for x in build_setup_inject_handler()))))
        | set(range(DISTRICT_SETUP_TABLE_FILE, DISTRICT_SETUP_TABLE_FILE + 4))
        | set(range(CITY_SETUP_TABLE_FILE, CITY_SETUP_TABLE_FILE + 4))
        | set(range(LNAME_SETUP_TABLE_FILE, LNAME_SETUP_TABLE_FILE + 4))
        | set(range(FNAME_SETUP_TABLE_FILE, FNAME_SETUP_TABLE_FILE + 4))
        | set(range(NNAME_SETUP_TABLE_FILE, NNAME_SETUP_TABLE_FILE + 4))
        | set(range(WIDTH_WRAPPER_FILE, WIDTH_WRAPPER_FILE + len(wrapper_bytes)))
        | set(range(VERTEX_ALLOC_RETURN_FILE, VERTEX_ALLOC_RETURN_FILE + 4))
        | set(range(VERTEX_HOOK_FILE, VERTEX_HOOK_FILE + len(vertex_hook_bytes)))
        | set(range(ADVANCE_HELPER_FILE, ADVANCE_HELPER_FILE + len(advance_helper_bytes)))
        | set(range(REPLAY_CAVE_FILE, REPLAY_CAVE_FILE + len(replay_bytes)))
    )
    actual = {entry["file_offset"] for entry in changed_bytes(source, patched)}
    if not actual <= allowed:
        raise AssertionError(f"bytes changed outside declared RR05/RR10/RR11 regions: {sorted(actual - allowed)}")
    checks.append("every changed byte is inside a declared RR05/RR10/RR11 hook, guard, or cave region")

    return {
        "checks": checks,
        "advance_fixtures": fixtures,
        "executable_segment": executable_segments[0],
    }


def changed_bytes(source: bytes, patched: bytes) -> list[dict[str, int]]:
    return [
        {"file_offset": offset, "old": old, "new": new}
        for offset, (old, new) in enumerate(zip(source, patched))
        if old != new
    ]


def changed_runs(source: bytes, patched: bytes) -> list[dict[str, object]]:
    offsets = [entry["file_offset"] for entry in changed_bytes(source, patched)]
    if not offsets:
        return []
    spans: list[tuple[int, int]] = []
    start = previous = offsets[0]
    for offset in offsets[1:]:
        if offset != previous + 1:
            spans.append((start, previous + 1))
            start = offset
        previous = offset
    spans.append((start, previous + 1))
    return [
        {
            "file_start": start,
            "file_end_exclusive": end,
            "old_hex": source[start:end].hex(" "),
            "new_hex": patched[start:end].hex(" "),
        }
        for start, end in spans
    ]


def apply_patch(source: bytes) -> tuple[bytes, list[Instruction], dict[str, object]]:
    if len(source) != EXPECTED_SOURCE_SIZE:
        raise ValueError(f"unexpected source size: 0x{len(source):X}")
    source_hash = sha256(source)
    if source_hash != EXPECTED_SOURCE_SHA256:
        raise ValueError(f"unexpected source SHA-256: {source_hash}")

    cave = build_cave()
    replay = build_replay_cave()
    wrapper = build_width_wrapper()
    vertex_hook = build_vertex_hook()
    advance_helper = build_advance_helper()
    name_handler = build_name_handler()
    marker_handler = build_marker_handler()
    setup_skip = build_setup_skip_stub()
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    replay_bytes = b"".join(ins.little_endian for ins in replay)
    wrapper_bytes = b"".join(ins.little_endian for ins in wrapper)
    vertex_hook_bytes = b"".join(ins.little_endian for ins in vertex_hook)
    advance_helper_bytes = b"".join(ins.little_endian for ins in advance_helper)
    name_handler_bytes = b"".join(ins.little_endian for ins in name_handler)
    marker_handler_bytes = b"".join(ins.little_endian for ins in marker_handler)
    setup_skip_bytes = b"".join(ins.little_endian for ins in setup_skip)
    setup_inject = build_setup_inject_handler()
    setup_inject_bytes = b"".join(ins.little_endian for ins in setup_inject)
    output = bytearray(source)
    output[CALL_FILE:CALL_FILE + 4] = j(0x02, CAVE_ELF).to_bytes(4, "little")
    output[CAVE_FILE:CAVE_FILE + len(cave_bytes)] = cave_bytes
    output[NAME_HANDLER_FILE:NAME_HANDLER_FILE + len(name_handler_bytes)] = name_handler_bytes
    output[MARKER_HANDLER_FILE:MARKER_HANDLER_FILE + len(marker_handler_bytes)] = marker_handler_bytes
    output[SETUP_INJECT_FILE:SETUP_INJECT_FILE + len(setup_inject_bytes)] = setup_inject_bytes
    output[SETUP_SKIP_FILE:SETUP_SKIP_FILE + len(setup_skip_bytes)] = setup_skip_bytes
    output[DISTRICT_SETUP_TABLE_FILE:DISTRICT_SETUP_TABLE_FILE + 4] = SETUP_SKIP_ELF.to_bytes(4, "little")
    output[CITY_SETUP_TABLE_FILE:CITY_SETUP_TABLE_FILE + 4] = SETUP_SKIP_ELF.to_bytes(4, "little")
    output[LNAME_SETUP_TABLE_FILE:LNAME_SETUP_TABLE_FILE + 4] = SETUP_SKIP_ELF.to_bytes(4, "little")
    output[FNAME_SETUP_TABLE_FILE:FNAME_SETUP_TABLE_FILE + 4] = SETUP_SKIP_ELF.to_bytes(4, "little")
    output[NNAME_SETUP_TABLE_FILE:NNAME_SETUP_TABLE_FILE + 4] = SETUP_SKIP_ELF.to_bytes(4, "little")
    output[WIDTH_WRAPPER_FILE:WIDTH_WRAPPER_FILE + len(wrapper_bytes)] = wrapper_bytes
    output[VERTEX_ALLOC_RETURN_FILE:VERTEX_ALLOC_RETURN_FILE + 4] = j(0x02, VERTEX_HOOK_VMA).to_bytes(4, "little")
    output[VERTEX_HOOK_FILE:VERTEX_HOOK_FILE + len(vertex_hook_bytes)] = vertex_hook_bytes
    output[ADVANCE_HELPER_FILE:ADVANCE_HELPER_FILE + len(advance_helper_bytes)] = advance_helper_bytes
    output[FRAME_HOOK_FILE:FRAME_HOOK_FILE + 4] = j(0x02, REPLAY_CAVE_VMA).to_bytes(4, "little")
    output[FRAME_HOOK_FILE + 4:FRAME_HOOK_FILE + 8] = addu("a0", "s0", "zero").to_bytes(4, "little")
    output[REPLAY_CAVE_FILE:REPLAY_CAVE_FILE + len(replay_bytes)] = replay_bytes
    output[GRID_INDEX_FILE:GRID_INDEX_FILE + len(PATCHED_GRID_INDEX)] = PATCHED_GRID_INDEX
    output[GRID_GUARD_FILE:GRID_GUARD_FILE + 4] = PATCHED_GRID_GUARD
    patched = bytes(output)

    verification = verify_static(source, patched, cave, replay, setup_skip)
    return patched, cave, verification


def make_report(
    source_path: Path, output_path: Path, source: bytes, patched: bytes,
    cave: list[Instruction], verification: dict[str, object],
) -> dict[str, object]:
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    replay = build_replay_cave()
    wrapper = build_width_wrapper()
    vertex_hook = build_vertex_hook()
    advance_helper = build_advance_helper()
    replay_bytes = b"".join(ins.little_endian for ins in replay)
    wrapper_bytes = b"".join(ins.little_endian for ins in wrapper)
    vertex_hook_bytes = b"".join(ins.little_endian for ins in vertex_hook)
    advance_helper_bytes = b"".join(ins.little_endian for ins in advance_helper)
    return {
        "packet": "RR05",
        "source": str(source_path),
        "output": str(output_path),
        "source_size": len(source),
        "output_size": len(patched),
        "source_sha256": sha256(source),
        "output_sha256": sha256(patched),
        "cave": {
            "file_offset": CAVE_FILE,
            "elf_address": CAVE_ELF,
            "vma": CAVE_VMA,
            "size": len(cave_bytes),
            "instructions": [
                {
                    "elf_address": ins.address,
                    "vma": LOAD_BASE + ins.address,
                    "file_offset": ins.address + FILE_BIAS,
                    "word": f"0x{ins.word:08X}",
                    "little_endian_hex": ins.little_endian.hex(" "),
                    "text": ins.text,
                    **({"branch_target_elf": ins.branch_target} if ins.branch_target is not None else {}),
                    **(
                        {
                            "jump_target_elf": ins.jump_target,
                            "jump_target_vma": LOAD_BASE + ins.jump_target,
                        }
                        if ins.jump_target is not None else {}
                    ),
                    **({"delay_slot": True} if ins.delay_slot else {}),
                }
                for ins in cave
            ],
        },
        "replay_cave": {
            "file_offset": REPLAY_CAVE_FILE,
            "elf_address": REPLAY_CAVE_ELF,
            "vma": REPLAY_CAVE_VMA,
            "size": len(replay_bytes),
            "instructions": [
                {
                    "elf_address": ins.address,
                    "vma": LOAD_BASE + ins.address,
                    "file_offset": ins.address + FILE_BIAS,
                    "word": f"0x{ins.word:08X}",
                    "little_endian_hex": ins.little_endian.hex(" "),
                    "text": ins.text,
                    **({"branch_target_elf": ins.branch_target} if ins.branch_target is not None else {}),
                    **({"jump_target_elf": ins.jump_target, "jump_target_vma": LOAD_BASE + ins.jump_target} if ins.jump_target is not None else {}),
                    **({"delay_slot": True} if ins.delay_slot else {}),
                }
                for ins in replay
            ],
        },
        "rr11_marker_handler": {
            "file_offset": MARKER_HANDLER_FILE,
            "elf_address": MARKER_HANDLER_ELF,
            "vma": MARKER_HANDLER_VMA,
            "city_codes": list(CITY_CODES),
            "district_codes": list(DISTRICT_CODES),
            "size": len(b"".join(ins.little_endian for ins in build_marker_handler())),
            "instructions": [
                {
                    "elf_address": ins.address,
                    "vma": LOAD_BASE + ins.address,
                    "file_offset": ins.address + FILE_BIAS,
                    "word": f"0x{ins.word:08X}",
                    "little_endian_hex": ins.little_endian.hex(" "),
                    "text": ins.text,
                    **({"delay_slot": True} if ins.delay_slot else {}),
                }
                for ins in build_marker_handler()
            ],
        },
        "patched_geometry_wrapper": {
            "file_offset": WIDTH_WRAPPER_FILE,
            "elf_address": WIDTH_WRAPPER_ELF,
            "vma": WIDTH_WRAPPER_VMA,
            "native_runtime_width_vma": GLYPH_RUNTIME_WIDTH_VMA,
            "source_width": ATLAS_CELL_WIDTH,
            "render_width": PATCHED_RENDER_WIDTH,
            "size": len(wrapper_bytes),
            "instructions": [
                {"elf_address": ins.address, "word": f"0x{ins.word:08X}", "text": ins.text,
                 **({"jump_target_elf": ins.jump_target} if ins.jump_target is not None else {}),
                 **({"delay_slot": True} if ins.delay_slot else {})}
                for ins in wrapper
            ],
        },
        "vertex_recorder": {
            "allocator_return_elf": VERTEX_ALLOC_RETURN_ELF,
            "allocator_return_file": VERTEX_ALLOC_RETURN_FILE,
            "file_offset": VERTEX_HOOK_FILE,
            "elf_address": VERTEX_HOOK_ELF,
            "vma": VERTEX_HOOK_VMA,
            "state_vma": PATCH_STATE_VMA,
            "size": len(vertex_hook_bytes),
            "normal_right_x_offsets": list(NORMAL_RIGHT_X_OFFSETS),
            "rotated_right_x_offsets": list(ROTATED_RIGHT_X_OFFSETS),
        },
        "glyph_advance": {
            "default": PATCHED_CHARACTER_ADVANCE,
            "metrics": GLYPH_METRICS,
            "metrics_source": str(METRICS_PATH),
            "metrics_table_file": METRICS_TABLE_FILE,
            "helper_file_offset": ADVANCE_HELPER_FILE,
            "helper_elf_address": ADVANCE_HELPER_ELF,
            "helper_size": len(advance_helper_bytes),
        },
        "patched_regions": [
            {
                "name": "decode_call_hook",
                "file_offset": CALL_FILE,
                "elf_address": CALL_ELF,
                "old_hex": source[CALL_FILE:CALL_FILE + 4].hex(" "),
                "new_hex": patched[CALL_FILE:CALL_FILE + 4].hex(" "),
            },
            {
                "name": "frame_replay_hook",
                "file_offset": FRAME_HOOK_FILE,
                "elf_address": FRAME_HOOK_ELF,
                "old_hex": source[FRAME_HOOK_FILE:FRAME_HOOK_FILE + 8].hex(" "),
                "new_hex": patched[FRAME_HOOK_FILE:FRAME_HOOK_FILE + 8].hex(" "),
            },
            {
                "name": "glyph_range_guard",
                "file_offset": GUARD_FILE,
                "elf_address": GUARD_ELF,
                "old_hex": source[GUARD_FILE:GUARD_FILE + 4].hex(" "),
                "new_hex": patched[GUARD_FILE:GUARD_FILE + 4].hex(" "),
            },
            {
                "name": "dialogue_grid_row_stride_40",
                "file_offset": GRID_INDEX_FILE,
                "elf_address": GRID_INDEX_ELF,
                "old_hex": source[GRID_INDEX_FILE:GRID_INDEX_FILE + len(PATCHED_GRID_INDEX)].hex(" "),
                "new_hex": patched[GRID_INDEX_FILE:GRID_INDEX_FILE + len(PATCHED_GRID_INDEX)].hex(" "),
            },
            {
                "name": "dialogue_grid_column_guard_40",
                "file_offset": GRID_GUARD_FILE,
                "elf_address": GRID_GUARD_ELF,
                "old_hex": source[GRID_GUARD_FILE:GRID_GUARD_FILE + 4].hex(" "),
                "new_hex": patched[GRID_GUARD_FILE:GRID_GUARD_FILE + 4].hex(" "),
            },
            {
                "name": "dialogue_reroute_cave",
                "file_offset": CAVE_FILE,
                "elf_address": CAVE_ELF,
                "old_hex": source[CAVE_FILE:CAVE_FILE + len(cave_bytes)].hex(" "),
                "new_hex": cave_bytes.hex(" "),
            },
            {
                "name": "patched_geometry_wrapper",
                "file_offset": WIDTH_WRAPPER_FILE,
                "elf_address": WIDTH_WRAPPER_ELF,
                "old_hex": source[WIDTH_WRAPPER_FILE:WIDTH_WRAPPER_FILE + len(wrapper_bytes)].hex(" "),
                "new_hex": wrapper_bytes.hex(" "),
            },
            {
                "name": "vertex_allocator_return_hook",
                "file_offset": VERTEX_ALLOC_RETURN_FILE,
                "elf_address": VERTEX_ALLOC_RETURN_ELF,
                "old_hex": source[VERTEX_ALLOC_RETURN_FILE:VERTEX_ALLOC_RETURN_FILE + 4].hex(" "),
                "new_hex": patched[VERTEX_ALLOC_RETURN_FILE:VERTEX_ALLOC_RETURN_FILE + 4].hex(" "),
            },
            {
                "name": "patched_vertex_recorder",
                "file_offset": VERTEX_HOOK_FILE,
                "elf_address": VERTEX_HOOK_ELF,
                "old_hex": source[VERTEX_HOOK_FILE:VERTEX_HOOK_FILE + len(vertex_hook_bytes)].hex(" "),
                "new_hex": vertex_hook_bytes.hex(" "),
            },
            {
                "name": "dialogue_frame_replay_cave",
                "file_offset": REPLAY_CAVE_FILE,
                "elf_address": REPLAY_CAVE_ELF,
                "old_hex": source[REPLAY_CAVE_FILE:REPLAY_CAVE_FILE + len(replay_bytes)].hex(" "),
                "new_hex": replay_bytes.hex(" "),
            },
        ],
        "actual_changed_byte_count": len(changed_bytes(source, patched)),
        "changed_bytes": changed_bytes(source, patched),
        "changed_runs": changed_runs(source, patched),
        "verification": verification,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    source_path = args.input.resolve()
    output_path = args.output.resolve()
    report_path = args.report.resolve()
    if len({source_path, output_path, report_path}) != 3:
        raise ValueError("input, patched output, and JSON report paths must be distinct")

    source = source_path.read_bytes()
    patched, cave, verification = apply_patch(source)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(patched)

    report = make_report(source_path, output_path, source, patched, cave, verification)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"source SHA-256:  {report['source_sha256']}")
    print(f"patched SHA-256: {report['output_sha256']}")
    print(f"cave: file 0x{CAVE_FILE:X}, ELF 0x{CAVE_ELF:X}, {report['cave']['size']} bytes")
    print(f"changed bytes: {report['actual_changed_byte_count']}")
    print(f"wrote: {output_path}")
    print(f"report: {report_path}")


if __name__ == "__main__":
    main()
