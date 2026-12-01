# RR03 — Type=8 Atlas Catalog

Date: 2026-06-18  
Scope: static/tool analysis of the original JP `datapack.bin` and its section
0008. No binaries or game assets were modified.

## Result

The type=8 region contains 96 physical 8×12 cells at `V=220..255`:

- 71 occupied cells: renderer codes 1–71.
- 25 transparent cells: physical cell/code 0, code 72, and codes 73–95.
- Codes 1–72 visually agree with RR02 in full. Code 72 is an intentionally
  blank, width-consuming space; its empty pixels do not make it expendable.
- Every potential extension cell, code 73 through code 95 inclusive, is fully
  transparent. These 23 cells are exactly the cells RR04 can safely populate
  without changing the atlas layout.
- Physical cell 0 is also empty, but code 0 is the renderer's no-draw/null-pad
  value and cannot be reclaimed by an atlas-only edit.
- Code 96 is not a physical cell reachable by the current formula: it computes
  `U=0,V=256`, outside the 256×256 texture.

The current geometry therefore provides 23 safe new codes, three fewer than
the 26 printable ASCII characters missing in RR02.

![Type-8 atlas region enlarged 8x](tools/type8_atlas_catalog/type8_region_8x.png)

## Source and pipeline verification

The checked-in original JP assets were used directly:

| Asset | SHA-256 |
|---|---|
| `JPtoEN/extracted/tmp/datapack.bin` | `0be5851b575c52eccce21b6e76a2961b08b2f4426645600b6bac84358e9e2219` |
| extracted `section_0008.mig` | `9fa41a761018d246fd4d3f014e5e376f1fb4a14438e248dc28ddfea65f58725b` |
| decoded `section_0008.png` | `dafa28af0223dd5495b962c3e730115c4f0a2bafd632a86f9b03a65fc94ab9d5` |

`scripts/archive.py extract` placed section 0008 at archive offsets
`0x5B614..0x6BB38` (66,852 bytes). `scripts/mig.py decode` identified a
256×256 CLUT8/RGBA8888-palette MIG and produced a PNG byte-identical to
`JPtoEN/extracted/sprites/datapack/section_0008.png`. This independently
reproduces the PNG used by RR02.

The catalog was then generated with:

```text
python3 JPtoEN_RealReRoute/tools/catalog_type8_atlas.py \
  JPtoEN/extracted/sprites/datapack/section_0008.png \
  JPtoEN_RealReRoute/artifacts/tools/type8_atlas_catalog
```

Generated supporting artifacts are `catalog.csv`, `catalog.json`, the 96
individual cell PNGs, `type8_cells_8x.png`, and `type8_region_8x.png` under
`artifacts/tools/type8_atlas_catalog/`.

## Coordinate correction

Static code and RR02 establish the renderer formula:

```text
U = (code % 32) * 8
V = (code / 32) * 12 + 220       (integer division)
```

Accordingly, the 96 physical atlas cells are numbered 0–95. The packet's
suggested `(code-1)` catalog formula is not the renderer formula and would
shift every glyph one cell left. Known code 1 is at `U=8,V=220`, not `U=0`.

## Complete physical-cell catalog

`Pixels` is the count of pixels with nonzero alpha in the 8×12 cell. A zero
count means every pixel is exactly `(0,0,0,0)`.

