#!/usr/bin/env python3
"""Encode translations as packed type-11 (section_0009 page-0) words.

Printable runs are packed as [high glyph code, low glyph code].  EVE control
words are emitted unchanged and always break a printable run.  The tool can
emit one location payload or patch that location into a copy of eve_files.bin.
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
import sys
from dataclasses import dataclass
from pathlib import Path

import base_files


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVE = REPO_ROOT / "game-data/eve_files.bin"
KNOWN_EVE_SHA256 = base_files.KNOWN_EVE_SHA256

CHAR_TO_CODE: dict[str, int] = {}
CHAR_TO_CODE.update({char: 1 + i for i, char in enumerate("0123456789")})
CHAR_TO_CODE.update({char: 11 + i for i, char in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")})
CHAR_TO_CODE.update({char: 37 + i for i, char in enumerate("abcdefghijklmnopqrstuvwxyz")})
CHAR_TO_CODE.update({
    ".": 63, "!": 64, ",": 65, "?": 66, "'": 67, ":": 68,
    "-": 69, '"': 70, ">": 71, "(": 72, ")": 73, "/": 74,
    " ": 96,
})
CODE_TO_CHAR = {code: char for char, code in CHAR_TO_CODE.items()}

CONTROL_TOKENS = {
    "<END>": 0x8000, "<CLEAR>": 0x8002, "<PAUSE>": 0x8003,
    "<DPAUSE>": 0x8004, "<LNAME>": 0x8006, "<FNAME>": 0x8007,
    "<DNAME>": 0x8019, "<DISTRICT>": 0x801B, "<CITY>": 0x801C,
    "<NNAME>": 0x8023,
}
CONTROL_NAMES = {value: key for key, value in CONTROL_TOKENS.items()}
CONTROL_ALIASES = {
    "[END]": 0x8000, "[CLEAR]": 0x8002, "[PAUSE]": 0x8003,
    "[DPAUSE]": 0x8004, "[LNAME]": 0x8006, "[FNAME]": 0x8007,
    "[DNAME]": 0x8019, "[DISTRICT]": 0x801B, "[CITY]": 0x801C,
    "[NICK]": 0x8023, "[NNAME]": 0x8023,
}
LINE_BREAK = 0x8001
RAW_CONTROL_RE = re.compile(r"<\$([0-9A-Fa-f]{2})>\s*<\$([0-9A-Fa-f]{2})>")
NUMERIC_CONTROL_RE = re.compile(r"\[0x([0-9A-Fa-f]{4})\]")
PTR_RE = re.compile(r"//\s*Ptr:\s*([0-9A-Fa-f]{4})\s*@\s*file\s*0x([0-9A-Fa-f]+)")
WRITE_RE = re.compile(r"#WRITE\(PTR,\s*\$([0-9A-Fa-f]+)\)")
LOC_RE = re.compile(r"loc_(\d{4})_0x([0-9A-Fa-f]{8})_EN\.txt$")


class EncodingError(ValueError):
    pass


@dataclass(frozen=True)
class Location:
    index: int
    ptr_start: int
    ptr_end: int                 # inclusive byte address
    text_start: int
    text_end_inclusive: int

    @property
    def pointer_count(self) -> int:
        return (self.ptr_end - self.ptr_start + 1) // 2

    @property
    def capacity(self) -> int:
        return self.text_end_inclusive - self.text_start + 1


@dataclass
class Entry:
    index: int
    ptr_value: int
    ptr_file_pos: int
    start_line: int
    text: str
    line_numbers: list[int]


@dataclass(frozen=True)
class Event:
    kind: str                    # "char" or "control"
    value: str | int
    line: int
    column: int


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_locations() -> list[Location]:
    """The 21 dialogue locations, from game_layout.json.

    Array position is the location index: loc_0000 is element 0.
    """
    return [Location(index, *fields)
            for index, fields in enumerate(base_files.eve_locations())]


def parse_atlas_lines(lines: list[str], path: Path) -> list[Entry]:
    """Parse the legacy `// Ptr:` atlas grammar into entries.

    Retained for the one-off `.txt` -> JSON migration and for reading the
    unmodified JP source dumps; the build reads JSON catalogs instead.
    """
    entries: list[Entry] = []
    current: dict[str, object] | None = None

    def finish() -> None:
        nonlocal current
        if current is None:
            return
        text_lines = current.pop("text_lines")
        numbers = current.pop("line_numbers")
        assert isinstance(text_lines, list) and isinstance(numbers, list)
        while text_lines and text_lines[-1] == "":
            text_lines.pop()
            numbers.pop()
        entries.append(Entry(
            index=len(entries), text="\n".join(text_lines),
            line_numbers=numbers, **current,
        ))
        current = None

    for line_no, line in enumerate(lines, 1):
        ptr_match = PTR_RE.match(line.strip())
        if ptr_match:
            finish()
            current = {
                "ptr_value": int(ptr_match.group(1), 16),
                "ptr_file_pos": int(ptr_match.group(2), 16),
                "start_line": line_no,
                "text_lines": [], "line_numbers": [],
            }
            continue
        if current is None:
            continue
        write_match = WRITE_RE.match(line.strip())
        if write_match:
            if int(write_match.group(1), 16) != current["ptr_file_pos"]:
                raise ValueError(f"{path}:{line_no}: #WRITE pointer disagrees with // Ptr")
            continue
        if line.lstrip().startswith(("#", "//")):
            continue
        current["text_lines"].append(line.rstrip("\r"))
        current["line_numbers"].append(line_no)
    finish()
    return entries


def parse_atlas_file(path: Path) -> tuple[int, list[Entry]]:
    match = LOC_RE.search(path.name)
    if not match:
        raise ValueError(f"{path}: name must match loc_NNNN_0xAAAAAAAA_EN.txt")
    return int(match.group(1)), parse_atlas_lines(
        path.read_text(encoding="utf-8").splitlines(), path)


CATALOG_RE = re.compile(r"loc_(\d{4})\.json$")
CATALOG_SCHEMA = "eve-dialogue/1"


def parse_catalog_file(path: Path) -> tuple[int, list[Entry]]:
    """Read a `translated/eve/loc_NNNN.json` dialogue catalog.

    Entries are positional: entry N fills pointer slot N, exactly as the
    `// Ptr:` ordering did in the legacy `.txt` atlases.  `jp` is provenance
    for translators and is not encoded.  Line numbers are relative to the
    entry's own text so encoding errors still name a place a human can find.
    """
    match = CATALOG_RE.search(path.name)
    if not match:
        raise ValueError(f"{path}: name must match loc_NNNN.json")
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema") != CATALOG_SCHEMA:
        raise ValueError(f"{path}: expected schema {CATALOG_SCHEMA!r}, got {document.get('schema')!r}")
    location_index = int(match.group(1))
    if document.get("location") != location_index:
        raise ValueError(f"{path}: declares location {document.get('location')}, filename says {location_index}")
    entries = []
    for index, record in enumerate(document["entries"]):
        if "en" not in record:
            raise ValueError(f"{path}: entry {index} has no 'en' text")
        text = record["en"]
        entries.append(Entry(
            index=index, ptr_value=index, ptr_file_pos=0, start_line=1,
            text=text, line_numbers=list(range(1, text.count("\n") + 2)),
        ))
    return location_index, entries


def parse_source(path: Path) -> tuple[int, list[Entry]]:
    """Read a dialogue location from a JSON catalog or a legacy `.txt` atlas."""
    return parse_catalog_file(path) if path.suffix == ".json" else parse_atlas_file(path)


def load_catalog(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_catalog(path: Path, document: dict) -> None:
    """Write a catalog back in the exact style `migrate_text.py` produced."""
    path.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")


def catalog_paths(translated_dir: Path) -> list[Path]:
    """The 21 dialogue catalogs under `translated/eve`, in location order."""
    directory = translated_dir if translated_dir.name == "eve" else translated_dir / "eve"
    return sorted(directory.glob("loc_[0-9][0-9][0-9][0-9].json"))


def _position(entry: Entry, offset: int) -> tuple[int, int]:
    before = entry.text[:offset]
    line_index = before.count("\n")
    line = entry.line_numbers[min(line_index, len(entry.line_numbers) - 1)] if entry.line_numbers else entry.start_line
    column = offset - (before.rfind("\n") + 1) + 1
    return line, column


def tokenize(entry: Entry, path: Path) -> list[Event]:
    """Tokenize the exact grammar produced by extract_eve_text.py.

    Formatting newlines surrounding block controls are syntax, not additional
    0x8001 words.  A blank source line is the extractor's representation of a
    single line-break control.  Raw <$HH><$HH> controls are preserved exactly.
    """
    text = entry.text.replace("\r\n", "\n").replace("\r", "\n")
    patterns: list[tuple[str, int]] = []
    for token in ("<CLEAR>", "<PAUSE>", "<DPAUSE>", "<END>"):
        code = CONTROL_TOKENS[token]
        patterns.extend(((f"\n{token}\n", code), (f"\n{token}", code)))
    for token in ("[CLEAR]", "[PAUSE]", "[DPAUSE]", "[END]"):
        code = CONTROL_ALIASES[token]
        patterns.extend(((f"\n{token}\n", code), (f"\n{token}", code)))
    patterns.append(("\n\n", LINE_BREAK))
    patterns.extend((token, code) for token, code in CONTROL_TOKENS.items())
    patterns.extend((token, code) for token, code in CONTROL_ALIASES.items())

    events: list[Event] = []
    i = 0
    while i < len(text):
        line, column = _position(entry, i)
        matched = False
        for pattern, code in patterns:
            if text.startswith(pattern, i):
                events.append(Event("control", code, line, column))
                i += len(pattern)
                matched = True
                break
        if matched:
            continue
        raw = RAW_CONTROL_RE.match(text, i)
        if raw:
            code = (int(raw.group(1), 16) << 8) | int(raw.group(2), 16)
            if code < 0x8000:
                raise EncodingError(
                    f"{path}:{line}:{column}: raw value 0x{code:04X} is not an EVE control word; "
                    "its packing semantics are ambiguous"
                )
            events.append(Event("control", code, line, column))
            i = raw.end()
            continue
        numeric = NUMERIC_CONTROL_RE.match(text, i)
        if numeric:
            code = int(numeric.group(1), 16)
            if code < 0x8000:
                raise EncodingError(f"{path}:{line}:{column}: numeric value 0x{code:04X} is not an EVE control")
            events.append(Event("control", code, line, column))
            i = numeric.end()
            continue
        char = text[i]
        if char == "\n":
            events.append(Event("control", LINE_BREAK, line, column))
        elif char not in CHAR_TO_CODE:
            context = text[max(0, i - 16):i + 17].replace("\n", "\\n")
            raise EncodingError(
                f"{path}:{line}:{column}: unsupported character {char!r} "
                f"(U+{ord(char):04X}) in entry {entry.index}; context={context!r}"
            )
        else:
            events.append(Event("char", char, line, column))
        i += 1
    if not events or events[-1] != Event("control", 0x8000, events[-1].line if events else 0, events[-1].column if events else 0):
        # Source fixtures all contain explicit END.  This fallback implements
        # the packet's end-of-entry rule for a newly-authored empty/string entry.
        line = entry.line_numbers[-1] if entry.line_numbers else entry.start_line
        events.append(Event("control", 0x8000, line, 1))
    return events


def encode_events(events: list[Event]) -> tuple[bytes, dict[str, int]]:
    output = bytearray()
    run: list[int] = []
    stats = {"characters": 0, "controls": 0, "padding_words": 0, "space_characters": 0}

    def flush() -> None:
        nonlocal run
        for i in range(0, len(run), 2):
            high = run[i]
            low = run[i + 1] if i + 1 < len(run) else 0
            output.extend((high, low))
            if low == 0:
                stats["padding_words"] += 1
        run = []

    for event in events:
        if event.kind == "char":
            char = str(event.value)
            run.append(CHAR_TO_CODE[char])
            stats["characters"] += 1
            stats["space_characters"] += char == " "
        else:
            flush()
            output.extend(struct.pack(">H", int(event.value)))
            stats["controls"] += 1
    flush()
    return bytes(output), stats


def decode_events(data: bytes) -> list[tuple[str, str | int]]:
    if len(data) % 2:
        raise EncodingError("packed stream has odd byte length")
    result: list[tuple[str, str | int]] = []
    for offset in range(0, len(data), 2):
        high, low = data[offset], data[offset + 1]
        word = (high << 8) | low
        if word >= 0x8000:
            result.append(("control", word))
            continue
        if high == 0 or high not in CODE_TO_CHAR:
            raise EncodingError(f"offset 0x{offset:X}: invalid packed high code {high}")
        result.append(("char", CODE_TO_CHAR[high]))
        if low:
            if low not in CODE_TO_CHAR:
                raise EncodingError(f"offset 0x{offset + 1:X}: invalid packed low code {low}")
            result.append(("char", CODE_TO_CHAR[low]))
    return result


def semantic_events(events: list[Event]) -> list[tuple[str, str | int]]:
    return [(event.kind, event.value) for event in events]


def run_self_tests() -> dict[str, object]:
    def encode(values: list[tuple[str, str | int]]) -> bytes:
        events = [Event(kind, value, 1, i + 1) for i, (kind, value) in enumerate(values)]
        blob, _ = encode_events(events)
        if decode_events(blob) != values:
            raise AssertionError(f"self-test round trip failed: {values!r}")
        return blob

    # New type-11 codes: digits 1-10, A-Z 11-36, a-z 37-62, punct 63-74, space 96
    # A=0x0B, B=0x0C, C=0x0D; space=0x60; null-padding low byte=0x00
    cases = {
        "empty_string_terminator": ([('control', 0x8000)], "8000"),
        "one_character": ([('char', 'A'), ('control', 0x8000)], "0b008000"),
        "odd_length": ([('char', 'A'), ('char', 'B'), ('char', 'C'), ('control', 0x8000)], "0b0c0d008000"),
        "even_length": ([('char', 'A'), ('char', 'B'), ('control', 0x8000)], "0b0c8000"),
        "visible_space": ([('char', ' '), ('char', 'A'), ('control', 0x8000)], "600b8000"),
        "adjacent_control": ([('char', 'A'), ('control', 0x8007), ('char', 'B'), ('control', 0x8000)], "0b0080070c008000"),
        "line_break": ([('char', 'A'), ('control', 0x8001), ('char', 'B'), ('control', 0x8000)], "0b0080010c008000"),
        "raw_control": ([('control', 0x8025), ('control', 0x8000)], "80258000"),
    }
    results = []
    for name, (values, expected_hex) in cases.items():
        actual = encode(values)
        if actual.hex() != expected_hex:
            raise AssertionError(f"{name}: {actual.hex()} != {expected_hex}")
        results.append({"name": name, "expected_hex": expected_hex, "status": "pass"})
    punctuation = ".!,?':-\">()/"
    punct_blob = encode([*(('char', char) for char in punctuation), ('control', 0x8000)])
    expected_codes = list(range(63, 75))
    actual_codes = [CHAR_TO_CODE[char] for char in punctuation]
    if actual_codes != expected_codes:
        raise AssertionError(f"punctuation codes are not the contiguous range 63..74: {actual_codes}")
    results.append({"name": "punctuation_63_74", "encoded_hex": punct_blob.hex(), "status": "pass"})
    named_values = [("control", code) for code in CONTROL_TOKENS.values()]
    named_blob = encode(named_values)
    named_expected = b"".join(struct.pack(">H", code) for code in CONTROL_TOKENS.values())
    if named_blob != named_expected:
        raise AssertionError("named controls were not emitted standalone and unchanged")
    results.append({"name": "all_named_controls", "encoded_hex": named_blob.hex(), "status": "pass"})
    alias_entry = Entry(0, 0, 0, 1, "A[FNAME]B[0x8025][END]", [1])
    alias_events = tokenize(alias_entry, Path("<self-test>"))
    alias_blob, _ = encode_events(alias_events)
    if alias_blob.hex() != "0b0080070c0080258000":
        raise AssertionError(f"bracket/numeric control aliases failed: {alias_blob.hex()}")
    results.append({"name": "bracket_and_numeric_control_aliases", "encoded_hex": alias_blob.hex(), "status": "pass"})
    return {"status": "pass", "case_count": len(results), "cases": results}


def encode_file(path: Path) -> tuple[int, list[Entry], list[bytes], dict[str, int]]:
    location_index, entries = (parse_catalog_file(path) if path.suffix == ".json"
                               else parse_atlas_file(path))
    encoded: list[bytes] = []
    totals = {"entries": len(entries), "characters": 0, "controls": 0, "padding_words": 0, "space_characters": 0}
    for entry in entries:
        events = tokenize(entry, path)
        blob, stats = encode_events(events)
        if decode_events(blob) != semantic_events(events):
            raise AssertionError(f"{path}: entry {entry.index}: semantic round trip failed")
        encoded.append(blob)
        for key, value in stats.items():
            totals[key] += value
    return location_index, entries, encoded, totals


def patch_location(source: bytes, location: Location, entries: list[Entry], encoded: list[bytes]) -> tuple[bytes, int]:
    if len(entries) != location.pointer_count:
        raise EncodingError(
            f"location {location.index}: {len(entries)} entries but {location.pointer_count} pointer slots"
        )
    payload = b"".join(encoded)
    if len(payload) > location.capacity:
        raise EncodingError(
            f"location {location.index}: encoded payload {len(payload)} exceeds "
            f"text capacity {location.capacity} by {len(payload) - location.capacity} bytes"
        )
    output = bytearray(source)
    offset = location.text_start
    for index, blob in enumerate(encoded):
        relative_words = (offset - location.text_start) // 2
        output[location.ptr_start + index * 2:location.ptr_start + index * 2 + 2] = struct.pack(">H", relative_words)
        output[offset:offset + len(blob)] = blob
        offset += len(blob)
    # Preserve the inaccessible remainder of the source text block byte-for-byte.
    return bytes(output), len(payload)


def original_entry_lengths(source: bytes, location: Location) -> list[int]:
    offsets = [
        location.text_start + struct.unpack_from(">H", source, location.ptr_start + i * 2)[0] * 2
        for i in range(location.pointer_count)
    ]
    if offsets != sorted(offsets) or any(not location.text_start <= value <= location.text_end_inclusive + 1 for value in offsets):
        raise ValueError(f"location {location.index}: invalid or non-monotonic source pointers")
    ends = offsets[1:] + [location.text_end_inclusive + 1]
    return [end - start for start, end in zip(offsets, ends)]


def changed_bytes(old: bytes, new: bytes) -> list[dict[str, int]]:
    return [{"offset": i, "old": a, "new": b} for i, (a, b) in enumerate(zip(old, new)) if a != b]


def changed_runs(old: bytes, new: bytes) -> list[dict[str, object]]:
    indices = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    if len(old) != len(new):
        raise ValueError("diff inputs must have equal lengths")
    runs = []
    if not indices:
        return runs
    start = previous = indices[0]
    for offset in indices[1:] + [None]:
        if offset is not None and offset == previous + 1:
            previous = offset
            continue
        end = previous + 1
        runs.append({"offset": start, "length": end - start, "old_hex": old[start:end].hex(), "new_hex": new[start:end].hex()})
        if offset is not None:
            start = previous = offset
    return runs


def unsafe_raw_glyph_diagnostics(path: Path) -> list[dict[str, object]]:
    diagnostics = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        for match in RAW_CONTROL_RE.finditer(line):
            code = (int(match.group(1), 16) << 8) | int(match.group(2), 16)
            if code < 0x8000:
                diagnostics.append({
                    "line": line_no, "column": match.start() + 1, "word": f"0x{code:04X}",
                    "source": match.group(0), "context": line[max(0, match.start() - 20):match.end() + 20],
                    "reason": "raw JP glyph word would be misinterpreted as two type-8 codes",
                })
    return diagnostics


def verify_corpus(artifact_dir: Path) -> dict[str, object]:
    source = DEFAULT_EVE.read_bytes()
    if sha256(source) != KNOWN_EVE_SHA256:
        raise ValueError(f"unexpected stable EVE fixture SHA-256: {sha256(source)}")
    locations = read_locations()
    artifact_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = Path("/tmp/rr07_eve_encoding")
    temp_dir.mkdir(parents=True, exist_ok=True)
    files = []
    aggregate = {"entries": 0, "characters": 0, "controls": 0, "padding_words": 0, "space_characters": 0}

    for input_path in catalog_paths(REPO_ROOT / "translated"):
        record: dict[str, object] = {"input": str(input_path), "input_sha256": sha256(input_path.read_bytes())}
        try:
            unsafe = unsafe_raw_glyph_diagnostics(input_path)
            if unsafe:
                record["diagnostics"] = unsafe
            index, entries, encoded, stats = encode_file(input_path)
            location = locations[index]
            first, payload_size = patch_location(source, location, entries, encoded)
            second, repeated_size = patch_location(source, location, entries, encoded)
            if first != second or payload_size != repeated_size:
                raise AssertionError("deterministic repeat mismatch")
            output_path = temp_dir / f"{input_path.stem}.eve.bin"
            output_path.write_bytes(first)
            old_lengths = original_entry_lengths(source, location)
            larger_entries = [
                {"entry": i, "source_line": entries[i].start_line, "original_bytes": old_lengths[i],
                 "encoded_bytes": len(encoded[i]), "excess_bytes": len(encoded[i]) - old_lengths[i]}
                for i in range(len(entries)) if len(encoded[i]) > old_lengths[i]
            ]
            allowed = set(range(location.ptr_start, location.ptr_end + 1)) | set(range(location.text_start, location.text_start + payload_size))
            actual = {entry["offset"] for entry in changed_bytes(source, first)}
            if not actual <= allowed:
                raise AssertionError(f"changes outside pointer/payload regions: {sorted(actual - allowed)[:8]}")
            manifest = {
                "input": str(input_path), "generated_output": str(output_path),
                "source_eve_sha256": KNOWN_EVE_SHA256, "output_sha256": sha256(first),
                "output_size": len(first), "location": index, "payload_size": payload_size,
                "capacity": location.capacity, "unused_capacity": location.capacity - payload_size,
                "entries_larger_than_original_count": len(larger_entries),
                "entries_larger_than_original": larger_entries,
                "changed_byte_count": len(actual), "changed_runs": changed_runs(source, first),
                "diff_scope": {"pointer_start": location.ptr_start, "pointer_end_inclusive": location.ptr_end,
                               "text_start": location.text_start, "written_text_end_exclusive": location.text_start + payload_size},
            }
            manifest_path = artifact_dir / f"{input_path.stem}_diff.json"
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            record.update({"status": "pass", "location": index, "payload_size": payload_size,
                           "capacity": location.capacity, "round_trip": "pass",
                           "deterministic_repeat": "pass", "statistics": stats,
                           "entries_larger_than_original_count": len(larger_entries),
                           "output_sha256": sha256(first), "diff_manifest": str(manifest_path)})
            for key in aggregate:
                aggregate[key] += stats[key]
        except (EncodingError, ValueError) as error:
            record.update({"status": "blocked", "error": str(error)})
        files.append(record)

    summary = {
        "packet": "RR07", "status": "pass-with-documented-source-blocker" if any(x["status"] == "blocked" for x in files) else "pass",
        "source_eve": str(DEFAULT_EVE), "source_eve_size": len(source), "source_eve_sha256": KNOWN_EVE_SHA256,
        "file_count": len(files), "passed_file_count": sum(x["status"] == "pass" for x in files),
        "blocked_file_count": sum(x["status"] == "blocked" for x in files),
        "aggregate_statistics_for_passed_files": aggregate, "self_tests": run_self_tests(), "files": files,
        "runtime_tested": False, "iso_built": False,
    }
    (artifact_dir / "verification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--max-bytes", type=int)
    parser.add_argument("--eve-input", type=Path, help="emit a full EVE copy with this location patched")
    parser.add_argument("--allow-unknown-eve", action="store_true", help="disable the stable EVE SHA-256 assertion")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--verify-corpus", type=Path, metavar="ARTIFACT_DIR")
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(run_self_tests(), indent=2))
        return
    if args.verify_corpus:
        print(json.dumps(verify_corpus(args.verify_corpus.resolve()), indent=2))
        return
    if args.input is None or args.output is None:
        parser.error("input and output are required unless --self-test or --verify-corpus is used")
    input_path, output_path = args.input.resolve(), args.output.resolve()
    if input_path == output_path or (args.eve_input and args.eve_input.resolve() == output_path):
        raise ValueError("refusing in-place modification")

    locations = read_locations()
    index, entries, encoded, totals = encode_file(input_path)
    if index >= len(locations):
        raise ValueError(f"location index {index} is not in game_layout.json")
    location = locations[index]
    payload = b"".join(encoded)
    if args.max_bytes is not None and len(payload) > args.max_bytes:
        raise EncodingError(f"encoded size {len(payload)} exceeds --max-bytes {args.max_bytes}")

    source_sha = None
    if args.eve_input:
        source = args.eve_input.resolve().read_bytes()
        source_sha = sha256(source)
        if not args.allow_unknown_eve and source_sha != KNOWN_EVE_SHA256:
            raise ValueError(f"unexpected EVE SHA-256 {source_sha}; expected {KNOWN_EVE_SHA256}")
        result, payload_size = patch_location(source, location, entries, encoded)
    else:
        result, payload_size = payload, len(payload)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(result)

    report = {
        "input": str(input_path), "output": str(output_path), "mode": "eve" if args.eve_input else "payload",
        "location": index, "entry_count": len(entries), "payload_size": payload_size,
        "capacity": location.capacity, "fits": payload_size <= location.capacity,
        "input_sha256": sha256(input_path.read_bytes()), "source_eve_sha256": source_sha,
        "output_sha256": sha256(result), "statistics": totals,
        "round_trip": "pass", "space_code": CHAR_TO_CODE[" "],
    }
    if args.report:
        args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
        args.report.resolve().write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (EncodingError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(2)
