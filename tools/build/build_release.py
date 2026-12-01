#!/usr/bin/env python3
"""One-command release build from a clean checkout.

`build_iso.py` needs two kinds of local state that git never carries:

* `game-data/*.bin`: unmodified archives extracted from the base ISO;
* a sprite workspace, meaning `translated/sprites/manifest.json` plus a PNG for
  every MIG sheet. Those sheets are retail art, so the repository keeps only
  pixel patches for the hand-edited ones (`translated/sprite-patches/`).

This wrapper rebuilds both from the base ISO and then runs the normal builder:

1. extract any missing `game-data/*.bin` from the base ISO;
2. build a text/font-only stage-1 ISO, with no sprites;
3. extract every sheet from that ISO into a temporary sprite workspace;
4. apply the tracked sprite patches to it;
5. build the final ISO and its xdelta with that workspace and the documented
   pixel-overflow baseline.

Sprite editing:

* `--init-sprite-workspace` installs the step-4 workspace into
  `translated/sprites/` (gitignored). Later builds use it directly and skip
  steps 2-4.
* `--export-sprite-patches` diffs that workspace against fresh baselines,
  rewrites `translated/sprite-patches/`, and stops. Commit those patches.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import json
import shutil
import subprocess
import tempfile

import base_files
import iso9660
import sprite_patches


REPO_ROOT = base_files.REPO_ROOT
BUILD_ISO = Path(__file__).resolve().parent / "build_iso.py"
SPRITE_PIPELINE = REPO_ROOT / "tools/patchers/sprite_pipeline.py"
OVERFLOW_BASELINE = Path(__file__).resolve().parent / "pixel_overflow_baseline.json"
WORKSPACE = REPO_ROOT / "translated/sprites"
GAME_DATA = {
    "eve_files.bin": "/PSP_GAME/USRDIR/flwdat/eve_files.bin",
    "regdata.bin": "/PSP_GAME/USRDIR/regdata.bin",
    "datapack.bin": "/PSP_GAME/USRDIR/datapack.bin",
    "statusw.bin": "/PSP_GAME/USRDIR/statusw.bin",
}


def run(*args: object) -> None:
    command = [sys.executable, *map(str, args)]
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True, cwd=REPO_ROOT)


def prepare_game_data() -> None:
    base_files.require(base_files.BASE_ISO)
    base_files.require(base_files.SOURCE_EBOOT)
    index = iso9660.index_iso(base_files.BASE_ISO)
    for name, iso_path in GAME_DATA.items():
        target = REPO_ROOT / "game-data" / name
        if target.exists():
            continue
        record = iso9660.lookup(index, iso_path)
        with base_files.BASE_ISO.open("rb") as stream:
            stream.seek(record["lba"] * 2048)
            data = stream.read(record["size"])
        if len(data) != record["size"]:
            raise ValueError(f"short read extracting {iso_path}")
        target.write_bytes(data)
        print(f"extracted {iso_path} -> {target.relative_to(REPO_ROOT)}")


def has_workspace() -> bool:
    return (WORKSPACE / "manifest.json").exists()


def extract_baselines(temp: Path, title: list[str]) -> Path:
    """Steps 2-3: a text-only build, then every sheet extracted from it."""
    empty = temp / "no-sprites"
    empty.mkdir()
    stage1 = temp / "stage1.iso"
    run(BUILD_ISO, "--output", stage1, "--work-dir", temp / "stage1-work",
        "--report", temp / "stage1-work/verification.json", "--sprites-dir", empty,
        "--pixel-overflow-baseline", OVERFLOW_BASELINE, "--no-xdelta",
        "--release-note", temp / "stage1-release.json", *title)
    sprites = temp / "sprites"
    run(SPRITE_PIPELINE, "extract", "--iso", stage1, "--output", sprites)
    return sprites


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "build-out/smtds-en.iso",
                        help="final ISO path; its .xdelta and -release.json land alongside")
    parser.add_argument("--title", help="override translated/launcher_title.json display title")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--init-sprite-workspace", action="store_true",
                      help="also install the full patched sprite workspace into translated/sprites for editing")
    mode.add_argument("--export-sprite-patches", action="store_true",
                      help="rewrite translated/sprite-patches from translated/sprites, then stop")
    parser.add_argument("--keep-temp", action="store_true",
                        help="keep the stage-1 ISO and sprite workspace for inspection")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not args.export_sprite_patches:
        raise FileExistsError(f"refusing to overwrite {output}")
    if args.export_sprite_patches and not has_workspace():
        raise FileNotFoundError("no sprite workspace; run with --init-sprite-workspace first")
    if args.init_sprite_workspace and has_workspace():
        raise FileExistsError(f"{WORKSPACE.relative_to(REPO_ROOT)} already holds a sprite workspace")

    prepare_game_data()
    title = ["--title", args.title] if args.title else []
    temp = Path(tempfile.mkdtemp(prefix="smtds_release_"))
    try:
        if args.export_sprite_patches:
            baselines = extract_baselines(temp, title)
            print(json.dumps(sprite_patches.export(WORKSPACE, baselines), indent=2))
            return
        if has_workspace():
            sprites = WORKSPACE
        else:
            sprites = extract_baselines(temp, title)
            applied = sprite_patches.apply(sprites)
            print(f"applied {len(applied)} sprite patch(es): {', '.join(applied)}")
            if args.init_sprite_workspace:
                shutil.copytree(sprites, WORKSPACE, dirs_exist_ok=True)
                sprites = WORKSPACE
                print(f"sprite workspace installed in {WORKSPACE.relative_to(REPO_ROOT)}")
        output.parent.mkdir(parents=True, exist_ok=True)
        work = output.parent / (output.stem + "-work")
        run(BUILD_ISO, "--output", output, "--work-dir", work,
            "--report", work / "verification.json", "--sprites-dir", sprites,
            "--pixel-overflow-baseline", OVERFLOW_BASELINE, *title)
    finally:
        if args.keep_temp:
            print(f"temporary files kept in {temp}")
        else:
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    main()
