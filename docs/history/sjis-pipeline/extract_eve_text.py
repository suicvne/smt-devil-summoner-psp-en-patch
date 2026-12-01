#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# REFERENCE ONLY -- NOT PART OF THE BUILD.
#
# Shift-JIS-era tooling from the pre-re-route pipeline. Kept because it is the
# only record of how the Japanese text was decoded, and because nothing has
# replaced the extraction step yet. It is deliberately parked outside `tools/`:
# `tools/lib/toolpath.py` puts every `tools/` subdirectory on `sys.path`, so a
# copy living there would be importable by bare name and could be wired into
# the live pipeline by accident.
#
# Do not import this. Do not add it to a patcher or the builder. Read it, or
# run it standalone against a local copy of the game data.
# ---------------------------------------------------------------------------
"""
Extract dialogue text from Devil Summoner PSP eve_files.bin using dumpme.txt ptr/txt block locations.

Usage:
    python tools/extract_eve_text.py [--patched] [--out-dir DIR]

The game stores text as 16-bit LE character codes in pointer-block/text-block structures.
Each character code is byte-swapped (LE→BE) then looked up in a Shift-JIS mapping table.

Character mapping:
  Codes 0x0000–0x7FFF: Character glyphs mapped sequentially to valid Shift-JIS byte pairs
  Codes 0x8000–0xFFFF: Control codes (<END>, <PAUSE>, <LNAME>, etc.)
"""

import struct
import os
import sys
from pathlib import Path

from text_encoding import (
    CONTROL_CODES,
    SPANISH_LOW_END_MARKER,
    SPANISH_LOW_START_MARKER,
    build_sjis_mapping,
    load_lut,
)

BASE_DIR = Path(__file__).resolve().parent.parent
ISO_DIR = BASE_DIR / "iso_mounted" / "PSP_GAME"
EVE_PATH = ISO_DIR / "USRDIR" / "flwdat" / "eve_files.bin"
PATCHED_EVE_PATH = Path("/tmp/patched_iso/PSP_GAME/USRDIR/flwdat/eve_files.bin")
DUMPME_PATH = BASE_DIR / "dumpme.txt"
OUT_DIR = BASE_DIR / "extracted" / "eve_text"
SPANISH_LOW_LUT = BASE_DIR / "tables" / "smt_ds_spanish_low.tbl"


def build_mapping():
    """Generate game-code → Unicode mapping from Shift-JIS byte pairs.

    The game's character table maps sequential codes 0x0000+ to valid
    Shift-JIS double-byte characters in sequential byte-pair order.
    """
    fwd, _ = build_sjis_mapping()
    mapping = {}
    for code, char in fwd.items():
        if code in CONTROL_CODES:
            if code == 0x8001:
                mapping[code] = "\n\r"
            elif code in (0x8000, 0x8002, 0x8003, 0x8004):
                mapping[code] = f"\r{char}\r"
            else:
                mapping[code] = char
        else:
            mapping[code] = char
    return mapping


def read_dumpme(path):
    """Read dumpme.txt, return list of (ptr_start, ptr_end, txt_start, txt_end)."""
    locs = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split("|")
            locs.append(tuple(int(p, 16) for p in parts))
    return locs


def swap16(v):
    """Byte-swap a 16-bit value (LE ↔ BE)."""
    return ((v & 0xFF00) >> 8) | ((v & 0x00FF) << 8)


def find_pointers(data, txt_block_start, ptr_start, ptr_end):
    """Read pointer block and compute corresponding text offsets.

    Each 16-bit LE pointer value: swap → multiply by 2 → add txt_block_start
    """
    ptrs = []
    for off in range(ptr_start, ptr_end, 2):
        raw = struct.unpack_from("<H", data, off)[0]
        swapped = swap16(raw)
        txt_off = (swapped * 2) + txt_block_start
        ptrs.append({
            "raw": raw,
            "swapped": swapped,
            "txt_off": txt_off,
            "file_pos": off,
        })
    return ptrs


def decode_text(data, offset, length, mapping):
    """Read 16-bit LE characters at offset, decode via mapping.

    Returns decoded Unicode string. Unmapped characters shown as <$XX><$YY>.
    """
    chars = []
    for i in range(offset, offset + length, 2):
        if i + 1 >= len(data):
            break
        raw = struct.unpack_from("<H", data, i)[0]
        code = swap16(raw)
        if code in mapping:
            chars.append(mapping[code].replace("\r", "\n"))
        else:
            chars.append(f"<${(code >> 8) & 0xFF:02X}><${code & 0xFF:02X}>")
    return "".join(chars)


