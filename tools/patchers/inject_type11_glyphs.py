#!/usr/bin/env python3
"""Inject Latin punctuation glyphs into datapack section 0009.

section_0009 (sprite_type=9, page=0 of glyph_draw_helper) already has Latin
A-Z/a-z/0-9 at UV indices 1-62.  UV indices 63-74 are occupied by Japanese
glyphs that are never displayed in the EN path.  This tool overwrites those
cells with Latin punctuation rendered from a system serif font, using the same
grayscale palette indices (0,3-10) as the existing Latin glyphs.

UV layout (16-wide cells, 16 cells per row):
  63=.  64=!  65=,  66=?  67='  68=:  69=-  70="  71=>  72=(  73=)  74=/
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import hashlib
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


REPO_ROOT = Path(__file__).resolve().parents[2]

import archive  # noqa: E402
import mig      # noqa: E402

SECTION_INDEX = 9
CELL_W = 16
CELL_H = 16
COLS = 16  # 256 / 16

# UV index → character to render (None = hand-drawn in _render_glyph)
PUNCTUATION: dict[int, str | None] = {
    63: None, 64: "!", 65: None, 66: "?", 67: "'",
    68: ":", 69: None, 70: '"', 71: ">", 72: "(", 73: ")", 74: "/",
}
# Manual glyphs: period, comma, and hyphen are baseline-anchored shapes that
# the font renderer centers incorrectly, so we hand-draw them.
_DOT = [0, 0, 0, 0, 0, 0, 0, 10, 10, 0, 0, 0, 0, 0, 0, 0]
_MANUAL_GLYPHS: dict[int, list[list[int]]] = {
    # period — 2-wide dot at rows 12-13 (baseline)
    63: (
        [[0] * CELL_W] * 12
        + [_DOT, _DOT]
        + [[0] * CELL_W] * 2
    ),
    # comma — 2-wide dot at rows 11-12 with a 1-pixel descender tail at row 13
    65: (
        [[0] * CELL_W] * 11
        + [_DOT, _DOT]
        + [[0, 0, 0, 0, 0, 0, 0, 10, 0, 0, 0, 0, 0, 0, 0, 0]]
        + [[0] * CELL_W] * 2
    ),
    # hyphen — 10-pixel-wide horizontal bar centered vertically
    69: (
        [[0] * CELL_W] * 6
        + [[0, 0, 0, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 0, 0, 0]] * 2
        + [[0] * CELL_W] * 7
    ),
}

# Palette indices used by the existing Latin glyphs (grayscale ramp, 0=transparent).
# palette[0]=transparent, palette[3..10]=gray ramp (dim→bright), palette[11]=white.
TRANSPARENT_IDX = 0
OPAQUE_IDXS = [3, 4, 5, 6, 7, 8, 9, 10]  # brightest glyph body is index 10

# Prefer NewYork (Apple modern serif, designed for readability at small sizes).
# Fall back to Times or Georgia if unavailable.
_FONT_CANDIDATES = [
    "/System/Library/Fonts/NewYork.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    "/System/Library/Fonts/Times.ttc",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
]

_RENDER_SIZE = 22   # pt – rendered at native cell size; tweak if glyphs clip
_RENDER_OFFSET_Y = 0  # baseline nudge


def _find_font() -> ImageFont.FreeTypeFont:
    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, _RENDER_SIZE)
    raise RuntimeError("no suitable serif font found; install Times New Roman or NewYork")


def _alpha_to_palette_index(alpha: int) -> int:
    """Map a 0-255 alpha value to the section_0009 palette ramp."""
    if alpha < 8:
        return TRANSPARENT_IDX
    # Map [8,255] → indices 3..10 (8 steps, clamped to brightest for alpha>200)
    step = (alpha - 8) * len(OPAQUE_IDXS) // (256 - 8)
    return OPAQUE_IDXS[min(step, len(OPAQUE_IDXS) - 1)]


def _render_glyph(char: str | None, font: ImageFont.FreeTypeFont) -> list[list[int]]:
    """Render one character to a 16×16 grid of palette indices."""
    # Render white-on-transparent at 4× for better anti-aliasing of thin strokes.
    scale = 4
    w, h = CELL_W * scale, CELL_H * scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Use a slightly larger font at this scale for thin chars.
    big_font = ImageFont.truetype(font.path, _RENDER_SIZE * scale // 2)

    # Measure and center the glyph.
    bbox = big_font.getbbox(char)
    glyph_w = bbox[2] - bbox[0]
    glyph_h = bbox[3] - bbox[1]
    x = (w - glyph_w) // 2 - bbox[0]
    y = (h - glyph_h) // 2 - bbox[1] + _RENDER_OFFSET_Y * scale

    draw.text((x, y), char, font=big_font, fill=(255, 255, 255, 255))

    # Downsample to CELL_W × CELL_H.
    small = img.resize((CELL_W, CELL_H), Image.Resampling.LANCZOS).convert("RGBA")
    pixels = small.load()

    rows: list[list[int]] = []
    for py in range(CELL_H):
        row: list[int] = []
        for px in range(CELL_W):
            alpha = pixels[px, py][3]
            row.append(_alpha_to_palette_index(alpha))
        rows.append(row)
    return rows


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inject(source: Path, output: Path, artifacts_dir: Path) -> dict:
    source_bytes = source.read_bytes()
    font = _find_font()

    with tempfile.TemporaryDirectory(prefix="rr_type11_") as tmp_name:
        tmp = Path(tmp_name)
        original_dir = tmp / "original"
        decoded_dir = tmp / "decoded"
        archive.extract(source, original_dir)

        # Verify lossless roundtrip before editing.
        rt_path = tmp / "roundtrip.bin"
        archive.pack(original_dir, rt_path)
        if rt_path.read_bytes() != source_bytes:
            raise AssertionError("archive roundtrip is not byte-identical")

        section_path = original_dir / f"section_{SECTION_INDEX:04d}.mig"
        original_section = section_path.read_bytes()
        texture = mig.decode(original_section)
        if (texture["width"], texture["height"]) != (256, 256):
            raise ValueError("section_0009 is not 256×256")

        indices = bytearray(texture["indices"])
        stride = texture["stride"]

        glyph_log: list[dict] = []
        for uv_idx, char in sorted(PUNCTUATION.items()):  # type: ignore[assignment]
            col = uv_idx % COLS
            row = uv_idx // COLS
            u = col * CELL_W
            v = row * CELL_H

            if u + CELL_W > 256 or v + CELL_H > 256:
                raise ValueError(f"UV {uv_idx} out of bounds: U={u},V={v}")

            if uv_idx in _MANUAL_GLYPHS:
                pixel_grid = _MANUAL_GLYPHS[uv_idx]
            else:
                pixel_grid = _render_glyph(char, font)
            for py, prow in enumerate(pixel_grid):
                start = (v + py) * stride + u
                indices[start:start + CELL_W] = bytes(prow)

            non_zero = sum(1 for prow in pixel_grid for p in prow if p != 0)
            glyph_log.append({"uv": uv_idx, "char": char, "non_zero_pixels": non_zero})

        # Re-encode and pack.
        patched_section = _replace_index_buffer(original_section, bytes(indices), texture)
        if len(patched_section) != len(original_section):
            raise AssertionError("MIG section size changed after injection")
        section_path.write_bytes(patched_section)

        output.parent.mkdir(parents=True, exist_ok=True)
        archive.pack(original_dir, output)
        patched_bytes = output.read_bytes()
        if len(patched_bytes) != len(source_bytes):
            raise AssertionError("archive size changed after type-11 injection")

        # Verify round-trip from final packed archive.
        archive.extract(output, decoded_dir)
        decoded_section = (decoded_dir / f"section_{SECTION_INDEX:04d}.mig").read_bytes()
        if decoded_section != patched_section:
            raise AssertionError("packed section_0009 differs from injected section")

    # Save preview.
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    _save_preview(patched_bytes, artifacts_dir)

    report = {
        "section_index": SECTION_INDEX,
        "source_sha256": sha256(source_bytes),
        "output_sha256": sha256(patched_bytes),
        "glyphs": glyph_log,
    }
    (artifacts_dir / "verification.json").write_text(json.dumps(report, indent=2))
    return report


def _replace_index_buffer(template: bytes, new_indices: bytes, texture: dict) -> bytes:
    layout = mig.parse_layout(template)
    swizzled = mig.reswizzle(new_indices, layout["stride"], layout["height"])
    if len(swizzled) != layout["pixel_size"]:
        raise AssertionError("replacement index buffer wrong size")
    out = bytearray(template)
    start = layout["mig_start"] + layout["pixel_offset"]
    out[start:start + layout["pixel_size"]] = swizzled
    return bytes(out)


def _save_preview(packed_bytes: bytes, out_dir: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        src = tmp_path / "dp.bin"
        src.write_bytes(packed_bytes)
        sections = tmp_path / "sections"
        archive.extract(src, sections)
        tex = mig.decode((sections / f"section_{SECTION_INDEX:04d}.mig").read_bytes())

    palette = tex["palette"]
    indices = tex["indices"]
    stride = tex["stride"]
    img = Image.new("RGBA", (256, 256))
    img.putdata([palette[i] for row_y in range(256)
                 for i in indices[row_y * stride:row_y * stride + 256]])

    # Strip showing only the injected cells (UV 63-74)
    SCALE = 6
    n = len(PUNCTUATION)
    strip = Image.new("RGBA", (n * CELL_W * SCALE, CELL_H * SCALE), (40, 40, 40, 255))
    for i, (uv_idx, char) in enumerate(sorted(PUNCTUATION.items())):
        col, row = uv_idx % COLS, uv_idx // COLS
        u, v = col * CELL_W, row * CELL_H
        cell = img.crop((u, v, u + CELL_W, v + CELL_H))
        strip.paste(cell.resize((CELL_W * SCALE, CELL_H * SCALE), Image.Resampling.NEAREST),
                    (i * CELL_W * SCALE, 0))
    strip.save(out_dir / "type11_punct_preview.png")
