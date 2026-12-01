#!/usr/bin/env python3
"""Validate the inline control tags carried in the translation catalogs.

Control tags stay readable inline (`<PAUSE>`, `<CLEAR>`, `<NNAME>`, raw
`<$HH><$HH>` words) rather than being lifted into structured fields, so this
audit is what keeps them honest.  The encoder already rejects an unknown tag --
`<` is not a printable glyph -- but it fails on the first one; this reports
every problem in the corpus at once, plus the classes the encoder accepts but
that still render wrongly.

Checks:
Violations (exit status 2):
  unknown-tag        `<WORD>` that is not a known control token
  text-after-end     text or controls following `<END>`, which never render
  unsafe-raw-word    raw `<$HH><$HH>` below 0x8000; packs as two glyph codes
  fused-inserter     inserter tag touching a letter/digit with no space

Notices (reported, but not failures) describe shapes the retail JP data also
has, which the encoder handles:
  missing-end        no explicit terminator; the encoder appends one
  padded-end         `<END>` repeated as trailing padding
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import json
import re

import base_files
import encode_english_eve as eve
import patch_eboot_fixed_messages as fixed

REPO_ROOT = base_files.REPO_ROOT
TRANSLATED_DIR = REPO_ROOT / "translated"

TAG_RE = re.compile(r"<([^<>]*)>")
INSERTERS = ("NNAME", "FNAME", "LNAME", "DNAME", "DISTRICT", "CITY")
FUSED_RE = re.compile(
    rf"(?:[A-Za-z0-9](?:<(?:{'|'.join(INSERTERS)})>)|(?:<(?:{'|'.join(INSERTERS)})>)[A-Za-z0-9])")

KNOWN_TAGS = set(eve.CONTROL_TOKENS) | set(eve.CONTROL_ALIASES)


def known_tag(body: str) -> bool:
    """`body` is the text between angle brackets."""
    if f"<{body}>" in KNOWN_TAGS:
        return True
    return bool(re.fullmatch(r"\$[0-9A-Fa-f]{2}", body))


# What may legitimately trail a terminator: further terminators and whitespace.
TRAILING_PAD_RE = re.compile(r"(?:\s|<END>|\[END\])*\Z")


def check_text(text: str, where: dict) -> tuple[list[dict], list[dict]]:
    """Return (violations, notices) for one entry's text."""
    findings: list[dict] = []
    notices: list[dict] = []

    def add(kind: str, detail: str) -> None:
        findings.append({**where, "check": kind, "detail": detail})

    def note(kind: str, detail: str) -> None:
        notices.append({**where, "check": kind, "detail": detail})

    for match in TAG_RE.finditer(text):
        if not known_tag(match.group(1)):
            add("unknown-tag", f"{match.group(0)!r} at offset {match.start()}")

    for match in eve.RAW_CONTROL_RE.finditer(text):
        word = (int(match.group(1), 16) << 8) | int(match.group(2), 16)
        if word < 0x8000:
            add("unsafe-raw-word", f"0x{word:04X} would pack as two glyph codes")

    end = re.search(r"<END>|\[END\]", text)
    if end is None:
        note("missing-end", "entry has no explicit terminator")
    else:
        trailing = text[end.end():]
        if TRAILING_PAD_RE.fullmatch(trailing):
            if trailing.strip():
                note("padded-end", f"{trailing.strip()[:40]!r} pads the terminator")
        else:
            add("text-after-end", f"{trailing.strip()[:60]!r} follows the terminator")

    for match in FUSED_RE.finditer(text):
        add("fused-inserter", f"{match.group(0)!r} at offset {match.start()}")

    return findings, notices


def audit(translated_dir: Path = TRANSLATED_DIR) -> dict:
    findings: list[dict] = []
    notices: list[dict] = []
    tag_counts: dict[str, int] = {}
    entry_count = 0

    def count_tags(text: str) -> None:
        for match in TAG_RE.finditer(text):
            tag = match.group(0)
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    for path in eve.catalog_paths(translated_dir):
        _, entries = eve.parse_source(path)
        for entry in entries:
            entry_count += 1
            count_tags(entry.text)
            entry_findings, entry_notices = check_text(
                entry.text, {"file": path.name, "entry": entry.index})
            findings.extend(entry_findings)
            notices.extend(entry_notices)

    messages_path = translated_dir / "eboot/fixed_messages.json"
    if messages_path.is_file():
        for index, text in sorted(fixed.parse_translation_file(messages_path).items()):
            entry_count += 1
            count_tags(text)
            # Fixed-message records are single strings terminated by the
            # encoder, so an explicit <END> is not required there.
            record_findings, record_notices = check_text(
                text, {"file": messages_path.name, "entry": index})
            findings.extend(record_findings)
            notices.extend(note for note in record_notices
                           if note["check"] != "missing-end")

    return {
        "audit": "control-tags",
        "entries_checked": entry_count,
        "tag_histogram": dict(sorted(tag_counts.items(), key=lambda kv: -kv[1])),
        "violation_count": len(findings),
        "violations_by_check": {
            check: sum(1 for finding in findings if finding["check"] == check)
            for check in sorted({finding["check"] for finding in findings})
        },
        "violations": findings,
        "notice_count": len(notices),
        "notices_by_check": {
            check: sum(1 for note in notices if note["check"] == check)
            for check in sorted({note["check"] for note in notices})
        },
        "notices": notices,
        "status": "pass" if not findings else "fail",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--translated-dir", type=Path, default=TRANSLATED_DIR)
    parser.add_argument("--json", type=Path, dest="json_path")
    parser.add_argument("--limit", type=int, default=40, help="violations printed")
    args = parser.parse_args()
    report = audit(args.translated_dir.resolve())
    if args.json_path:
        args.json_path.resolve().parent.mkdir(parents=True, exist_ok=True)
        args.json_path.resolve().write_text(json.dumps(report, indent=2) + "\n",
                                            encoding="utf-8")
    for finding in report["violations"][:args.limit]:
        print(f"{finding['file']}: entry {finding['entry']}: "
              f"{finding['check']}: {finding['detail']}")
    remaining = report["violation_count"] - args.limit
    if remaining > 0:
        print(f"... and {remaining} more")
    print(f"{report['entries_checked']} entries checked, "
          f"{report['violation_count']} violations "
          f"({report['notice_count']} notices): {report['status']}")
    if report["notices_by_check"]:
        print(f"notices: {report['notices_by_check']}")
    if report["status"] != "pass":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
