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
"""Extract candidate text strings from Devil Summoner EBOOT.BIN.

The event text tools use pointer ranges from ``dumpme.txt``. EBOOT text is more
mixed: some strings are embedded in fixed-width tables or code-adjacent data.
This tool scans for runs of 16-bit little-endian game character codes and emits
the candidates in a translation-file-like format with absolute file offsets.

This is extraction-only. Do not treat every emitted candidate as a safe patch
target until the surrounding table/code has been identified.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from text_encoding import CONTROL_CODES, build_sjis_mapping


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_EBOOT_PATH = BASE_DIR / "iso" / "ULJM05053_EBOOT.BIN"
DEFAULT_OUT_PATH = BASE_DIR / "extracted" / "eboot_text.txt"

TERMINATORS = {0x0000, 0x8000}

# Observed in EBOOT script-ish strings near the COMP/status/menu tables. Keep
# these symbolic so extraction preserves byte-for-byte intent without guessing.
EBOOT_CONTROL_CODES = {
    0x8001: "\\n",
    0x8002: "<CLEAR>",
    0x8003: "<PAUSE>",
    0x8004: "<DPAUSE>",
    0xFFD2: "<EBOOT_FFD2>",
    0xFFD5: "<EBOOT_FFD5>",
    0xFFF2: "<EBOOT_FFF2>",
    0xFFF3: "<EBOOT_FFF3>",
}


@dataclass
class Entry:
    offset: int
    end_offset: int
    terminator: int | None
    text: str
    char_count: int
    unit_count: int


def parse_ranges(values: list[str]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for value in values:
        if "-" not in value:
            raise ValueError(f"range must be START-END, got {value!r}")
        start_text, end_text = value.split("-", 1)
        start = int(start_text, 0)
        end = int(end_text, 0)
        if start < 0 or end <= start:
            raise ValueError(f"invalid range {value!r}")
        ranges.append((start, end))
    return ranges


def is_textish(text: str) -> bool:
    """Filter out short accidental glyph runs in binary data."""
    visible = [ch for ch in text if not ch.startswith("<")]
    if not visible:
        return False

    useful = 0
    for ch in visible:
        cp = ord(ch)
        if ch.isspace():
            continue
        if ch.isalnum():
            useful += 1
        elif 0x3000 <= cp <= 0x30FF or 0x3400 <= cp <= 0x9FFF or 0xFF00 <= cp <= 0xFFEF:
            useful += 1
        elif ch in "。、・：！？／−ー（）「」『』…＆":
            useful += 1
    return useful >= max(2, len(visible) // 2)


def decode_candidate(
    data: bytes,
    offset: int,
    mapping: dict[int, str],
    *,
    max_units: int,
) -> Entry | None:
    out: list[str] = []
    char_count = 0
    pos = offset
    terminator: int | None = None

    for _ in range(max_units):
        if pos + 2 > len(data):
            break

        code = int.from_bytes(data[pos:pos + 2], "little")
        if code in TERMINATORS:
            terminator = code
            pos += 2
            break

        if code in EBOOT_CONTROL_CODES:
            out.append(EBOOT_CONTROL_CODES[code])
            pos += 2
            continue

        if code in CONTROL_CODES and code != 0x8000:
            out.append(CONTROL_CODES[code])
            pos += 2
            continue

        if code in mapping and code < 0x8000:
            out.append(mapping[code])
            char_count += 1
            pos += 2
            continue

        break

    if not out or terminator is None:
        return None

    text = "".join(out)
    return Entry(
        offset=offset,
        end_offset=pos,
        terminator=terminator,
        text=text,
        char_count=char_count,
        unit_count=(pos - offset) // 2,
    )


def extract_entries(
    data: bytes,
    ranges: list[tuple[int, int]],
    *,
    min_chars: int,
    max_units: int,
) -> list[Entry]:
    mapping, _ = build_sjis_mapping()
    entries: list[Entry] = []
    seen_offsets: set[int] = set()

    for start, end in ranges:
        pos = start if start % 2 == 0 else start + 1
        end = min(end, len(data))
        while pos + 2 <= end:
            if pos in seen_offsets:
                pos += 2
                continue

            entry = decode_candidate(data, pos, mapping, max_units=max_units)
            if (
                entry
                and entry.char_count >= min_chars
                and entry.end_offset <= end
                and is_textish(entry.text)
            ):
                entries.append(entry)
                seen_offsets.add(entry.offset)
                pos = max(entry.end_offset, pos + 2)
            else:
                pos += 2

    return entries


def write_entries(entries: list[Entry], out_path: Path, source_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        f.write("# Devil Summoner EBOOT text candidates\n")
        f.write(f"# Source: {source_path}\n")
        f.write("# Encoding: 16-bit little-endian game character codes.\n")
        f.write("# This is extraction-only; verify table ownership before patching.\n")
        f.write("# Edit only text lines after each #WRITE directive if using as a work file.\n\n")

        for index, entry in enumerate(entries):
            term = "NUL" if entry.terminator == 0 else f"0x{entry.terminator:04X}"
            f.write(
                f"// Entry: {index:04d} @ file 0x{entry.offset:08X} "
                f"end=0x{entry.end_offset:08X} term={term} units={entry.unit_count}\n"
            )
            f.write(f"#WRITE(EB, $%08X)\n" % entry.offset)
            f.write(entry.text)
            f.write("\n\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in-file", default=str(DEFAULT_EBOOT_PATH), help="EBOOT.BIN to scan")
    parser.add_argument("--out", default=str(DEFAULT_OUT_PATH), help="output text file")
    parser.add_argument(
        "--range",
        action="append",
        default=[],
        help="scan only START-END byte range; may be repeated; default scans the full file",
    )
    parser.add_argument("--min-chars", type=int, default=4, help="minimum decoded character count")
    parser.add_argument("--max-units", type=int, default=160, help="maximum 16-bit units per candidate")
    args = parser.parse_args()

    in_path = Path(args.in_file)
    if not in_path.exists():
        raise SystemExit(f"File not found: {in_path}")

    data = in_path.read_bytes()
    ranges = parse_ranges(args.range) if args.range else [(0, len(data))]
    entries = extract_entries(data, ranges, min_chars=args.min_chars, max_units=args.max_units)
    write_entries(entries, Path(args.out), in_path)

    print(f"Extracted {len(entries)} candidate EBOOT strings from {in_path}")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
