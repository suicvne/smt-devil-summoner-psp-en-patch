#!/usr/bin/env python3
"""Extract RR12 names from the original JP ISO, using the native archive alignment.

The EBOOT loader at ELF 0x14AFC fills 0x2F853C with regdata section
pointers. The DNAME resolver selects section 6, indexed by (id - 1) * 8.
Section 29 contains the corresponding UTF-8 character table.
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
from pathlib import Path
import base_files

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ISO = base_files.BASE_ISO
DEFAULT_NAMES = ROOT / "translated/regdata/demon_names.json"
ISO_SHA256 = "48e53b79dffc0ae4ed10a94328f6447278c1669d7acaa130f7b287fae86b6c9c"
REGDATA_OFFSET = 0xC900 * 2048
REGDATA_SIZE = 0x3CB10
NAME_COUNT = 319


def aligned_sections(data: bytes) -> list[tuple[int, bytes]]:
    if len(data) < 4:
        raise ValueError("truncated archive header")
    count = struct.unpack_from("<I", data)[0]
    if count != 32 or len(data) < 4 + count * 4:
        raise ValueError("expected the original 32-section JP regdata archive")
    offset = (4 + count * 4 + 15) & ~15
    sections = []
    for size in struct.unpack_from(f"<{count}I", data, 4):
        if offset + size > len(data):
            raise ValueError("archive section exceeds input")
        sections.append((offset, data[offset:offset + size]))
        offset += (size + 15) & ~15
    if sections[31][1] != b"PSPCHECK\r\n":
        raise ValueError("archive footer mismatch")
    return sections


def read_regdata(iso: Path) -> bytes:
    with iso.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != ISO_SHA256:
            raise ValueError(f"unexpected original ISO SHA-256: {digest}")
        stream.seek(REGDATA_OFFSET)
        data = stream.read(REGDATA_SIZE)
    if len(data) != REGDATA_SIZE:
        raise ValueError("truncated regdata extent")
    return data


def character_table(data: bytes) -> list[str]:
    """Decode fixed three-byte UTF-8 slots, including padded two-byte symbols.

    Decoding the whole section into one Python string shifts later glyph IDs
    whenever a two-byte character is followed by its NUL padding byte.
    """
    raw = aligned_sections(data)[29][1]
    if len(raw) % 3:
        raise ValueError("character table is not a whole number of three-byte slots")
    chars = [raw[i:i + 3].rstrip(b"\0").decode("utf-8") for i in range(0, len(raw), 3)]
    if any(len(char) != 1 for char in chars):
        raise ValueError("each character slot must decode to exactly one character")
    return chars


def extract(data: bytes) -> dict:
    sections = aligned_sections(data)
    table_offset, table = sections[6]
    charset = character_table(data)
    if len(table) != NAME_COUNT * 8 or not "".join(charset).startswith("　０１２３４５６７８９ＡＢＣ"):
        raise ValueError("unexpected name table or character table")
    names = []
    for index in range(NAME_COUNT):
        raw = table[index * 8:index * 8 + 8]
        codes = raw.split(b"\0", 1)[0]
        names.append({
            "id": index + 1, "jp_name": "".join(charset[c] for c in codes),
            "en_name": "", "source_offset": table_offset + index * 8,
            "raw_hex": raw.hex(),
            "lookup": "dynamic-buffer" if 0x100 <= index + 1 <= 0x104 else "table",
        })
    return {
        "format": "rr12-demon-names-v1", "regdata_sha256": hashlib.sha256(data).hexdigest(),
        "section": 6, "section_offset": table_offset, "entry_bytes": 8,
        "charset_section": 29, "names": names,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iso", type=Path, default=DEFAULT_ISO)
    parser.add_argument("--output", type=Path, default=Path("/tmp/rr12_demon_names_extracted.json"))
    parser.add_argument("--translations", type=Path, default=DEFAULT_NAMES)
    args = parser.parse_args()
    result = extract(read_regdata(args.iso))
    if args.translations.exists():
        translated = json.loads(args.translations.read_text())
        by_id = {entry["id"]: entry for entry in translated["names"]}
        for entry in result["names"]:
            old = by_id.get(entry["id"], {})
            if old and (old["jp_name"] != entry["jp_name"] or old["raw_hex"] != entry["raw_hex"]):
                raise ValueError(f"translation source mismatch for ID {entry['id']}")
            for key in ("en_name", "note", "reference"):
                if key in old:
                    entry[key] = old[key]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": str(args.output), "entries": len(result["names"]),
                      "translated": sum(bool(n["en_name"]) for n in result["names"])}))


if __name__ == "__main__":
    main()
