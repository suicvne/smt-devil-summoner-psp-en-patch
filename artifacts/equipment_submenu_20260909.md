# Equipment-choice submenu fix — 2026-09-09

Candidate: `/private/tmp/test_rr_equipment_submenu_20260909.iso`

SHA-256: `1cadfc4310665f5952a4f6da67d1eba11ded89ae42039b1f83bee2d5675d72f1`

Built with the required `tools/build_rr08_test_iso.py`, with the demon-analysis
candidate as the exact 21-exception pixel-width baseline. No live debugger,
emulator process, state, or settings were accessed at any point in this work.

## What was reported and what was actually wrong

The user's screenshots showed three items in the equipment-selection submenu:

- Red `装備しない` ("Don't equip") row.
- Help panel `何も装備しません` ("Equip nothing").
- Dimmed `６'ｓチョーカー`, already translated as "6's Choker" (item 130).

Offline tracing (recorded before this packet) found the actual native glyph
call for equipment-choice item names at ELF `0x2F270` (section-4 stride-104
records, name at +4) and the separate red unequip row at ELF `0x2F5B0`. Both
were absent from `patch_inventory_names.HOOKS`, which at the time only routed
the four other inventory/equipment loops (`0x30BE8`, `0x39610`, `0x48518`,
`0x2EF38`). A prior session had already added both hooks, a `build_submenu_code`
helper that looks up "Don't equip" by native list index, and a `menu_help_EN.json`
catalog entry for record section 27 index 32 ("Equip nothing.") consumed by
native call `0x44538 -> 0x3EC30` — but the submenu helper's code cave was
placed at file `0x108940..0x1089C4`, which **collides with
`patch_map_confirmation`'s own cave at the identical address**. The two
patches were never both exercised in the same build before, so the collision
was undetected.

**The real, actual root cause fixed by this packet is that code-space
collision**, not a missing translation. Ammunition IDs 113-128 already had
correct English catalog entries and were already reachable through the
existing four-loop routing plus the newly added `0x2F270` hook; they needed
no new translation work, only the collision fix to let the whole submenu
build and execute together with every other patch.

## The fix

`patch_inventory_names.SUBMENU_FILE`/`SUBMENU_LIMIT` moved from
`0x108940..0x1089C4` (fully claimed by COMP, Auto Equip and Map Confirmation —
532 bytes with zero slack) to `0x173820..0x1738E0`. That range sits inside
`patch_overworld_names.MAIN`/`MAIN_END` (`0x1737CC..0x173AE8`), but those
constants are only a **logical** assembler origin for `Asm(MAIN)`'s
branch-offset math; `patch_overworld_names`'s real generated code is relocated
into the unrelated `0x13Exx..0x140xx` `CODE_CAVES` chain (see
`link_code()`: "Logical assembly addresses are never written"). The file
bytes at `0x1737CC` are therefore real, unclaimed zero padding.

This was **not** taken on faith: a byte-occupancy survey ran the entire real
build pipeline (every patcher in `build_rr08_test_iso.py`'s exact order,
including `patch_location_names`, `patch_overworld_names`, `patch_battle_results`,
`patch_enemy_comp`, `patch_auto_equip`, `patch_map_confirmation`, and
`patch_demon_analysis`) with only the new equipment-submenu addition disabled,
then diffed the resulting EBOOT against the pristine original to find every
byte no patch ever touches. `0x173820..0x1738E0` (192 bytes, comfortably above
the 128-byte stub) was confirmed free by that survey, independently confirmed
zero/executable in the pristine ELF, and then validated for real by rebuilding
with the actual submenu code enabled at that address — the full pipeline
completed with no "cave occupied" error from any patcher.

A second, smaller issue was fixed in `translated/menu_help_EN.json`: the
"Equip nothing." catalog entry's `jp` documentation field held a copy-pasted
Auto Equip source string (`すべての装備を自動で行います`) instead of the real
decoded source (`何も装備しません`). This was a metadata-only mislabel —
`source_hex` and `en` were already correct and already matched the real
regdata bytes, so no build output changed. Confirmed by decoding regdata
section 27 (and 14/30) through the shared native character table and finding
that index 32 at `0x38280` genuinely decodes to `何も装備しません`, distinct
from index 33 at `0x382D4` (`すべての装備を自動で行います`, the real Auto
Equip duplicate, already handled separately per the 2026-09-09 auto-equip
packet).

