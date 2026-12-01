#!/usr/bin/env python3
"""Catalog the physical type=8 cells in a decoded section_0008 PNG.

The renderer uses U=(code % 32)*8 and V=(code // 32)*12+220.  Thus the
physical 8x12 cells are numbered 0..95; positive drawable codes are 1..95.
Code 96 would begin at V=256 and is outside the 256px texture.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import csv
import json
from pathlib import Path

from PIL import Image, ImageDraw


CELL_W = 8
CELL_H = 12
COLS = 32
BASE_V = 220
PHYSICAL_CELLS = 96


def bounds(slot: int) -> tuple[int, int, int, int]:
    x = (slot % COLS) * CELL_W
    y = BASE_V + (slot // COLS) * CELL_H
    return x, y, x + CELL_W, y + CELL_H


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, help="decoded 256x256 RGBA PNG")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--scale", type=int, default=8)
    args = parser.parse_args()

    image = Image.open(args.source).convert("RGBA")
    if image.size != (256, 256):
        raise SystemExit(f"expected 256x256 input, got {image.size[0]}x{image.size[1]}")
    if args.scale < 1:
        raise SystemExit("--scale must be positive")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    cells_dir = args.output_dir / "cells"
    cells_dir.mkdir(exist_ok=True)

    records: list[dict[str, int | str | bool]] = []
    sheet = Image.new(
        "RGBA",
        (COLS * CELL_W * args.scale, 3 * CELL_H * args.scale),
        (24, 24, 24, 255),
    )
    draw = ImageDraw.Draw(sheet)

    for slot in range(PHYSICAL_CELLS):
        x0, y0, x1, y1 = bounds(slot)
        cell = image.crop((x0, y0, x1, y1))
        alpha = cell.getchannel("A")
        nontransparent = sum(1 for value in alpha.tobytes() if value != 0)
        occupied = nontransparent != 0
        cell.save(cells_dir / f"cell_{slot:02d}.png")

        enlarged = cell.resize(
            (CELL_W * args.scale, CELL_H * args.scale),
            Image.Resampling.NEAREST,
        )
        sx = (slot % COLS) * CELL_W * args.scale
        sy = (slot // COLS) * CELL_H * args.scale
        sheet.alpha_composite(enlarged, (sx, sy))
        draw.rectangle(
            (sx, sy, sx + CELL_W * args.scale - 1, sy + CELL_H * args.scale - 1),
            outline=(64, 64, 64, 255),
        )
        records.append(
            {
                "physical_slot": slot,
                "renderer_code": slot,
                "u": x0,
                "v": y0,
                "occupied": occupied,
                "nontransparent_pixels": nontransparent,
            }
        )

    sheet.save(args.output_dir / "type8_cells_8x.png")
    image.crop((0, BASE_V, 256, 256)).resize(
        (256 * args.scale, 36 * args.scale), Image.Resampling.NEAREST
    ).save(args.output_dir / "type8_region_8x.png")

    with (args.output_dir / "catalog.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)

    summary = {
        "source": str(args.source),
        "source_size": list(image.size),
        "formula": "U=(code % 32)*8; V=(code // 32)*12+220",
        "physical_cells": PHYSICAL_CELLS,
        "occupied_cells": sum(bool(r["occupied"]) for r in records),
        "empty_cells": sum(not bool(r["occupied"]) for r in records),
        "records": records,
    }
    (args.output_dir / "catalog.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Cataloged {PHYSICAL_CELLS} physical cells: "
        f"{summary['occupied_cells']} occupied, {summary['empty_cells']} empty"
    )


if __name__ == "__main__":
    main()
