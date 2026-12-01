#!/usr/bin/env python3
"""Pixel patches for hand-edited sprite sheets.

Edited sheets are mostly retail art, so the repository never stores them
whole. Each edit is kept as a patch against the baseline sheet that the
sprite pipeline extracts from a text-only build:

    translated/sprite-patches/manifest.json
    translated/sprite-patches/<archive>/section_NNNN.overlay.png
    translated/sprite-patches/<archive>/section_NNNN.mask.png

`overlay` holds the edited RGBA value of every changed pixel and transparent
black everywhere else. `mask` is 1-bit, set exactly where a pixel changed; it is
needed because an edited pixel may itself be transparent black. The manifest
records the baseline and result RGBA hashes, so applying a patch to a different
baseline, or getting a different result, fails instead of shipping bad art.

`tools/build/build_release.py` applies these patches and can export them from
a local editing workspace (`--export-sprite-patches`).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import hashlib
import json

from PIL import Image


FORMAT = "sprite-patch/1"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATCHES = REPO_ROOT / "translated/sprite-patches"
CLEAR = (0, 0, 0, 0)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_rgba(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGBA")


def pixels(image: Image.Image):
    # Pillow 12 deprecates getdata() in favour of get_flattened_data().
    flat = getattr(image, "get_flattened_data", None)
    return flat() if flat else image.getdata()


def diff(baseline: Image.Image, edited: Image.Image) -> tuple[Image.Image, Image.Image, int]:
    if baseline.size != edited.size:
        raise ValueError(f"sprite dimensions changed: {baseline.size} -> {edited.size}")
    overlay = Image.new("RGBA", edited.size, CLEAR)
    mask = Image.new("1", edited.size, 0)
    changed = 0
    width = edited.width
    for index, (old, new) in enumerate(zip(pixels(baseline), pixels(edited))):
        if old != new:
            xy = (index % width, index // width)
            overlay.putpixel(xy, new)
            mask.putpixel(xy, 1)
            changed += 1
    return overlay, mask, changed


def patch(baseline: Image.Image, overlay: Image.Image, mask: Image.Image) -> Image.Image:
    if not baseline.size == overlay.size == mask.size:
        raise ValueError("patch dimensions do not match the baseline")
    result = baseline.copy()
    result.paste(overlay, (0, 0), mask)
    return result


def export(workspace: Path, baselines: Path, out: Path = DEFAULT_PATCHES) -> dict:
    """Write a patch for every PNG in `workspace` that differs from `baselines`.

    The previous patch set is replaced, so a sheet reverted to its baseline
    loses its patch.
    """
    entries = []
    pending = []
    for edited_path in sorted(workspace.rglob("*")):
        if edited_path.suffix.lower() != ".png":
            continue
        relative = edited_path.relative_to(workspace)
        baseline_path = baselines / relative
        if not baseline_path.exists():
            raise FileNotFoundError(f"no baseline for {relative}")
        baseline, edited = load_rgba(baseline_path), load_rgba(edited_path)
        overlay, mask, changed = diff(baseline, edited)
        if not changed:
            continue
        stem = relative.with_suffix("")
        entry = dict(png=relative.as_posix(), width=edited.width, height=edited.height,
                     overlay=f"{stem.as_posix()}.overlay.png", mask=f"{stem.as_posix()}.mask.png",
                     changed_pixels=changed,
                     baseline_rgba_sha256=sha(baseline.tobytes()),
                     result_rgba_sha256=sha(edited.tobytes()))
        entries.append(entry)
        pending.append((entry, overlay, mask))
    if out.exists():
        for old in out.rglob("*"):
            if old.is_file() and (old.suffix.lower() == ".png" or old.name == "manifest.json"):
                old.unlink()
    for entry, overlay, mask in pending:
        for key, image in (("overlay", overlay), ("mask", mask)):
            path = out / entry[key]
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path, format="PNG", optimize=True)
    manifest = dict(format=FORMAT,
                    _comment=["Pixel patches for hand-edited sprite sheets; see tools/patchers/sprite_patches.py.",
                              "Regenerate with: python tools/build/build_release.py --export-sprite-patches"],
                    patches=entries)
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return dict(status="exported", patches=len(entries), output=str(out),
                changed_pixels={entry["png"]: entry["changed_pixels"] for entry in entries})


def load_manifest(patches: Path = DEFAULT_PATCHES) -> dict:
    manifest = json.loads((patches / "manifest.json").read_text())
    if manifest.get("format") != FORMAT:
        raise ValueError("unsupported sprite patch manifest")
    return manifest


def apply(workspace: Path, patches: Path = DEFAULT_PATCHES) -> list[str]:
    """Patch the baseline PNGs in an extracted sprite workspace, in place."""
    if not (patches / "manifest.json").exists():
        return []
    applied = []
    for entry in load_manifest(patches)["patches"]:
        target = workspace / entry["png"]
        if not target.exists():
            raise FileNotFoundError(f"sprite patch {entry['png']} has no extracted baseline")
        baseline = load_rgba(target)
        if sha(baseline.tobytes()) != entry["baseline_rgba_sha256"]:
            raise ValueError(f"{entry['png']}: baseline differs from the one this patch was made against")
        overlay = load_rgba(patches / entry["overlay"])
        with Image.open(patches / entry["mask"]) as mask_image:
            mask = mask_image.convert("1")
        result = patch(baseline, overlay, mask)
        if sha(result.tobytes()) != entry["result_rgba_sha256"]:
            raise ValueError(f"{entry['png']}: patched sheet does not match the recorded result")
        result.save(target, format="PNG")
        applied.append(entry["png"])
    return applied


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    export_cmd = sub.add_parser("export", help="diff an edited workspace against extracted baselines")
    export_cmd.add_argument("--workspace", type=Path, required=True)
    export_cmd.add_argument("--baselines", type=Path, required=True)
    export_cmd.add_argument("--out", type=Path, default=DEFAULT_PATCHES)
    apply_cmd = sub.add_parser("apply", help="patch the baselines in an extracted workspace in place")
    apply_cmd.add_argument("--workspace", type=Path, required=True)
    apply_cmd.add_argument("--patches", type=Path, default=DEFAULT_PATCHES)
    args = parser.parse_args()
    if args.command == "export":
        result = export(args.workspace, args.baselines, args.out)
    else:
        result = dict(applied=apply(args.workspace, args.patches))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
