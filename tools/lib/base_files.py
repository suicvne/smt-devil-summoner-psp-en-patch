#!/usr/bin/env python3
"""Where the original game lives, and how it is laid out.

Two things used to be scattered and hard to find:

* the player's copy of the retail files, which are not in the repository and
  never will be -- they live in the gitignored drop-folder `smtds-psp-base/`;
* the layout of those files -- ISO extents, dialogue-location addresses, and
  expected hashes -- which was split between hardcoded constants in the build
  script and a loose pipe-delimited text file.

Both now resolve through here, backed by `game_layout.json` at the repo root.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
BASE_DIR = REPO_ROOT / "smtds-psp-base"
REFERENCE_DIR = BASE_DIR / "reference"
LAYOUT_PATH = REPO_ROOT / "game_layout.json"

LAYOUT = json.loads(LAYOUT_PATH.read_text(encoding="utf-8"))

BASE_ISO = BASE_DIR / LAYOUT["base_files"]["iso"]["filename"]
SOURCE_EBOOT = BASE_DIR / LAYOUT["base_files"]["eboot"]["filename"]

KNOWN_ISO_SHA256 = LAYOUT["base_files"]["iso"]["sha256"]
KNOWN_EBOOT_SHA256 = LAYOUT["base_files"]["eboot"]["sha256"]
KNOWN_EVE_SHA256 = LAYOUT["eve_files"]["sha256"]


def extent(name: str) -> tuple[int, int]:
    """Return (offset, size) for a named ISO extent the build may rewrite."""
    entry = LAYOUT["iso_extents"][name]
    return int(entry["offset"], 0), int(entry["size"], 0)


def eve_locations() -> list[tuple[int, int, int, int]]:
    """The 21 dialogue locations as (ptr_start, ptr_end, text_start, text_end).

    Array position is the location index and is load-bearing: loc_0000 is
    element 0. `ptr_end` and `text_end` are inclusive byte addresses.
    """
    return [
        (int(row["pointer_start"], 0), int(row["pointer_end"], 0),
         int(row["text_start"], 0), int(row["text_end"], 0))
        for row in LAYOUT["eve_files"]["locations"]
    ]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(path: Path) -> Path:
    """Return `path`, or explain what is missing and how to supply it.

    These files come from the user, so "not found" is a routine condition
    rather than a bug. Say what belongs there instead of surfacing a bare
    FileNotFoundError from deep inside a patcher.
    """
    if path.exists():
        return path
    raise FileNotFoundError(
        f"missing base game file: {path.name}\n"
        f"  expected at: {path}\n"
        f"  see {BASE_DIR / 'README.md'} for the required files and their hashes,\n"
        f"  or pass --base-iso to point at a copy kept elsewhere."
    )
