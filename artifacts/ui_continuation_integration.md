# Street, item help, service, and config continuation — 2026-09-09

Candidate: `/tmp/test_rr_ui_continuation.iso` (also `/private/tmp/test_rr_ui_continuation.iso`).
SHA-256: `ab3858f93d6f2d0f31e4fded7506df8e7ee2b0b8545c1bbdb66d44153ac73ba7`.

The previous `/tmp/test_rr_menu_help.iso` remains untouched, SHA-256
`eb90b6a8d0f33902c7da6d47b36c112f24fd38fd3e031857689225459e04e7a5`.
The user's confirmed runtime results in STATUS.md still apply to that previous
candidate. No new PPSSPP gameplay verification is claimed here.

## Coverage and editable sources

| Area | Change | Editable source |
| --- | --- | --- |
| Street | “Someone is here. Talk?” and Yes/No; native registration, selected color and deletion retained | `translated/native_grid_EN.json` |
| Items/equipment | 192 equipment/item help records: attack/accuracy, defense/evasion, sex restrictions, attacks/target and supported effects/resistances | `translated/item_help_EN.json` |
| Spells | 20 complete two-line attack-spell help records, including element, range, target and power | same |
| Config help | Native triangle `0x0671` followed by “Set button shortcut.” | same, section 14 record 45 |
| Goumaden | 63 fixed service-choice records, including duplicate submenu tables | `translated/service_help_EN.json` |
| Fusion | 43 unique English race abbreviations in both heading and result tables (86 records) | same, `races` and matching entries |
| Fusion titles | `2-Fusion Chart`, `3-Fusion Chart`, `Dark 2-Fusion`, `Dark 3-Fusion` | four entries at `0x1C1C1C..0x1C1C7C` in `translated/eboot_menu_ui_EN.json` |
| Config | 27 source records for button labels, shortcuts, map orientation, message speeds, screen/frame settings and save-deletion menu hint | `translated/config_text_EN.json` |

Actual item/equipment/spell **names are not translated by this batch**. Of 542
item/spell help slots, 330 remain deferred, including empty/reserved records,
individually worded effects, and descriptions that exceed the current slot.
The counts above are complete translated records, not a claim of full coverage.

The player-facing key is [distribution/README.md](../distribution/README.md).
The build checks all 43 codes for uniqueness, both in-game tables against the
key, and the README against the catalog. Update those together when editing race
terminology. Config abbreviations and item statistics are also explained there.

Existing prose is preserved except the four chart titles, whose previous text
was checked before shortening. In particular, the title-screen sentence the
user disliked has not been editorially replaced. No sprite source was edited.

## Street prompt root cause and patch

The source is a fixed native cell array at EBOOT file `0x1908A4`, not an EVE or
general-options record. Yes/No are at `0x190890` and `0x190896`. Wrapper ELF
`0x2A39C` registers the prompt through `0x15BCC`; replay is `0x155BC`, with its
original glyph call at `0x156F0`.

The original prompt contains kana codes in `0x3F..0x4A`. The existing type-11
punctuation injection replaces those atlas cells. That explains malformed
punctuation mixed with Japanese. This batch routes the three street records to
Latin while preserving other native glyphs; it does not restore those shared
kana cells globally. Other untranslated native text using those codes can still
show this collision and should be traced individually.

`patch_native_grid.py` packs two seven-bit Latin codes into each native u16 cell:
`0x8000 | (high << 7) | low`; zero low is odd padding. Native `0xFFFF` still
ends the row. The replay helper derives proportional X from preceding cells of
the same row, without extra persistent state or changes to setup/selection.
Native button codes remain untagged.

## Item/help storage

Regdata sections 4 and 5 contain 287 and 255 records, respectively, each 104
bytes: four metadata bytes, eight big-endian native name cells (16 bytes), then
42 big-endian help cells (84 bytes). The original help renderer uses **one-based
IDs** in mode 2 for items and mode 1 for spells:
`section_start + 104 * (id - 1) + 20`.