## Verification and preservation

**99 full regression tests pass** (`tools/test_*.py` via `unittest discover`),
including the two suites (`test_map_confirmation`, `test_demon_analysis`) that
failed with `ValueError: map confirmation cave occupied` before this fix —
confirming the collision was real and is now resolved, not just papered over
in one code path.

`test_equipment_selection.py`'s 7 tests specifically cover the submenu's real
paths end-to-end through actual native dispatch (not just static byte checks):

- `test_all_ammunition_and_long_equipment_paged_native_routes`: all 16
  ammunition IDs (113-128) plus several long equipment names, paged, with
  native quantity/color/stat-comparison logic driving the draw.
- `test_choker_disabled_and_enabled_native_colors`: item 130 ("6's Choker")
  dimmed/enabled colors from the real eligibility check.
- `test_actual_help_dispatch_unequip_and_item`: drives the real native help
  dispatch (`0x441C4 -> 0x4420C`) for both the unequip row (record 27/32,
  "Equip nothing.") and an equipped item (record 4/130), asserting the exact
  English text, position and color the native call produces.
- `test_unequip_stack_source_and_original_fallback`: the red `0x2F5B0` row
  source and native fallback when uncataloged.
- `test_final_vertices_clear_native_three_digit_quantity`: full-texture glyph
  quads clear before the native quantity digit column.
- `test_native_icons_quantities_stats_and_selection_unchanged`: icons,
  quantities, stat comparisons, selection highlight and paging unaffected.

Full ISO comparison against the demon-analysis baseline
(`/private/tmp/test_rr_demon_analysis_v2_20260909.iso`):

| Region | Changed bytes | Explanation |
| --- | --- | --- |
| EBOOT | 59 | Two new hook rewrites (`0x2F270`, `0x2F5B0`) + the relocated submenu cave |
| regdata | 56 | New "Equip nothing." help record (section 27, index 32) |
| EVE | 15,844 | Location 0 dialogue source was edited after the baseline build; this build correctly uses the *current* `loc_0000_0x00017080_EN.txt` (SHA `72de779b...`), not the stale build-time snapshot (SHA `e09a1e4d...`) |
| datapack | 0 | unchanged |
| statusw | 0 | unchanged (same current user PNGs as the baseline; both decode exactly) |
| outside declared extents | 0 | byte-identical, confirmed by `outside_extent_regions_byte_identical: true` |

All **21 baseline pixel-overflow exceptions match exactly**, element for
element, against the demon-analysis baseline; no new exception was
introduced. `name_coverage` counts are unchanged (263 translated / 1
untranslated / 9 unresolved-glyph / 14 reserved for section 4; 208 translated
/ 47 reserved for section 5). Sprite audit reports `"status": "pass"` for all
edited statusw sheets with zero palette-mapped pixels.

Evidence: `artifacts/tools/equipment_submenu_20260909/verification.json`,
`name_coverage.json`, `name_coverage.md`; regression log at
`/tmp/rr_equipment_submenu_regression.log`.

## Remaining ordinary-play checks

- Open the equipment-selection submenu for a party member: confirm the red
  "Don't equip" row, the "Equip nothing." help text when it's selected, and
  "6's Choker" (dimmed when ineligible, normal color when eligible).
- Page through ammunition (113-128) and long equipment names; confirm
  quantities, HP/MP-relevant stat comparisons, icons and paging are unaffected.
- All previously recorded gaps (COMP body text beyond message 253, negotiation
  mixed English/Japanese regression status, remaining spell-list names,
  compass/overworld banner tracing, service/config/fusion-symbol screens,
  section 14 confirmations 11/17 and dynamic 15/55, RR12 reserved/dynamic
  names, name entry, sprite ownership/usage mapping, shared font polish, and
  full-game QA) remain open and unaffected by this packet.

Do not use the live PPSSPP debugger.
