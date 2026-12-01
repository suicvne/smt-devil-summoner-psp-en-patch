#!/usr/bin/env python3
"""Audit rendered type-8 row widths in Atlas-format EVE translations."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import encode_english_eve as eve
from patch_demon_name_reroute import maximum_name_width


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TRANSLATED = REPO_ROOT / "translated"

# RR14: inserter controls render text at runtime and therefore consume
# visible cells.  Widths are the maximum the patched inserters can draw:
# player name = 8 (NNAME buffer slots), DISTRICT = len("Katsushika"),
# CITY = len("Tokyo"), DNAME = longest name in the RR12 catalog.
INSERTER_WIDTHS = {
    0x8006: 8,   # <LNAME>  (player name, single-name scheme)
    0x8007: 8,   # <FNAME>  (player name, single-name scheme)
    0x8023: 8,   # <NNAME>  (player name)
    0x801B: 10,  # <DISTRICT> "Katsushika"
    0x801C: 5,   # <CITY> "Tokyo"
    0x8019: maximum_name_width(),  # <DNAME>, including complete English names
}


@dataclass(frozen=True)
class LogicalLine:
    file: str
    entry: int
    entry_source_line: int
    source_line: int
    logical_line: int
    length: int
    text: str


def audit_file(path: Path) -> tuple[int, list[LogicalLine]]:
    _, entries = eve.parse_source(path)
    rows: list[LogicalLine] = []
    for entry in entries:
        row_chars: list[str] = []
        row_source_line = entry.start_line
        row_index = 0

        def finish() -> None:
            nonlocal row_chars, row_index
            rows.append(LogicalLine(
                file=str(path), entry=entry.index,
                entry_source_line=entry.start_line,
                source_line=row_source_line,
                logical_line=row_index,
                length=len(row_chars), text="".join(row_chars),
            ))
            row_chars = []
            row_index += 1

        for event in eve.tokenize(entry, path):
            if event.kind == "char":
                if not row_chars:
                    row_source_line = event.line
                row_chars.append(str(event.value))
            elif int(event.value) in (eve.LINE_BREAK, eve.CONTROL_TOKENS["<CLEAR>"]):
                finish()
                row_source_line = event.line + 1
            elif int(event.value) in INSERTER_WIDTHS:
                if not row_chars:
                    row_source_line = event.line
                row_chars.extend("#" * INSERTER_WIDTHS[int(event.value)])
            # Every other control is a standalone zero-cell word.  It neither
            # consumes visible width nor implies a rendered line break.
        finish()
    return len(entries), rows


def audit(paths: list[Path], limit: int) -> dict[str, object]:
    all_rows: list[LogicalLine] = []
    total_entries = 0
    files: list[dict[str, object]] = []
    for path in paths:
        entries, rows = audit_file(path)
        total_entries += entries
        all_rows.extend(rows)
        files.append({
            "file": str(path), "entries": entries,
            "logical_lines": len(rows),
            "maximum_length": max((row.length for row in rows), default=0),
            "violations": sum(row.length > limit for row in rows),
        })
    violations = [row for row in all_rows if row.length > limit]
    return {
        "status": "pass" if not violations else "fail",
        "limit": limit,
        "file_count": len(paths),
        "total_entries": total_entries,
        "total_logical_lines": len(all_rows),
        "maximum_length": max((row.length for row in all_rows), default=0),
        "violation_count": len(violations),
        "grammar": {
            "entry_boundary": "// Ptr: HHHH @ file 0x...",
            "explicit_line_break": "0x8001; encoded by a source newline not consumed as block-control formatting",
            "clear_boundary": "0x8002 resets the rendered dialogue buffer and therefore the row count",
            "visible_cell_rule": "each CHAR_TO_CODE character, including space and punctuation, consumes one cell",
            "zero_cell_controls": "all standalone EVE controls, including named/alias/numeric/raw controls",
        },
        "files": files,
        "logical_lines": [asdict(row) for row in all_rows],
        "violations": [asdict(row) for row in violations],
    }


def first_overflow(path: Path, limit: int):
    """Return the first overflowing entry row and its character events."""
    _, entries = eve.parse_source(path)
    for entry in entries:
        row = []
        for event in eve.tokenize(entry, path):
            if event.kind == "char":
                row.append(event)
            elif int(event.value) in (eve.LINE_BREAK, eve.CONTROL_TOKENS["<CLEAR>"]):
                if len(row) > limit:
                    return entry, row
                row = []
            elif int(event.value) in INSERTER_WIDTHS:
                # One entry per rendered cell, all aliasing the same source
                # event, so indexes stay cell-accurate for choose_break.
                row.extend([event] * INSERTER_WIDTHS[int(event.value)])
        if len(row) > limit:
            return entry, row
    return None


def choose_break(row, limit: int) -> tuple[int, str]:
    """Choose a balanced semantic boundary, returned as a character index."""
    length = len(row)
    rows_needed = math.ceil(length / limit)
    target = round(length / rows_needed)
    spaces = [i for i, event in enumerate(row[:limit + 1]) if event.value == " " and i > 0]
    if spaces:
        # Prefer balance over filling the first row.  This prevents a 41-cell
        # sentence from producing an awkward one-word continuation.
        return min(spaces, key=lambda i: (abs(i - target), -i)), "space"
    punctuation = [
        i + 1 for i, event in enumerate(row[:limit])
        if isinstance(event.value, str) and event.value in ".,;:!?" and i + 1 > 0
    ]
    if punctuation:
        return min(punctuation, key=lambda i: (abs(i - target), -i)), "punctuation"
    index = min(target, limit)
    # Inserter tags occupy several row entries aliasing one source event.
    # A hard-cell break inside that run would insert at the tag's source
    # column: snap back to the run start (break lands before the tag); if
    # the run starts the row, snap forward past it instead so the fix
    # always makes progress.
    while 0 < index < length and row[index] is row[index - 1]:
        index -= 1
    if index == 0:
        index = 1
        while index < length and row[index] is row[index - 1]:
            index += 1
    return index, "hard-cell"


def fix_file(path: Path, limit: int) -> list[dict[str, object]]:
    changes: list[dict[str, object]] = []
    while True:
        found = first_overflow(path, limit)
        if found is None:
            return changes
        entry, row = found
        break_index, kind = choose_break(row, limit)
        before_text = "".join(str(event.value) for event in row)
        if kind == "space":
            event = row[break_index]
            line_index, column_index = event.line - 1, event.column - 1
            replacement = ""
            visible_position = break_index
        else:
            event = row[break_index]
            line_index, column_index = event.line - 1, event.column - 1
            replacement = str(event.value)
            visible_position = break_index

        # Entry line numbers are relative to the entry's own `en` text, so the
        # break is applied to that string and the catalog is rewritten.
        document = eve.load_catalog(path)
        record = document["entries"][entry.index]
        lines = record["en"].split("\n")
        source = lines[line_index]
        if kind == "space":
            if source[column_index] != " ":
                raise AssertionError(f"{path}: entry {entry.index} line {event.line} "
                                     f"column {event.column}: expected breakable space")
            lines[line_index:line_index + 1] = [source[:column_index], source[column_index + 1:]]
        else:
            # Insert before the selected character without consuming it.
            lines[line_index:line_index + 1] = [source[:column_index], source[column_index:]]
        record["en"] = "\n".join(lines)
        eve.save_catalog(path, document)
        result_lengths = [visible_position, len(row) - visible_position - (1 if kind == "space" else 0)]
        changes.append({
            "file": str(path), "entry": entry.index,
            "entry_source_line": entry.start_line,
            "source_line": event.line,
            "original_length": len(row),
            "resulting_lengths_at_insertion": result_lengths,
            "inserted_break_position": visible_position,
            "break_kind": kind,
            "original_text": before_text,
        })


def fix(paths: list[Path], limit: int) -> dict[str, object]:
    changes = []
    for path in paths:
        changes.extend(fix_file(path, limit))
    return {
        "limit": limit, "inserted_break_count": len(changes),
        "changed_file_count": len({change["file"] for change in changes}),
        "changes": changes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="*")
    parser.add_argument("--translated-dir", type=Path, default=DEFAULT_TRANSLATED)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--json", type=Path, dest="json_path")
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--changes-json", type=Path)
    args = parser.parse_args()
    paths = [path.resolve() for path in args.paths]
    if not paths:
        paths = eve.catalog_paths(args.translated_dir.resolve())
    if args.fix:
        changes = fix(paths, args.limit)
        if args.changes_json:
            args.changes_json.resolve().parent.mkdir(parents=True, exist_ok=True)
            args.changes_json.resolve().write_text(json.dumps(changes, indent=2) + "\n", encoding="utf-8")
        print(f"inserted {changes['inserted_break_count']} breaks in {changes['changed_file_count']} files")
    report = audit(paths, args.limit)
    if args.json_path:
        args.json_path.resolve().parent.mkdir(parents=True, exist_ok=True)
        args.json_path.resolve().write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for row in report["violations"]:
        print(
            f"{row['file']}:{row['source_line']}: entry {row['entry']} "
            f"logical-line {row['logical_line']} length {row['length']}: {row['text']!r}"
        )
    print(
        f"{report['status']}: {report['file_count']} files, {report['total_entries']} entries, "
        f"{report['total_logical_lines']} logical lines, maximum {report['maximum_length']}, "
        f"{report['violation_count']} violations"
    )
    raise SystemExit(0 if report["status"] == "pass" else 1)


if __name__ == "__main__":
    try:
        main()
    except (eve.EncodingError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(2)
