# RR04 — Extended Type=8 Code Map

Date: 2026-06-18  
Scope: section 0008 glyph injection and static verification only. The EBOOT,
ISO, dialogue encoding, and negotiation code were not modified.

## Result

Codes 73–95 now contain 23 new printable ASCII glyphs. The authoritative
renderer coordinates were used throughout:

```text
U = (code % 32) * 8
V = (code // 32) * 12 + 220
```

Code 72 remains the transparent, width-consuming space. Code 0 remains the
no-draw/null-padding value. Code 96 was not used because it computes `V=256`,
outside the 256×256 texture.

The three omitted printable characters are backslash (`0x5C`), caret (`0x5E`),
and grave accent/backtick (`0x60`). This fills all 23 geometrically safe cells
without changing the atlas layout.

![Patched type=8 atlas region](tools/rr04_type8_injection/type8_region_patched_8x.png)

## Complete old and new code map

The range rows below are exact sequential mappings; for example, code 2 is
`0`, code 11 is `9`, code 12 is `A`, and code 37 is `Z`.

| Code(s) | Character mapping | State |
|---:|---|---|
| 0 | no draw / packed-word null padding | unchanged; not an atlas glyph |
| 1 | filled marker/pill (`●`) | unchanged JP glyph |
| 2–11 | `0`–`9`, sequential | unchanged JP glyphs |
| 12–37 | `A`–`Z`, sequential | unchanged JP glyphs |
| 38–63 | `a`–`z`, sequential | unchanged JP glyphs |
| 64 | `-` | unchanged JP glyph |
| 65 | `_` | unchanged JP glyph |
| 66 | `↑` | unchanged JP glyph |
| 67 | `↓` | unchanged JP glyph |
| 68 | `&` | unchanged JP glyph |
| 69 | `(` | unchanged JP glyph |
| 70 | `)` | unchanged JP glyph |
| 71 | `'` | unchanged JP glyph |
| 72 | space / blank | unchanged; retain for width-consuming spaces |
| 73 | `!` | new |
| 74 | `"` | new |
| 75 | `#` | new |
| 76 | `$` | new |
| 77 | `%` | new |
| 78 | `*` | new |
| 79 | `+` | new |
| 80 | `,` | new |
| 81 | `.` | new |
| 82 | `/` | new |
| 83 | `:` | new |
| 84 | `;` | new |
| 85 | `<` | new |
| 86 | `=` | new |
| 87 | `>` | new |
| 88 | `?` | new |
| 89 | `@` | new |
| 90 | `[` | new |
| 91 | `]` | new |
| 92 | `{` | new |
| 93 | `|` | new |
| 94 | `}` | new |
| 95 | `~` | new; maximum safe code |

The printable ASCII characters without assignments are therefore exactly:

```text
\ ^ `
```

## New-cell coordinates

All cells are 8×12 pixels and occupy `V=244..255` inclusive.

| Code | Character | U | V | Pixel bounds |
|---:|:---:|---:|---:|---|
| 73 | `!` | 72 | 244 | x=72..79, y=244..255 |
| 74 | `"` | 80 | 244 | x=80..87, y=244..255 |
| 75 | `#` | 88 | 244 | x=88..95, y=244..255 |
| 76 | `$` | 96 | 244 | x=96..103, y=244..255 |
| 77 | `%` | 104 | 244 | x=104..111, y=244..255 |
| 78 | `*` | 112 | 244 | x=112..119, y=244..255 |
| 79 | `+` | 120 | 244 | x=120..127, y=244..255 |
| 80 | `,` | 128 | 244 | x=128..135, y=244..255 |
| 81 | `.` | 136 | 244 | x=136..143, y=244..255 |
| 82 | `/` | 144 | 244 | x=144..151, y=244..255 |
| 83 | `:` | 152 | 244 | x=152..159, y=244..255 |
| 84 | `;` | 160 | 244 | x=160..167, y=244..255 |
| 85 | `<` | 168 | 244 | x=168..175, y=244..255 |
| 86 | `=` | 176 | 244 | x=176..183, y=244..255 |
| 87 | `>` | 184 | 244 | x=184..191, y=244..255 |
| 88 | `?` | 192 | 244 | x=192..199, y=244..255 |
| 89 | `@` | 200 | 244 | x=200..207, y=244..255 |
| 90 | `[` | 208 | 244 | x=208..215, y=244..255 |
| 91 | `]` | 216 | 244 | x=216..223, y=244..255 |
| 92 | `{` | 224 | 244 | x=224..231, y=244..255 |
| 93 | `|` | 232 | 244 | x=232..239, y=244..255 |
| 94 | `}` | 240 | 244 | x=240..247, y=244..255 |
| 95 | `~` | 248 | 244 | x=248..255, y=244..255 |

## Corpus-based omission decision

