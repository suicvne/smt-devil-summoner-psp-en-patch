#!/usr/bin/env python3
"""Turn a built candidate ISO into the one distributable artifact: an xdelta patch.

Only the patch is ever distributable -- it carries no game data on its own and
is useless without the player's own legally-obtained JP image.  The ISO itself
stays in gitignored `build-out/`.

A patch that does not apply cleanly is worse than no patch, so `write_patch`
always decodes its own output against the base image and checks the result
hashes back to the ISO it was built from.  An unverified patch is never
returned.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

XDELTA = "xdelta3"
# Source-window budget. It must exceed the base image or xdelta3 falls back to
# a sliding window and the patch balloons.
SOURCE_WINDOW = 512 * 1024 * 1024


class ReleaseError(RuntimeError):
    pass


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_xdelta() -> str:
    found = shutil.which(XDELTA)
    if not found:
        raise ReleaseError(
            f"{XDELTA} is not on PATH; install it (brew install xdelta) or pass --no-xdelta")
    return found


def encode_command(base_iso: Path, output_iso: Path, patch_path: Path) -> list[str]:
    return [XDELTA, "-e", "-9", "-f", "-B", str(SOURCE_WINDOW),
            "-s", str(base_iso), str(output_iso), str(patch_path)]


def decode_command(base_iso: Path, patch_path: Path, destination: Path) -> list[str]:
    return [XDELTA, "-d", "-f", "-B", str(SOURCE_WINDOW),
            "-s", str(base_iso), str(patch_path), str(destination)]


def _run(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise ReleaseError(
            f"{' '.join(command)} failed ({result.returncode}): "
            f"{result.stderr.strip() or result.stdout.strip()}")


def write_patch(base_iso: Path, output_iso: Path, patch_path: Path) -> dict:
    """Encode, then decode the patch back and prove it reproduces the ISO."""
    require_xdelta()
    expected = file_sha256(output_iso)
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    command = encode_command(base_iso, output_iso, patch_path)
    _run(command)

    with tempfile.TemporaryDirectory(prefix="xdelta_verify_") as temp:
        replayed = Path(temp) / "replayed.iso"
        _run(decode_command(base_iso, patch_path, replayed))
        actual = file_sha256(replayed)
        if actual != expected:
            patch_path.unlink(missing_ok=True)
            raise ReleaseError(
                f"patch does not reproduce the candidate ISO: applying it to the base "
                f"image yielded {actual}, expected {expected}; patch discarded")

    return {
        "patch": str(patch_path),
        "patch_size": patch_path.stat().st_size,
        "patch_sha256": file_sha256(patch_path),
        "command": " ".join(command),
        "round_trip": {
            "status": "pass",
            "reproduced_sha256": expected,
            "note": "patch was decoded against the base image and hashed back to the candidate ISO",
        },
    }


def changed_extents(base_regions: list[dict], output_regions: list[dict],
                    names: dict[int, str]) -> list[dict]:
    """Which regions the build actually rewrote, keyed by start offset.

    `names` must cover the sprite/launcher writes as well as the five main
    extents, or a real changed region shows up in the release note as
    "unnamed", which tells a reader nothing.
    """
    named = dict(names)
    changed = []
    for before, after in zip(base_regions, output_regions):
        if before["sha256"] == after["sha256"]:
            continue
        changed.append({
            "name": named.get(before["start"], "unnamed"),
            "start": before["start"],
            "end_exclusive": before["end_exclusive"],
            "size": before["end_exclusive"] - before["start"],
            "base_sha256": before["sha256"],
            "output_sha256": after["sha256"],
        })
    return changed


def write_release_note(path: Path, *, base_iso: Path, base_sha256: str,
                       output_iso: Path, output_sha256: str,
                       manifest_path: Path, extents: list[dict],
                       patch: dict | None) -> dict:
    """Everything needed to reproduce or audit this build, in one file."""
    note = {
        "schema": "release-note/1",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_iso": {"path": str(base_iso), "sha256": base_sha256},
        "output_iso": {"path": str(output_iso), "sha256": output_sha256},
        "translation_manifest": {
            "path": str(manifest_path),
            "sha256": file_sha256(manifest_path),
        },
        "changed_extents": extents,
        "patch": patch,
        "distribution": (
            "Only the .xdelta is distributable. It contains no game data and "
            "requires the player's own legally-obtained JP image."
        ),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(note, indent=2) + "\n", encoding="utf-8")
    return note