| Cell/code | U | V | State | Pixels | Visual / RR02 verification |
|---:|---:|---:|:---:|---:|---|
| 0 | 0 | 220 | empty | 0 | no-draw/null-pad cell; not a usable positive code |
| 1 | 8 | 220 | occupied | 62 | filled marker/pill |
| 2 | 16 | 220 | occupied | 34 | `0` |
| 3 | 24 | 220 | occupied | 20 | `1` |
| 4 | 32 | 220 | occupied | 30 | `2` |
| 5 | 40 | 220 | occupied | 26 | `3` |
| 6 | 48 | 220 | occupied | 29 | `4` |
| 7 | 56 | 220 | occupied | 31 | `5` |
| 8 | 64 | 220 | occupied | 35 | `6` |
| 9 | 72 | 220 | occupied | 20 | `7` |
| 10 | 80 | 220 | occupied | 32 | `8` |
| 11 | 88 | 220 | occupied | 32 | `9` |
| 12 | 96 | 220 | occupied | 32 | `A` |
| 13 | 104 | 220 | occupied | 36 | `B` |
| 14 | 112 | 220 | occupied | 26 | `C` |
| 15 | 120 | 220 | occupied | 29 | `D` |
| 16 | 128 | 220 | occupied | 34 | `E` |
| 17 | 136 | 220 | occupied | 26 | `F` |
| 18 | 144 | 220 | occupied | 30 | `G` |
| 19 | 152 | 220 | occupied | 42 | `H` |
| 20 | 160 | 220 | occupied | 18 | `I` |
| 21 | 168 | 220 | occupied | 19 | `J` |
| 22 | 176 | 220 | occupied | 36 | `K` |
| 23 | 184 | 220 | occupied | 23 | `L` |
| 24 | 192 | 220 | occupied | 50 | `M` |
| 25 | 200 | 220 | occupied | 47 | `N` |
| 26 | 208 | 220 | occupied | 35 | `O` |
| 27 | 216 | 220 | occupied | 32 | `P` |
| 28 | 224 | 220 | occupied | 37 | `Q` |
| 29 | 232 | 220 | occupied | 39 | `R` |
| 30 | 240 | 220 | occupied | 31 | `S` |
| 31 | 248 | 220 | occupied | 22 | `T` |
| 32 | 0 | 232 | occupied | 36 | `U` |
| 33 | 8 | 232 | occupied | 27 | `V` |
| 34 | 16 | 232 | occupied | 44 | `W` |
| 35 | 24 | 232 | occupied | 30 | `X` |
| 36 | 32 | 232 | occupied | 24 | `Y` |
| 37 | 40 | 232 | occupied | 24 | `Z` |
| 38 | 48 | 232 | occupied | 29 | `a` |
| 39 | 56 | 232 | occupied | 28 | `b` |
| 40 | 64 | 232 | occupied | 21 | `c` |
| 41 | 72 | 232 | occupied | 28 | `d` |
| 42 | 80 | 232 | occupied | 24 | `e` |
| 43 | 88 | 232 | occupied | 25 | `f` |
| 44 | 96 | 232 | occupied | 32 | `g` |
| 45 | 104 | 232 | occupied | 28 | `h` |
| 46 | 112 | 232 | occupied | 8 | `i` |
| 47 | 120 | 232 | occupied | 14 | `j` |
| 48 | 128 | 232 | occupied | 22 | `k` |
| 49 | 136 | 232 | occupied | 9 | `l` |
| 50 | 144 | 232 | occupied | 30 | `m` |
| 51 | 152 | 232 | occupied | 25 | `n` |
| 52 | 160 | 232 | occupied | 26 | `o` |
| 53 | 168 | 232 | occupied | 34 | `p` |
| 54 | 176 | 232 | occupied | 31 | `q` |
| 55 | 184 | 232 | occupied | 19 | `r` |
| 56 | 192 | 232 | occupied | 25 | `s` |
| 57 | 200 | 232 | occupied | 22 | `t` |
| 58 | 208 | 232 | occupied | 23 | `u` |
| 59 | 216 | 232 | occupied | 20 | `v` |
| 60 | 224 | 232 | occupied | 32 | `w` |
| 61 | 232 | 232 | occupied | 19 | `x` |
| 62 | 240 | 232 | occupied | 23 | `y` |
| 63 | 248 | 232 | occupied | 19 | `z` |
| 64 | 0 | 244 | occupied | 7 | `-` |
| 65 | 8 | 244 | occupied | 8 | `_` |
| 66 | 16 | 244 | occupied | 22 | `↑` |
| 67 | 24 | 244 | occupied | 22 | `↓` |
| 68 | 32 | 244 | occupied | 33 | `&` |
| 69 | 40 | 244 | occupied | 28 | `(` |
| 70 | 48 | 244 | occupied | 24 | `)` |
| 71 | 56 | 244 | occupied | 5 | `'` |
| 72 | 64 | 244 | empty | 0 | dedicated width-consuming space; retain |
| 73 | 72 | 244 | empty | 0 | unused extension cell |
| 74 | 80 | 244 | empty | 0 | unused extension cell |
| 75 | 88 | 244 | empty | 0 | unused extension cell |
| 76 | 96 | 244 | empty | 0 | unused extension cell |
| 77 | 104 | 244 | empty | 0 | unused extension cell |
| 78 | 112 | 244 | empty | 0 | unused extension cell |
| 79 | 120 | 244 | empty | 0 | unused extension cell |
| 80 | 128 | 244 | empty | 0 | unused extension cell |
| 81 | 136 | 244 | empty | 0 | unused extension cell |
| 82 | 144 | 244 | empty | 0 | unused extension cell |
| 83 | 152 | 244 | empty | 0 | unused extension cell |
| 84 | 160 | 244 | empty | 0 | unused extension cell |
| 85 | 168 | 244 | empty | 0 | unused extension cell |
| 86 | 176 | 244 | empty | 0 | unused extension cell |
| 87 | 184 | 244 | empty | 0 | unused extension cell |
| 88 | 192 | 244 | empty | 0 | unused extension cell |
| 89 | 200 | 244 | empty | 0 | unused extension cell |
| 90 | 208 | 244 | empty | 0 | unused extension cell |
| 91 | 216 | 244 | empty | 0 | unused extension cell |
| 92 | 224 | 244 | empty | 0 | unused extension cell |
| 93 | 232 | 244 | empty | 0 | unused extension cell |
| 94 | 240 | 244 | empty | 0 | unused extension cell |
| 95 | 248 | 244 | empty | 0 | unused extension cell |

## Expansion-area assessment

The immediately preceding 12-pixel band, `V=208..219`, is completely
transparent (0 nontransparent pixels). Earlier rows `V=0..207` contain other
atlas content. The blank band is not addressable by the current type=8
positive-code formula, so it is not a safe RR04 cell area without a renderer
layout/UV change.

With the current formula and texture dimensions, RR04 may safely use only:

```text
codes 73–95 at U=72..248 (step 8), V=244
```

It must retain code 72 as space, leave code 0's semantics unchanged, and not
use code 96. Selecting which 23 of the 26 missing ASCII glyphs to add is an
RR04 decision and is intentionally outside this packet.