def decode_spanish_low_text(data, offset, length, byte_mapping):
    """Decode the Spanish EBOOT byte-stream text encoding."""
    out = []
    chunk = data[offset:offset + length]
    i = 0
    while i < len(chunk):
        if chunk[i:] == b"\x00" * (len(chunk) - i):
            break

        if chunk[i:i + 2] in (SPANISH_LOW_START_MARKER, SPANISH_LOW_END_MARKER):
            i += 2
            continue

        byte = chunk[i]
        if byte == 0x80 and i + 1 < len(chunk):
            code = 0x8000 | chunk[i + 1]
            if code in CONTROL_CODES:
                tag = CONTROL_CODES[code]
                if code == 0x8001:
                    out.append("\n\r")
                elif code in (0x8000, 0x8002, 0x8003, 0x8004):
                    out.append(f"\r{tag}\r")
                else:
                    out.append(tag)
            else:
                out.append(f"<$80><${chunk[i + 1]:02X}>")
            i += 2
            continue

        if byte in byte_mapping:
            out.append(byte_mapping[byte])
        else:
            out.append(f"<${byte:02X}>")
        i += 1

    return "".join(out).replace("\r", "\n")


def write_smt_ds_tbl(mapping, path):
    """Write the mapping as a Shift-JIS-encoded .tbl file."""
    with open(path, "w", encoding="shift-jis", errors="replace") as f:
        for code, char in sorted(mapping.items()):
            f.write(f"{code:04X}={char}\n")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Extract text from eve_files.bin")
    parser.add_argument("--patched", action="store_true", help="Use Spanish-patched eve_files.bin")
    parser.add_argument("--in-file", help="Source eve_files.bin to read; overrides --patched")
    parser.add_argument("--out-dir", default=str(OUT_DIR), help="Output directory")
    parser.add_argument("--write-tbl", action="store_true", help="Write smt_ds.tbl file")
    parser.add_argument(
        "--encoding",
        choices=("sjis", "spanish-low"),
        default="sjis",
        help="Text encoding to decode (default: sjis)",
    )
    parser.add_argument(
        "--lut",
        default=str(SPANISH_LOW_LUT),
        help="Low-byte LUT file for --encoding spanish-low",
    )
    args = parser.parse_args()

    eve_path = Path(args.in_file) if args.in_file else (PATCHED_EVE_PATH if args.patched else EVE_PATH)
    if not eve_path.exists():
        print(f"File not found: {eve_path}")
        sys.exit(1)

    data = eve_path.read_bytes()
    print(f"Reading {eve_path} ({len(data)} bytes)")

    mapping = build_mapping()
    byte_mapping = None
    if args.encoding == "spanish-low":
        byte_mapping = load_lut(args.lut)
        print(f"Loaded Spanish low-byte LUT: {len(byte_mapping)} entries from {args.lut}")
    else:
        print(f"Built mapping: {len(mapping)} entries (control: 11, chars: {len(mapping) - 11})")

    if args.write_tbl:
        tbl_path = BASE_DIR / "smt_ds.tbl"
        write_smt_ds_tbl(mapping, tbl_path)
        print(f"Written {tbl_path}")

    locs = read_dumpme(DUMPME_PATH)
    print(f"Read {len(locs)} locations from dumpme.txt")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for idx, (ptr_start, ptr_end, txt_start, txt_end) in enumerate(locs):
        ptrs = find_pointers(data, txt_start, ptr_start, ptr_end)
        print(f"\nLocation {idx}: ptr_block=0x{ptr_start:X}-0x{ptr_end:X}, "
              f"txt_block=0x{txt_start:X}-0x{txt_end:X}, {len(ptrs)} pointers")

        lines = []
        for i, ptr in enumerate(ptrs):
            # Text length = distance to next pointer's text offset
            if i + 1 < len(ptrs):
                length = ptrs[i + 1]["txt_off"] - ptr["txt_off"]
            else:
                length = (txt_end + 1) - ptr["txt_off"]

            if length <= 0:
                text = ""
            else:
                if args.encoding == "spanish-low":
                    text = decode_spanish_low_text(data, ptr["txt_off"], length, byte_mapping)
                else:
                    text = decode_text(data, ptr["txt_off"], length, mapping)

            comment = f"// Ptr: {ptr['swapped']:04X} @ file 0x{ptr['file_pos']:X}"
            lines.append(comment)
            if ptr["file_pos"]:
                lines.append(f"#WRITE(PTR, ${ptr['file_pos']:08X})")
            lines.append(text)
            lines.append("")

        out_path = out_dir / f"loc_{idx:04d}_0x{txt_start:08X}.txt"
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(f"#VAR(Table, TABLE)\n")
            if args.encoding == "spanish-low":
                lut_path = Path(args.lut)
                try:
                    tbl_name = str(lut_path.relative_to(BASE_DIR))
                except ValueError:
                    tbl_name = str(lut_path)
            else:
                tbl_name = "smt_ds.tbl"
            f.write(f"#ADDTBL(\"{tbl_name}\", Table)\n")
            f.write(f"#ACTIVETBL(Table)\n")
            f.write(f"#VAR(PTR, CUSTOMPOINTER)\n")
            f.write(f"#CREATEPTR(PTR, \"LINEAR\", {txt_start}, 16)\n")
            f.write(f"#ENDIANSWAP(\"TRUE\")\n")
            f.write(f"#JMP(${txt_start:08X})\n\n\n\n")
            f.write("\n".join(lines))
        print(f"  → {out_path} ({len(lines)} lines)")

    print(f"\nDone. Extracted to {out_dir}/")


if __name__ == "__main__":
    main()