The help patch modifies only those 84-byte descriptions. Its `0x1000` Latin tag
preserves native END/newline controls. `<TRIANGLE>` emits the exact native
`0x0671`, without routing it through Latin. Validation checks source hashes,
record bytes, line counts, button counts, capacity, width and dynamic insertions.
Existing dynamic records 15/55 remain deferred.

`tools/extract_item_help.py --output /tmp/item_help_source.json` recreates all
542 source names/descriptions with exact offsets and raw bytes. It reads the
original ISO and does not create or overwrite translation catalogs. Unmapped
characters stay explicit numeric tokens. Section 29's fixed three-byte UTF-8
slots are the main UI character table; decode per slot, not as one string.

## Goumaden font and fusion layout

Goumaden's custom font is **not** regdata section 29. Loader ELF `0x7C6B8`
requests `/PSP_GAME/USRDIR/packchr/unit_pack.bin` (original ISO offset
107184128, size 1124256) and binds section 0 as type `0x59`. Section 0 is a
palette-first, 4bpp linear MIG: width 256, height 480, 16 RGBA palette entries
at section offset `0x84`, pixels at `0x114`, low nibble first. Generic
`scripts/mig.py` mistakes its palette for a 16x1 image. No texture was altered.

The manually inspected character mapping is in `service_font_mapping.json`.
In particular `0x12B` is 秘, `0x13B` is 堕, `0x199` is 五 and `0x1A3` is 士.
The 64-slot choice table starts at EBOOT `0x1C04B8`, stride 32; slot 8 is left
untouched because its source contains unexplained `0x96DF`. The other 63 are
source-checked translations.

Race headings start at `0x1C0CB8`, results at `0x1C0E48`, stride 8. IDs 0..42
use the README's two-letter codes. Native heading/result consumers ELF
`0x882E8`/`0x88220` are exercised for every ID. Each abbreviation's full 16px
quad fits within 24px. Special results 43..46 have separate symbol paths and
remain native. Some other service race labels share the compact heading table.
The symbol guide's explanatory text still needs translation.

Chart title selection is ELF `0x88418..0x88448`. Its native blue box is x=76,
width=116, while text starts at x=82. The new titles use 92/94 advance pixels;
CPU tests verify every final 16px glyph quad ends by x=188, leaving a 4px right
inset. Per-entry editable title budgets are now 96px, replacing the incorrect
300px general prompt budget.

## Config rendering

Config's labels and values are executable strings at `0xEFB80..0xEFD00`, copied
by native function ELF `0x355FC` to its stack. They are not baked sprite labels.
`patch_config_text.py` redirects 38 original glyph calls through shared source
pointer stubs. The helper uses the native cell index (`s2`) to replace 16px
steps with packed Latin advances. It preserves the original loop counts,
settings branches, colors, and native triangle glyph. Empty packed padding
draws nothing. The native Battle/Message substring is deliberately shared.

Config uses `N. up` / `Face up` and `Fast` / `Norm` / `Slow` within its short
fixed source slots. No setting value, input handling, or save-deletion action
was changed. Only its menu-hint text was translated.

## Cave allocations and validation

| File range | Purpose | Used bytes |
| --- | --- | ---: |
| `0x140400..0x140600` | Existing help/title/service helpers | 352 |
| `0x140600..0x140780` | Street grid helper | 364 |
| `0x140780..0x140A00` | Config helper and 18 shared source stubs | 504 |
| `0x140A00..0x140CB8` | Existing queued menu replay | unchanged |

Patch guards check executable segments, source instructions and bytes, relocation
sites, cave occupation, and bounds. Original JAL relocations retain ELF-relative
targets. New cave jumps use runtime addresses. No ELF segment resizing is used.

- **31 regression tests passed:** config 4, street 3, menu help 8, queued menu 7,
  and the existing fixed-message/RR12 tests.
- **18 execution checks passed against the built ISO itself**, using its actual
  EBOOT and regdata. This covers the combined patches, not just isolated helpers.
- Selection, native fallback, button glyphs, redraw/clearing, register/stack
  behavior, line coordinates and all race table consumers are CPU-verified.
