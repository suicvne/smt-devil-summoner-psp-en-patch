# Configurable narrow-glyph advances

Date: 2026-06-19  
Status: static-build-pass; targeted runtime confirmation pending

## Configuration

The user-editable horizontal geometry is centralized in
`tools/patch_dialogue_reroute.py`:

| Setting | Value |
|---|---:|
| Destination width | 8 px |
| Default advance | 8 px |
| Narrow advance | 4 px |
| Narrow type-8 codes | `I` = 20, `i` = 46, `l` = 49, `'` = 71 |

Atlas/UV sampling remains the native 8 texels and is independent of both
destination width and cursor advance.

## Modified rendering paths

- RR05 frame replay calls the shared generated-MIPS advance helper for tagged
  type-8 cells. Legacy cells retain the default advance. Its 40-cell grid and
  160-byte row stride are unchanged.
- RR06 negotiation rendering calls the helper for each present packed glyph,
  positions the low glyph using the high glyph's advance, and advances `s3` by
  the actual packed sum. The old fixed caller increment is neutralized. Null
  low bytes bypass the low-glyph helper call. Selected/unselected `s7` color
  forwarding is unchanged.
- General dialogue/menu options use the same helper, position the low glyph
  from the high-glyph advance, and add the actual packed sum to both persistent
  X accumulators. The two old fixed outer increments are neutralized. Insertion
  controls retain their legacy per-character loop and do not add a phantom
  packed-word advance; subsequent type-8 text starts from the updated cursor.
- All patched draws still use the shared destination-geometry wrapper. Native
  renderer dispatch, full 8-texel UV sampling, control ordering, and legacy
  renderer paths are unchanged.

## Deterministic fixtures

Pixel width is `sum(advances) - final advance + destination width`.

| Fixture | Per-glyph advances | Packed totals | Cursor total | Pixel width |
|---|---|---|---:|---:|
| `II` | 4, 4 | 8 | 8 | 12 |
| `ii` | 4, 4 | 8 | 8 | 12 |
| `ll` | 4, 4 | 8 | 8 | 12 |
| `Illi` | 4, 4, 4, 4 | 8, 8 | 16 | 20 |
| `I'll` | 4, 4, 4, 4 | 8, 8 | 16 | 20 |
| `Wide` | 8, 4, 8, 8 | 12, 16 | 28 | 28 |
| `Mi` | 8, 4 | 12 | 12 | 16 |
| `Widel` (odd; null-padded) | 8, 4, 8, 8, 4 | 12, 16, 4 | 32 | 36 |
| `Mi<INSERT>ll` | segment starts 0, 12 | control adds 0 | 20 | n/a |

## Static verification

- Default and narrow advances fit signed 16-bit MIPS immediates; narrow advance
  is positive.
- Narrow-code configuration is exactly `I`/20, `i`/46, `l`/49, and `'`/71.
- RR05, RR06, and general options call one shared generated-MIPS advance helper.
- Both packed renderers use the high glyph's result for low-glyph placement,
  sum actual high/low advances, and branch around the low result for null
  padding.
- Destination geometry changes only the right-edge X fields; UV and vertical
  fields remain untouched.
- Cave ranges occupy executable source zeros, do not overlap, and every binary
  change is confined to a declared hook, cave, guard, or geometry region.
- Python compilation and all three renderer patchers passed.
- The encoder self-test passed. Corpus verification passed 21/21 files, 10,204
  entries, semantic round trips, and deterministic repeats.
- The existing 40-cell translation audit was not modified or replaced.

## Deterministic ISO build

`tools/build_rr08_test_iso.py` was run twice with separate work directories,
reports, and output files. `cmp` reported byte equality.

| Artifact | SHA-256 |
|---|---|
| `/tmp/test_rr08_narrow_latest.iso` | `9b4e153d3166907b44c6c74973b50fc0c38d3e6887fa62ecfbb494b2a888e7d8` |
| `/tmp/test_rr08_narrow_latest_repeat.iso` | `9b4e153d3166907b44c6c74973b50fc0c38d3e6887fa62ecfbb494b2a888e7d8` |
| Patched EBOOT extent | `0878c83cbb8f51a62e832d5dd266da269ea5911a4e2bd39443a36c317d26dba4` |

No broad gameplay test was performed. The next runtime step is targeted visual
confirmation of apostrophe spacing. The previously configured `I`, `i`, and
`l` spacing has been visually confirmed in RR05 dialogue/fixed messages, RR06
negotiation, and general options.