The scan covered all 21 `translated/loc_*_EN.txt` files, which are the actual
dialogue and negotiation corpus targeted by this re-route. It excluded Atlas
directives (`#...`), extractor comments (`//...`), and angle-bracket control
tokens such as `<PAUSE>` while retaining literal text, including the leading
`>` used by 136 system-message lines.

Counts for the 26 ASCII characters missing from the original type=8 map:

| Character | Count | Character | Count | Character | Count |
|:---:|---:|:---:|---:|:---:|---:|
| `!` | 4,447 | `"` | 236 | `#` | 0 |
| `$` | 0 | `%` | 0 | `*` | 0 |
| `+` | 0 | `,` | 3,331 | `.` | 22,909 |
| `/` | 2 | `:` | 1,060 | `;` | 0 |
| `<` | 0 | `=` | 0 | `>` | 136 |
| `?` | 2,915 | `@` | 0 | `[` | 0 |
| backslash | **0** | `]` | 0 | caret | **0** |
| backtick | **0** | `{` | 0 | `|` | 0 |
| `}` | 0 | `~` | 0 |  |  |

Several characters are currently unused, so frequency alone does not select a
unique set of three. Backslash, caret, and backtick were chosen from the
zero-frequency set because they are programming/escape/markup-oriented and
least likely to appear in English game prose. More generally useful symbols
such as currency, percent, brackets, and tilde remain available. This is an
explicit corpus policy, not a layout change.

## Glyph and palette construction

The new glyphs use only original section-0008 palette indices:

```text
0 (transparent), 3, 4, 5, 6, 8, 11, 13, 15, 17, 19, 21
```

The nonzero entries are the same opaque grayscale ramp used by the existing
type=8 glyphs. The baked 8×12 rows were rasterized at the existing font scale,
centered in each cell, and quantized to those exact indices. No new palette
entry was introduced. The injector exposes the result as `GLYPHS`, a Python
dictionary of code to 12 rows of 8 palette indices.

## Injector and roundtrip verification

Tool:
[`inject_type8_glyphs.py`](../tools/inject_type8_glyphs.py)

Invocation:

```text
python3 JPtoEN_RealReRoute/tools/inject_type8_glyphs.py
```

Output binary: `/tmp/datapack_patched.bin` (generated locally, not committed).

The tool performs these checks on every run:

1. Extract and repack the unmodified source with `scripts/archive.py`; require
   a byte-identical result.
2. Decode section 0008 with `scripts/mig.py`; require codes 73–95 to be fully
   transparent before injection.
3. Replace only the original swizzled CLUT8 index buffer and repack with the
   original archive manifest and section sizes.
4. Extract and decode section 0008 from the final packed archive.
5. Require the decoded pixel delta to equal the 499 nontransparent injected
   pixels exactly, require the CLUT/palette to be byte-identical, and require
   all 17 unrelated sections plus trailing bytes to be unchanged.

| Item | SHA-256 |
|---|---|
| Original `datapack.bin` | `0be5851b575c52eccce21b6e76a2961b08b2f4426645600b6bac84358e9e2219` |
| Patched `/tmp/datapack_patched.bin` | `7927c71240987ffbeb47721c1341301861a94eb37600c5ad9bdd177e75aa2918` |
| Original section 0008 MIG | `9fa41a761018d246fd4d3f014e5e376f1fb4a14438e248dc28ddfea65f58725b` |
| Patched section 0008 MIG | `fd15ee6de7f2c1ee160dc5842c941b82cbafbdea4ab7db9a2bf15f22b7a1cf68` |
| Patched decoded PNG | `00fe7890d87b949bea09f0b210f6fb53e5a31cc1aa1221bd6ff686390c8acf6c` |

Roundtrip result:

```text
source size                 914544 bytes
patched size                914544 bytes
original extract/repack     byte-identical
section 0008 size           preserved (66852 bytes)
archive layout              preserved
CLUT/palette                byte-identical
unrelated sections          17/17 byte-identical
decoded pixel delta         exactly 499 expected pixels
```

Machine-readable verification and rendered outputs:

- [`verification.json`](tools/rr04_type8_injection/verification.json)
- [`section_0008_patched.png`](tools/rr04_type8_injection/section_0008_patched.png)
- [`type8_region_patched_8x.png`](tools/rr04_type8_injection/type8_region_patched_8x.png)
- [`new_glyphs_73_95_8x.png`](tools/rr04_type8_injection/new_glyphs_73_95_8x.png)

## RR05 range-guard instruction (record only)

The existing guard is at ELF `0xCAA0`, file offset `0xCB20`:

```text
49 00 E2 28    slti $v0,$a3,0x49    # accepts codes 1..72
```

The required replacement is:

```text
60 00 E2 28    slti $v0,$a3,0x60    # accepts codes 1..95
```

Instruction word: `0x28E20060`; little-endian file bytes: `60 00 E2 28`.
The immediate must be 96 because `slti` is a strict less-than test. This RR04
work records the patch only; the EBOOT was not modified.
