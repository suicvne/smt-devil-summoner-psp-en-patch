#!/usr/bin/env python3
"""Encode and patch English translations for the EBOOT fixed-message table.

The fixed-message table lives at ELF 0x1CB01C (file 0x1CB09C).  Each record
is 46 bytes (23 little-endian 16-bit words).  The original records store raw
legacy glyph IDs that are fed directly to glyph_texture_decode.

Re-encoded records use type-8 packed words stored in native MIPS little-endian
order.  The first word of every re-encoded record is the sentinel 0x00FE.  The
RR05 dispatch cave detects this sentinel, sets context+0x94=2, and returns
immediately; subsequent words use the type-8 packed path automatically.
context+0x98 is kept nonzero throughout so the outer dispatcher continues to
filter PAUSE/END control words before they reach the cave.

Source file: translated/eboot/fixed_messages.json
Directive:   #FIXEDMSG(index)  followed by the English text line(s)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import hashlib
import json
import re
import struct
from pathlib import Path
import base_files


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "translated/eboot/fixed_messages.json"
DEFAULT_EBOOT_IN = base_files.SOURCE_EBOOT
DEFAULT_EBOOT_OUT = Path("/tmp/eboot_fixedmsg.bin")
DEFAULT_REPORT = Path("/tmp/eboot_fixedmsg_patch.json")

KNOWN_EBOOT_SHA256 = base_files.KNOWN_EBOOT_SHA256
EXPECTED_SOURCE_SIZE = 0x24B250

FILE_BIAS = 0x80
TABLE_ELF = 0x1CB01C
TABLE_FILE = TABLE_ELF + FILE_BIAS
RECORD_SIZE = 0x2E   # 46 bytes = 23 words
RECORD_COUNT = 0x71  # 0x00..0x70; next bytes belong to a different table
SENTINEL_WORD = 0x00FE

# Same character-to-type11-code table used by encode_english_eve.py.
CHAR_TO_CODE: dict[str, int] = {}
CHAR_TO_CODE.update({char: 1 + i for i, char in enumerate("0123456789")})
CHAR_TO_CODE.update({char: 11 + i for i, char in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")})
CHAR_TO_CODE.update({char: 37 + i for i, char in enumerate("abcdefghijklmnopqrstuvwxyz")})
CHAR_TO_CODE.update({
    ".": 63, "!": 64, ",": 65, "?": 66, "'": 67, ":": 68,
    "-": 69, '"': 70, ">": 71, "(": 72, ")": 73, "/": 74,
    " ": 96,
})

CONTROL_TOKENS: dict[str, int] = {
    "<END>": 0x8000, "<CLEAR>": 0x8002, "<PAUSE>": 0x8003,
    "<DPAUSE>": 0x8004,
}

FIXEDMSG_RE = re.compile(r"^#FIXEDMSG\(0x([0-9A-Fa-f]+)\)\s*$")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode_text(text: str) -> bytes:
    """Encode English text as type-8 words for the EBOOT fixed-message table.

    The EBOOT stream is read with native little-endian lh: file [b0, b1] →
    a2 = (b1<<8)|b0.  The RR05 cave packed path stores a2>>8 (high byte = b1)
    at context+0xA4 and a2&0xFF (low byte = b0) at context+0xA8.  The replay
    cave draws context+0xA4 first.  So the first char must be the high byte
    (b1) and the second char must be the low byte (b0).
    Control words (>= 0x8000) are stored little-endian unchanged.
    """
    output = bytearray()
    run: list[int] = []

    def flush() -> None:
        for k in range(0, len(run), 2):
            c1 = run[k]        # first char to render → high byte (b1)
            c2 = run[k + 1] if k + 1 < len(run) else 0  # second char → low byte (b0)
            # b1=c1 (high byte, drawn first), b0=c2 (low byte, drawn second)
            output.extend(struct.pack("<H", (c1 << 8) | c2))
        run.clear()

    i = 0
    while i < len(text):
        matched = False
        for token, code in CONTROL_TOKENS.items():
            if text.startswith(token, i):
                flush()
                output.extend(struct.pack("<H", code))
                i += len(token)
                matched = True
                break
        if matched:
            continue
        ch = text[i]
        if ch not in CHAR_TO_CODE:
            raise ValueError(f"unsupported character {ch!r} (U+{ord(ch):04X}) in text {text!r}")
        run.append(CHAR_TO_CODE[ch])
        i += 1
    flush()
    if not output.endswith(struct.pack("<H", 0x8000)):
        output.extend(struct.pack("<H", 0x8000))
    return bytes(output)


def decode_record(record: bytes) -> str:
    """Read back packed words independently; enforce row and padding bounds."""
    if len(record) != RECORD_SIZE:
        raise ValueError("wrong fixed-message record size")
    words = struct.unpack("<23H", record)
    if words[0] != SENTINEL_WORD:
        raise ValueError("missing packed-message sentinel")
    reverse = {code: char for char, code in CHAR_TO_CODE.items()}
    controls = {code: token for token, code in CONTROL_TOKENS.items()}
    text = []
    width = 0
    for index, word in enumerate(words[1:], start=1):
        if word == 0x8000:
            if any(value != 0x8000 for value in words[index + 1:]):
                raise ValueError("non-END data follows the terminator")
            return "".join(text) + "<END>"
        if word in controls:
            text.append(controls[word])
            if word == 0x8002:
                width = 0
            continue
        high, low = word >> 8, word & 0xFF
        if high not in reverse or (low and low not in reverse):
            raise ValueError(f"invalid packed glyph word {word:#x}")
        text.append(reverse[high])
        width += 1
        if low:
            text.append(reverse[low])
            width += 1
        if width > 40:
            raise ValueError("fixed-message row exceeds 40 cells")
    raise ValueError("fixed-message record lacks END")


def build_record(text: str) -> bytes:
    """Build a 46-byte EBOOT record: sentinel + encoded text + END padding."""
    payload = encode_text(text)
    available = RECORD_SIZE - 2  # minus 2 bytes for sentinel
    if len(payload) > available:
        raise ValueError(
            f"encoded text ({len(payload)} bytes) exceeds record capacity "
            f"({available} bytes): {text!r}"
        )
    # Sentinel word (little-endian 0x00FE: bytes [0xFE, 0x00])
    sentinel = struct.pack("<H", SENTINEL_WORD)
    # Pad remainder with END words
    padding_words = (available - len(payload)) // 2
    padding = struct.pack("<H", 0x8000) * padding_words
    record = sentinel + payload + padding
    assert len(record) == RECORD_SIZE, f"record length {len(record)} != {RECORD_SIZE}"
    expected = text if text.endswith("<END>") else text + "<END>"
    if decode_record(record) != expected:
        raise ValueError("fixed-message round trip differs from translation")
    return record


CATALOG_SCHEMA = "eboot-fixed-messages/1"


def parse_catalog_file(path: Path) -> dict[int, str]:
    """Return {record_index: text} from the fixed-message JSON catalog.

    `jp`, `kind` and `file_offset` are provenance for translators; only `en`
    reaches the EBOOT.
    """
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema") != CATALOG_SCHEMA:
        raise ValueError(f"{path}: expected schema {CATALOG_SCHEMA!r}, got {document.get('schema')!r}")
    entries: dict[int, str] = {}
    for record in document["entries"]:
        index = int(record["index"], 16)
        if index in entries:
            raise ValueError(f"duplicate fixed-message record {index:#x}")
        if not record["en"].strip():
            raise ValueError(f"empty fixed-message record {index:#x}")
        entries[index] = record["en"]
    return entries


def parse_translation_file(path: Path) -> dict[int, str]:
    """Return {record_index: text} from either the JSON catalog or the legacy EN atlas."""
    if path.suffix == ".json":
        return parse_catalog_file(path)
    entries: dict[int, str] = {}
    current_index: int | None = None
    lines: list[str] = []

    def flush() -> None:
        if current_index is None:
            return
        text = "\n".join(lines).strip()
        if not text:
            raise ValueError(f"empty fixed-message record {current_index:#x}")
        if current_index in entries:
            raise ValueError(f"duplicate fixed-message record {current_index:#x}")
        entries[current_index] = text

    for line in path.read_text(encoding="utf-8").splitlines():
        m = FIXEDMSG_RE.match(line)
        if m:
            flush()
            current_index = int(m.group(1), 16)
            lines = []
            continue
        if line.startswith("#FIXEDMSG("):
            raise ValueError(f"malformed fixed-message directive: {line}")
        if current_index is None:
            continue
        if line.startswith("//") or line.startswith("#"):
            continue
        lines.append(line)

    flush()
    return entries


STUB_TEXT = "...<PAUSE>"


def apply_patch(
    source: bytes,
    entries: dict[int, str],
    *,
    fill_stubs: int = 0,
) -> tuple[bytes, list[dict]]:
    """Write re-encoded records into the EBOOT and return (patched_bytes, log).

    If fill_stubs > 0, every record index in range(fill_stubs) that does NOT
    have an explicit entry in `entries` is patched with STUB_TEXT.  This
    keeps untranslated records renderable as placeholders. The integration
    build requires complete translations and does not use this option.
    """
    if len(source) != EXPECTED_SOURCE_SIZE:
        raise ValueError("unexpected EBOOT size")
    if not 0 <= fill_stubs <= RECORD_COUNT:
        raise ValueError("stub range exceeds the verified fixed-message table")
    if any(not isinstance(index, int) or not 0 <= index < RECORD_COUNT for index in entries):
        raise ValueError("fixed-message index outside the verified 0x00..0x70 table")
    effective = dict(entries)
    if fill_stubs > 0:
        for idx in range(fill_stubs):
            if idx not in effective:
                effective[idx] = STUB_TEXT

    output = bytearray(source)
    log = []
    for index, text in sorted(effective.items()):
        record = build_record(text)
        file_off = TABLE_FILE + index * RECORD_SIZE
        if file_off + RECORD_SIZE > len(source):
            raise ValueError(f"record 0x{index:02X}: file offset 0x{file_off:X} out of range")
        original = source[file_off:file_off + RECORD_SIZE]
        output[file_off:file_off + RECORD_SIZE] = record
        log.append({
            "index": index,
            "file_offset": file_off,
            "text": text,
            "stub": text == STUB_TEXT,
            "encoded_bytes": len(record),
            "original_hex": original.hex(),
            "patched_hex": record.hex(),
        })
    return bytes(output), log


def verify_records(patched: bytes, log: list[dict]) -> list[str]:
    checks = []
    for entry in log:
        off = entry["file_offset"]
        actual = patched[off:off + RECORD_SIZE].hex()
        if actual != entry["patched_hex"]:
            raise AssertionError(f"readback mismatch at record 0x{entry['index']:02X}")
        sentinel_word = struct.unpack_from("<H", patched, off)[0]
        if sentinel_word != SENTINEL_WORD:
            raise AssertionError(
                f"record 0x{entry['index']:02X}: sentinel 0x{sentinel_word:04X} != 0x{SENTINEL_WORD:04X}"
            )
        expected = entry["text"] if entry["text"].endswith("<END>") else entry["text"] + "<END>"
        if decode_record(patched[off:off + RECORD_SIZE]) != expected:
            raise AssertionError(f"translation round-trip mismatch at {entry['index']:#x}")
        checks.append(f"record 0x{entry['index']:02X} @ 0x{off:X}: readback, text, width, sentinel, and END padding verified")
    return checks


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--translation", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--eboot-in", type=Path, default=DEFAULT_EBOOT_IN)
    parser.add_argument("--eboot-out", type=Path, default=DEFAULT_EBOOT_OUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument(
        "--fill-stubs", type=lambda x: int(x, 0), default=0, metavar="N",
        help="stub records 0..N-1 not explicitly translated (N must be <= 0x71)",
    )
    args = parser.parse_args()

    source_path = args.eboot_in.resolve()
    output_path = args.eboot_out.resolve()
    source = source_path.read_bytes()
    if len(source) != EXPECTED_SOURCE_SIZE:
        raise ValueError(f"unexpected EBOOT size: 0x{len(source):X}")
    source_hash = sha256(source)
    if source_hash != KNOWN_EBOOT_SHA256:
        raise ValueError(f"unexpected EBOOT SHA-256: {source_hash}")

    entries = parse_translation_file(args.translation.resolve())
    if not entries:
        raise ValueError(f"no #FIXEDMSG entries found in {args.translation}")

    patched, log = apply_patch(source, entries, fill_stubs=args.fill_stubs)
    checks = verify_records(patched, log)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(patched)

    report = {
        "source": str(source_path),
        "source_sha256": source_hash,
        "translation": str(args.translation.resolve()),
        "output": str(output_path),
        "output_sha256": sha256(patched),
        "record_count": len(log),
        "table_file_offset": TABLE_FILE,
        "sentinel_word": f"0x{SENTINEL_WORD:04X}",
        "records": log,
        "checks": checks,
    }
    if args.report:
        args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
        args.report.resolve().write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    translated_count = sum(1 for e in log if not e.get("stub"))
    stub_count = sum(1 for e in log if e.get("stub"))
    print(f"source SHA-256:  {source_hash}")
    print(f"output SHA-256:  {sha256(patched)}")
    print(f"patched {len(log)} fixed-message record(s) ({translated_count} translated, {stub_count} stubs)")
    for entry in log:
        tag = " [stub]" if entry.get("stub") else ""
        print(f"  record 0x{entry['index']:02X} @ file 0x{entry['file_offset']:X}{tag}: {entry['text']!r}")
    print(f"wrote: {output_path}")


if __name__ == "__main__":
    main()
