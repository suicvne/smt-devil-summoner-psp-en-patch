#!/usr/bin/env python3
"""Ensure a space separates inserter tags from adjacent visible text.

The RR14/RR11 runtime tests showed lines like "Nice to meet you<NNAME>," and
"Tokyo City?<CITY> is nice" rendering as "meet youMIKE," / "City?Tokyo" --
the tag expands to rendered text, so the source must include the space just
as it would around a literal word.  This pass inserts a space between a tag
and any directly adjacent letter/digit, and after sentence punctuation that
directly precedes a tag.  Idempotent.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import re
from pathlib import Path

import encode_english_eve as eve

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TRANSLATED = REPO_ROOT / "translated"

TAG = r"<(?:NNAME|FNAME|LNAME|DNAME|DISTRICT|CITY)>"
RULES = (
    (re.compile(rf"([A-Za-z0-9])({TAG})"), r"\1 \2"),
    (re.compile(rf"([.,;:!?])({TAG})"), r"\1 \2"),
    (re.compile(rf"({TAG})([A-Za-z0-9])"), r"\1 \2"),
)


def fix_text(text: str) -> tuple[str, int]:
    total = 0
    for pattern, replacement in RULES:
        text, n = pattern.subn(replacement, text)
        total += n
    return text, total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="*")
    parser.add_argument("--translated-dir", type=Path, default=DEFAULT_TRANSLATED)
    args = parser.parse_args()
    paths = [p.resolve() for p in args.paths]
    if not paths:
        paths = eve.catalog_paths(args.translated_dir.resolve())
    grand = 0
    for path in paths:
        document = eve.load_catalog(path)
        n = 0
        for record in document["entries"]:
            # Only the English side is rewritten; `jp` is untouched provenance.
            record["en"], count = fix_text(record["en"])
            n += count
        if n:
            eve.save_catalog(path, document)
            print(f"{path.name}: {n} spaces inserted")
        grand += n
    print(f"total: {grand} spaces inserted across {len(paths)} files")


if __name__ == "__main__":
    main()
