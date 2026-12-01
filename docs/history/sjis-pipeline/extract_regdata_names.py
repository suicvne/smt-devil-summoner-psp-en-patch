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
"""Extract compact name strings from regdata.bin section 18.

Usage:
    python tools/extract_regdata_names.py --in-file regdata.bin --out regdata_names.txt
    python tools/extract_regdata_names.py --in-file section_0018.bin --out regdata_names.txt

The tool accepts either the full regdata.bin archive or the already-extracted
section_0018.bin payload.
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from text_encoding import (
    REGDATA_NAME_PTR_END,
    REGDATA_NAME_PTR_START,
    REGDATA_NAME_TEXT_BASE,
    decode_regdata_name,
)

DEFAULT_REGDATA_PATH = Path("/private/tmp/patched_iso/PSP_GAME/USRDIR/regdata.bin")
DEFAULT_OUT_PATH = Path("extracted/regdata_names.txt")
REGDATA_SECTION_INDEX = 18


def archive_section(data: bytes, index: int) -> tuple[bytes, int] | None:
    """Return (section_data, section_offset) if data looks like a size archive."""
    if len(data) < 4:
        return None
    count = struct.unpack_from("<I", data, 0)[0]
    if count <= index or count > 1024 or len(data) < 4 + count * 4:
        return None

    sizes = list(struct.unpack_from(f"<{count}I", data, 4))
    base = 4 + count * 4
    if sum(sizes) > len(data) - base:
        return None

    off = base + sum(sizes[:index])
    size = sizes[index]
    return data[off:off + size], off


def read_section(path: Path, section_index: int) -> tuple[bytes, str]:
    data = path.read_bytes()
    section = archive_section(data, section_index)
    if section is None:
        return data, "section"
    section_data, section_offset = section
    return section_data, f"regdata section {section_index} @ 0x{section_offset:X}"


def extract_entries(data: bytes) -> list[dict]:
    entries: list[dict] = []
    if len(data) <= REGDATA_NAME_TEXT_BASE:
        raise ValueError("input is too small to contain regdata name table")

    for idx, ptr_off in enumerate(range(REGDATA_NAME_PTR_START, REGDATA_NAME_PTR_END, 2)):
        value = struct.unpack_from(">H", data, ptr_off)[0]
        if value in (0x0000, 0xFFFF):
            continue

        text_off = REGDATA_NAME_TEXT_BASE + value
        if text_off < REGDATA_NAME_TEXT_BASE or text_off >= len(data):
            continue

        text, end_off, terminated = decode_regdata_name(data, text_off)
        if end_off <= text_off or not text:
            continue

        entries.append({
            "index": idx,
            "ptr_off": ptr_off,
            "value": value,
            "text_off": text_off,
            "end_off": end_off,
            "terminated": terminated,
            "text": text,
        })

    return entries


def write_entries(entries: list[dict], out_path: Path, source_note: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        f.write("# Devil Summoner regdata compact-name table\n")
        f.write(f"# Source: {source_note}\n")
        f.write("# Encoding: 0x0C-0x25=A-Z, 0x26-0x3F=a-z with m/n swapped, 0x40=space, 0x80=terminator\n")
        f.write("# Unknown bytes are written as <$XX> and are preserved by reinsertion.\n")
        f.write("# Edit only the text line after each #ENTRY directive.\n\n")

        for entry in entries:
            f.write(
                "#ENTRY("
                f"index={entry['index']:03d},"
                f"ptr=0x{entry['ptr_off']:04X},"
                f"value=0x{entry['value']:04X},"
                f"text=0x{entry['text_off']:04X},"
                f"terminated={1 if entry['terminated'] else 0}"
                ")\n"
            )
            f.write(entry["text"] + "\n\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in-file", default=str(DEFAULT_REGDATA_PATH), help="regdata.bin or section_0018.bin")
    parser.add_argument("--out", default=str(DEFAULT_OUT_PATH), help="output text file")
    parser.add_argument("--section-index", type=int, default=REGDATA_SECTION_INDEX)
    args = parser.parse_args()

    in_path = Path(args.in_file)
    if not in_path.exists():
        print(f"File not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    section_data, source_note = read_section(in_path, args.section_index)
    entries = extract_entries(section_data)
    write_entries(entries, Path(args.out), source_note)

    print(f"Extracted {len(entries)} entries from {source_note}")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