- ISO size and undeclared regions are unchanged. Relative to the previous ISO,
  only EBOOT (5129 bytes) and regdata (13466 bytes) differ. EVE, datapack, and
  every region outside EBOOT/regdata are byte-identical.

Evidence: [build verification](tools/ui_continuation_build/verification.json),
[baseline comparison](tools/ui_continuation_build/baseline_comparison.json),
[regression log](tools/ui_continuation_build/cpu_tests.txt), and
[candidate execution log](tools/ui_continuation_build/candidate_cpu_tests.txt).
CPU checks intercept final GPU draws; texture filtering, appearance and all
interactive gameplay transitions still need the user's normal play review.

## Shared lowercase-r spacing investigation

`tools/audit_latin_spacing.py` measures the **original** type-11 atlas at current
shared advances; results are in `latin_spacing_audit.json`. In “Formation”:

- `r`: ink x=6..10, advance 6. Following `m`: ink x=2..13, advance 8.
- `rm` bounding boxes overlap by 3px and share 6 nontransparent ink pixels.
- `ma` overlaps by 1px and shares 1 ink pixel.

This establishes a spacing/bearing interaction capable of distorting `r`; it
does not prove that the glyph's shape alone is wrong. Global advances have not
been changed: enlarging them affects dialogue, choices, names, and every text
budget. Next font work should normalize draw bearings and measure advances
against ink, then re-audit all catalog widths and representative dialogue.
Keep sprite edits with the user. Reproduce the audit against a later ISO with
`--iso PATH --output PATH`; the source texture itself is never edited.

## Rebuild and CPU checks

Run from the repository root. The normal Python needs Pillow for the existing
punctuation injector; CPU tests additionally need Unicorn. The local test runtime
used for this batch is `/tmp/rr12-test-venv/bin/python`.

```sh
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py --output /tmp/test_rr_ui_continuation.iso --work-dir /tmp/rr_ui_continuation_build --report JPtoEN_RealReRoute/artifacts/tools/ui_continuation_build/verification.json
/tmp/rr12-test-venv/bin/python -m unittest discover -s JPtoEN_RealReRoute/tools -p 'test_*.py' -v
/tmp/rr12-test-venv/bin/python JPtoEN_RealReRoute/tools/validate_ui_candidate.py /tmp/test_rr_ui_continuation.iso
```

This rebuild rereads current editable catalogs and fails on source, control,
width or key mismatches; it does not regenerate English prose. User sprite
reinsertion is a separate future step. The candidate verified here has the same
datapack as the preceding ISO.

## One bundled gameplay check

During normal play, use the new candidate and combine these checks:

1. Approach the street interaction: read the prompt, toggle Yes/No, confirm or
   cancel, then reopen it to check clearing and selection.
2. In an item shop/equipment menu, inspect several weapon/armor descriptions
   and their second lines; check targets/stats and selection colors. Names may
   still be Japanese. Review one attack spell's help if convenient.
3. At Goumaden, check main choices, a fusion search, both normal and dark chart
   titles, row/column codes and result codes against the README. Special symbols
   and the explanatory legend remain pending.
4. In config, inspect button labels and triangle help, cycle map orientation,
   both message speeds, shortcuts, screen size and frame values, then return.
5. Note shared `r`/`m` overlap and any other clipping while doing those checks.
   Observe dynamic names naturally; do not grind negotiation encounters.

## Remaining continuation order

Start actual item/equipment/spell names, remaining 330 description slots,
category/target labels outside the translated help, and dynamic item insertion.
Then audit the Goumaden symbol explanations, unresolved service slot 8, recovery/
bar/other service families, config shortcut hints outside the traced screen,
and any mode/difficulty strings still displayed by other paths.

Retain the full original handoff: help records 11/17 need Yes/No layout;
15/55 need dynamic item/demon insertion; RR12 dynamic/reserved `??` names and
English name entry remain open; title-screen wording awaits the user's editing;
compass/overworld/location labels still need source tracing. Statusw sprite
ownership and datapack section 2's usage map remain with the original task list.
No claim of full-game QA or complete UI translation is made by this batch.
