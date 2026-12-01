#!/usr/bin/env python3
"""Apply and verify the combined RR05+RR06+general-option re-route patch."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import importlib.util
import json
import sys
from pathlib import Path
import base_files


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = base_files.SOURCE_EBOOT
DEFAULT_OUTPUT = Path("/tmp/eboot_rr0506_general_options.bin")
DEFAULT_REPORT = Path("/tmp/rr08_general_options_patch.json")

_RR06_PATH = Path(__file__).with_name("patch_negotiation_reroute.py")
_SPEC = importlib.util.spec_from_file_location("rr06_negotiation_patch", _RR06_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"cannot load RR06 patcher: {_RR06_PATH}")
rr06 = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rr06
_SPEC.loader.exec_module(rr06)
rr05 = rr06.rr05

LOAD_BASE = rr05.LOAD_BASE
FILE_BIAS = rr05.FILE_BIAS
DRAW_ELF = rr05.DRAW_ELF
WIDTH_WRAPPER_ELF = rr05.WIDTH_WRAPPER_ELF
WIDTH_WRAPPER_VMA = rr05.WIDTH_WRAPPER_VMA

# Normal printable option words use this call.  The distinct call at 0x7623C
# is owned by 0x8006/0x8007 player-name insertion and must remain untouched.
HOOK_ELF = 0x76368
HOOK_FILE = HOOK_ELF + FILE_BIAS
RETURN_ELF = 0x76370
ORIGINAL_HOOK = bytes.fromhex("AA 7B 02 0C")
ORIGINAL_DELAY = bytes.fromhex("21 20 82 00")  # addu a0,a0,v0

# Each RR07 source word contains two 8-pixel type-8 cells.  These two values
# feed later printable words and any subsequent insertion control respectively.
X_ADVANCE_ELF = 0x7629C
INSERTION_X_ADVANCE_ELF = 0x762A0
X_ADVANCE_FILE = X_ADVANCE_ELF + FILE_BIAS
INSERTION_X_ADVANCE_FILE = INSERTION_X_ADVANCE_ELF + FILE_BIAS
ORIGINAL_X_ADVANCE = bytes.fromhex("0F 00 84 24")
ORIGINAL_INSERTION_X_ADVANCE = bytes.fromhex("0F 00 A5 24")
PATCHED_X_ADVANCE = rr05.nop().to_bytes(4, "little")
PATCHED_INSERTION_X_ADVANCE = rr05.nop().to_bytes(4, "little")

# Place the expanded option cave after RR05 replay and RR06 in the same
# confirmed executable zero run.
CAVE_FILE = 0x13F800
CAVE_ELF = CAVE_FILE - FILE_BIAS
CAVE_VMA = LOAD_BASE + CAVE_ELF


def build_cave() -> list[rr05.Instruction]:
    a = rr05.Assembler(CAVE_ELF)

    def neutralize_type8_offsets() -> None:
        # glyph_draw_helper BSS offsets: X at 0x088F014C, Y at 0x088F0150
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
    a.emit(rr05.sw("a0", 0x00, "sp"), "sw $a0,0($sp)  # final x")
    a.emit(rr05.sw("a1", 0x04, "sp"), "sw $a1,4($sp)  # final y")
    a.emit(rr05.sw("a2", 0x08, "sp"), "sw $a2,8($sp)  # packed RR07 word")
    a.emit(rr05.sw("t0", 0x0C, "sp"), "sw $t0,0xC($sp)  # row color")

    a.emit(rr05.srl("a3", "a2", 8), "srl $a3,$a2,8  # high-byte code")
    a.emit(rr05.j(0x03, rr05.ADVANCE_HELPER_VMA), "jal shared_glyph_advance  # high", jump_target=rr05.ADVANCE_HELPER_ELF)
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.emit(rr05.sw("v0", 0x10, "sp"), "sw $v0,0x10($sp)  # high advance")
    a.emit(rr05.sw("v0", 0x14, "sp"), "sw $v0,0x14($sp)  # packed total")
    a.emit(rr05.addiu("a2", "zero", 5), "addiu $a2,$zero,5  # type-11 mode")
    a.emit(rr05.sltiu("v1", "a3", 0x60), "sltiu $v1,$a3,0x60  # skip draw if space (code>=96)")
    a.beqz("v1", "skip_high_draw", text="beqz $v1,skip_high_draw")
    a.emit(rr05.nop(), "nop", delay_slot=True)
    neutralize_type8_offsets()
    a.emit(rr05.lw("t0", 0x0C, "sp"), "lw $t0,0xC($sp)  # selected/unselected color")
    a.emit(rr05.j(0x03, WIDTH_WRAPPER_VMA), "jal patched_geometry_wrapper", jump_target=WIDTH_WRAPPER_ELF)
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.label("skip_high_draw")

    a.emit(rr05.lw("v0", 0x08, "sp"), "lw $v0,8($sp)  # packed RR07 word")
    a.emit(rr05.andi("a3", "v0", 0xFF), "andi $a3,$v0,0xFF  # low-byte code")
    a.beqz("a3", "done", text="beqz $a3,done  # odd-length null padding")
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.emit(rr05.j(0x03, rr05.ADVANCE_HELPER_VMA), "jal shared_glyph_advance  # low", jump_target=rr05.ADVANCE_HELPER_ELF)
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.emit(rr05.lw("v1", 0x10, "sp"), "lw $v1,0x10($sp)  # high advance")
    a.emit(rr05.addu("v0", "v0", "v1"), "addu $v0,$v0,$v1  # packed total")
    a.emit(rr05.sw("v0", 0x14, "sp"), "sw $v0,0x14($sp)  # packed total")
    a.emit(rr05.lw("a0", 0x00, "sp"), "lw $a0,0($sp)")
    a.emit(rr05.lw("v1", 0x10, "sp"), "lw $v1,0x10($sp)  # first glyph advance")
    a.emit(rr05.addu("a0", "a0", "v1"), "addu $a0,$a0,$v1  # second character uses first glyph advance")
    a.emit(rr05.lw("a1", 0x04, "sp"), "lw $a1,4($sp)")
    a.emit(rr05.addiu("a2", "zero", 5), "addiu $a2,$zero,5  # type-11 mode")
    a.emit(rr05.sltiu("v1", "a3", 0x60), "sltiu $v1,$a3,0x60  # skip draw if space (code>=96)")
    a.beqz("v1", "skip_low_draw", text="beqz $v1,skip_low_draw")
    a.emit(rr05.nop(), "nop", delay_slot=True)
    neutralize_type8_offsets()
    a.emit(rr05.lw("t0", 0x0C, "sp"), "lw $t0,0xC($sp)  # selected/unselected color")
    a.emit(rr05.j(0x03, WIDTH_WRAPPER_VMA), "jal patched_geometry_wrapper", jump_target=WIDTH_WRAPPER_ELF)
    a.emit(rr05.nop(), "nop", delay_slot=True)
    a.label("skip_low_draw")

    a.label("done")
    # The caller's two persistent X accumulators are at +0x68 and +0x5C in
    # its frame.  This cave owns 0x20 bytes, so update them at +0x88/+0x7C.
    # Insertion controls bypass this cave; their legacy per-character loop
    # remains intact and no phantom packed-word advance is added afterward.
    a.emit(rr05.lw("v0", 0x14, "sp"), "lw $v0,0x14($sp)  # actual packed total")
    a.emit(rr05.lw("v1", 0x88, "sp"), "lw $v1,0x88($sp)  # caller x accumulator")
    a.emit(rr05.addu("v1", "v1", "v0"), "addu $v1,$v1,$v0")
    a.emit(rr05.sw("v1", 0x88, "sp"), "sw $v1,0x88($sp)")
    a.emit(rr05.lw("v1", 0x7C, "sp"), "lw $v1,0x7C($sp)  # caller insertion-following x")
    a.emit(rr05.addu("v1", "v1", "v0"), "addu $v1,$v1,$v0")
    a.emit(rr05.sw("v1", 0x7C, "sp"), "sw $v1,0x7C($sp)")
    a.emit(rr05.addiu("v0", "zero", -1), "addiu $v0,$zero,-1  # no legacy handle")
    a.emit(rr05.lw("ra", 0x1C, "sp"), "lw $ra,0x1C($sp)")
    a.emit(rr05.addiu("sp", "sp", 0x20), "addiu $sp,$sp,0x20")
    a.emit(rr05.j(0x02, LOAD_BASE + RETURN_ELF), "j option return", jump_target=RETURN_ELF)
    a.emit(rr05.nop(), "nop", delay_slot=True)
    return a.assemble()


def verify(source: bytes, patched: bytes, cave: list[rr05.Instruction]) -> dict[str, object]:
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    checks: list[str] = []
    if source[HOOK_FILE:HOOK_FILE + 4] != ORIGINAL_HOOK:
        raise ValueError("unexpected general-option decode JAL")
    if source[HOOK_FILE + 4:HOOK_FILE + 8] != ORIGINAL_DELAY:
        raise ValueError("unexpected general-option call delay slot")
    if source[X_ADVANCE_FILE:X_ADVANCE_FILE + 4] != ORIGINAL_X_ADVANCE:
        raise ValueError("unexpected general-option x advance")
    if source[INSERTION_X_ADVANCE_FILE:INSERTION_X_ADVANCE_FILE + 4] != ORIGINAL_INSERTION_X_ADVANCE:
        raise ValueError("unexpected insertion-following x advance")
    checks.append("printable hook and both original 15-pixel outer advances match the JP source")

    if source[CAVE_FILE:CAVE_FILE + len(cave_bytes)] != bytes(len(cave_bytes)):
        raise ValueError("general-option cave range is not all zero")
    segments = [h for h in rr05.program_headers(source) if h["type"] == 1 and h["flags"] & 1 and h["offset"] <= CAVE_FILE and CAVE_FILE + len(cave_bytes) <= h["offset"] + h["filesz"]]
    if len(segments) != 1:
        raise AssertionError("general-option cave is not wholly in one executable PT_LOAD")
    checks.append("general-option cave occupies source zeros in one executable PT_LOAD")

    option_range = (CAVE_FILE, CAVE_FILE + len(cave_bytes))
    prior_ranges = {
        "RR05 ingest": (rr05.CAVE_FILE, rr05.CAVE_FILE + len(b"".join(x.little_endian for x in rr05.build_cave()))),
        "RR06": (rr06.CAVE_FILE, rr06.CAVE_FILE + len(b"".join(x.little_endian for x in rr06.build_cave()))),
        "geometry wrapper": (rr05.WIDTH_WRAPPER_FILE, rr05.WIDTH_WRAPPER_FILE + len(b"".join(x.little_endian for x in rr05.build_width_wrapper()))),
        "vertex recorder": (rr05.VERTEX_HOOK_FILE, rr05.VERTEX_HOOK_FILE + len(b"".join(x.little_endian for x in rr05.build_vertex_hook()))),
        "patched-call state": (rr05.PATCH_STATE_FILE, rr05.PATCH_STATE_FILE + 8),
        "RR05 replay": (rr05.REPLAY_CAVE_FILE, rr05.REPLAY_CAVE_FILE + len(b"".join(x.little_endian for x in rr05.build_replay_cave()))),
    }
    for name, (start, end) in prior_ranges.items():
        if max(option_range[0], start) < min(option_range[1], end):
            raise AssertionError(f"general-option cave overlaps {name}")
    checks.append("general-option cave does not overlap RR05, RR06, geometry wrapper, vertex recorder/state, or replay regions")

    hook_word = int.from_bytes(patched[HOOK_FILE:HOOK_FILE + 4], "little")
    if rr05.jump_target(HOOK_ELF, hook_word) != CAVE_ELF:
        raise AssertionError("general-option hook target is wrong")
    if patched[HOOK_FILE + 4:HOOK_FILE + 8] != ORIGINAL_DELAY:
        raise AssertionError("general-option delay slot changed")
    if patched[X_ADVANCE_FILE:X_ADVANCE_FILE + 4] != PATCHED_X_ADVANCE or patched[INSERTION_X_ADVANCE_FILE:INSERTION_X_ADVANCE_FILE + 4] != PATCHED_INSERTION_X_ADVANCE:
        raise AssertionError("general-option fixed outer advances were not neutralized")
    checks.append(
        "hook targets the cave, preserves final-x delay slot, and neutralizes both fixed outer advances"
    )

    calls = [ins.jump_target for ins in cave if ins.text == "jal patched_geometry_wrapper"]
    if calls != [WIDTH_WRAPPER_ELF, WIDTH_WRAPPER_ELF]:
        raise AssertionError(f"general-option draw calls do not both target geometry wrapper: {calls}")
    helper_calls = [ins.text for ins in cave if ins.jump_target == rr05.ADVANCE_HELPER_ELF]
    if helper_calls != ["jal shared_glyph_advance  # high", "jal shared_glyph_advance  # low"]:
        raise AssertionError("general options do not use the shared rule for both packed glyphs")
    if not any("second character uses first glyph advance" in ins.text for ins in cave):
        raise AssertionError("general-option second glyph does not use the first glyph's advance")
    null_branch = next(i for i, ins in enumerate(cave) if "null padding" in ins.text)
    low_helper = next(i for i, ins in enumerate(cave) if ins.text.endswith("# low"))
    if cave[null_branch].branch_target is None or cave[null_branch].branch_target <= cave[low_helper].address:
        raise AssertionError("general-option null low byte does not bypass its advance helper call")
    caller_updates = [ins for ins in cave if "caller x accumulator" in ins.text or "caller insertion-following x" in ins.text]
    if len(caller_updates) != 2:
        raise AssertionError("general-option packed total is not forwarded to both X accumulators")
    checks.append(
        "general options use the shared rule, offset glyph two by glyph one's advance, skip null-low advance, and forward the actual packed total across insertion controls"
    )

    hook_relocs = [x for x in rr06.relocation_entries(source) if int(x["target_elf"]) == HOOK_ELF]
    if {(int(x["target_elf"]), int(x["type"])) for x in hook_relocs} != {(HOOK_ELF, 4)}:
        raise AssertionError(f"unexpected general-option hook relocations: {hook_relocs}")
    cave_relocs = [x for x in rr06.relocation_entries(source) if CAVE_ELF <= int(x["target_elf"]) < CAVE_ELF + len(cave_bytes)]
    if cave_relocs:
        raise AssertionError(f"unexpected relocations in general-option cave: {cave_relocs}")
    checks.append("original hook has R_MIPS_26 relocation and the injected cave has none")

    for index, ins in enumerate(cave):
        if ins.jump_target is not None:
            if rr05.jump_target(LOAD_BASE + ins.address, ins.word) != LOAD_BASE + ins.jump_target:
                raise AssertionError(f"bad cave jump at ELF 0x{ins.address:X}")
            if index + 1 >= len(cave) or not cave[index + 1].delay_slot:
                raise AssertionError(f"unmarked jump delay at ELF 0x{ins.address:X}")
        if ins.branch_target is not None:
            if rr05.branch_target(ins.address, ins.word) != ins.branch_target:
                raise AssertionError(f"bad cave branch at ELF 0x{ins.address:X}")
            if index + 1 >= len(cave) or not cave[index + 1].delay_slot:
                raise AssertionError(f"unmarked branch delay at ELF 0x{ins.address:X}")
    if cave[-2].jump_target != RETURN_ELF:
        raise AssertionError("general-option return path is wrong")
    checks.append("all cave branches, calls, return target, and delay slots decode correctly")
    return {"checks": checks, "executable_segment": segments[0], "hook_relocations": hook_relocs}


def apply_patch(source: bytes):
    base, _, base_verification = rr06.apply_patch(source)
    cave = build_cave()
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    output = bytearray(base)
    output[HOOK_FILE:HOOK_FILE + 4] = rr05.j(0x02, CAVE_ELF).to_bytes(4, "little")
    output[X_ADVANCE_FILE:X_ADVANCE_FILE + 4] = PATCHED_X_ADVANCE
    output[INSERTION_X_ADVANCE_FILE:INSERTION_X_ADVANCE_FILE + 4] = PATCHED_INSERTION_X_ADVANCE
    output[CAVE_FILE:CAVE_FILE + len(cave_bytes)] = cave_bytes
    patched = bytes(output)
    option_verification = verify(source, patched, cave)

    allowed = (
        set(x["file_offset"] for x in rr05.changed_bytes(source, base))
        | set(range(HOOK_FILE, HOOK_FILE + 4))
        | set(range(X_ADVANCE_FILE, X_ADVANCE_FILE + 4))
        | set(range(INSERTION_X_ADVANCE_FILE, INSERTION_X_ADVANCE_FILE + 4))
        | set(range(CAVE_FILE, CAVE_FILE + len(cave_bytes)))
    )
    actual = {x["file_offset"] for x in rr05.changed_bytes(source, patched)}
    if not actual <= allowed:
        raise AssertionError(f"bytes changed outside declared regions: {sorted(actual - allowed)}")
    option_verification["checks"].append("all changes remain inside RR05, RR06, or declared general-option regions")
    return patched, cave, {"rr0506": base_verification, "general_options": option_verification}


def make_report(source_path: Path, output_path: Path, source: bytes, patched: bytes, cave, verification):
    cave_bytes = b"".join(ins.little_endian for ins in cave)
    return {
        "packet": "RR08 general dialogue/menu options (combined RR05+RR06)",
        "source": str(source_path), "output": str(output_path),
        "source_sha256": rr05.sha256(source), "output_sha256": rr05.sha256(patched),
        "source_size": len(source), "output_size": len(patched),
        "general_option_hook": {"elf_address": HOOK_ELF, "file_offset": HOOK_FILE, "return_elf": RETURN_ELF},
        "general_option_cave": {"elf_address": CAVE_ELF, "file_offset": CAVE_FILE, "vma": CAVE_VMA, "size": len(cave_bytes),
            "instructions": [{"elf_address": i.address, "word": f"0x{i.word:08X}", "text": i.text, **({"branch_target_elf": i.branch_target} if i.branch_target is not None else {}), **({"jump_target_elf": i.jump_target} if i.jump_target is not None else {}), **({"delay_slot": True} if i.delay_slot else {})} for i in cave]},
        "changed_runs": rr05.changed_runs(source, patched),
        "actual_changed_byte_count": len(rr05.changed_bytes(source, patched)),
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
        raise ValueError("input, output, and report must be distinct")
    source = source_path.read_bytes()
    patched, cave, verification = apply_patch(source)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(patched)
    report = make_report(source_path, output_path, source, patched, cave, verification)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"patched SHA-256: {report['output_sha256']}")
    print(f"general-option cave: file 0x{CAVE_FILE:X}, ELF 0x{CAVE_ELF:X}, {len(b''.join(i.little_endian for i in cave))} bytes")
    print(f"wrote: {output_path}")
    print(f"report: {report_path}")


if __name__ == "__main__":
    main()
