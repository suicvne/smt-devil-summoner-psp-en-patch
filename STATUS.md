# Re-Route Status

This file is the **short, current-state entry point** for the JPtoEN
Re-Route translation effort — read it at the start of a task. The full
chronological packet-by-packet history lives in `STATUS_LOG.md`; it is an
archive, not something to read by default (see the note at the top of that
file for when it's actually worth opening).

**Maintenance convention:**
- When a packet changes the actual translation/UI state, append its
  detailed writeup to `STATUS_LOG.md` (newest entries at the bottom, same as
  before), then **edit the "Current State" section below in place** so it
  keeps matching reality — do not just append there. Current State is a
  snapshot, not a log; stale bullets left in place is exactly the failure
  mode that made this split necessary in the first place (see that
  section's own "Corrections" note).
- Update the "Open Board" table in place too, if an RR-numbered packet's
  status changes.
- Keep this file itself short. If you're about to write more than a
  paragraph of narrative, it belongs in `STATUS_LOG.md` (optionally with a
  companion `artifacts/*.md` for full technical detail) with only the
  resulting state change reflected here.

## Open Board

| ID | Title | Status | Notes |
| --- | --- | --- | --- |
| RR01 | Find dialogue texture compositor | **complete** | Runtime investigation found no separate compositor; sentinel strategy documented |
| RR02 | Confirm type=8 code→character mapping | **complete** | Codes and call-site register contract documented |
| RR03 | Decode type=8 atlas and catalog glyphs | **complete** | All 96 cells cataloged |
| RR04 | Add missing English glyphs to section_0008 | **complete** | Codes 73–95 injected and statically verified |
| RR05 | EBOOT cave patch — dialogue re-route | **complete** | Switched to type-11 (glyph_draw_helper); replay cave + geometry wrapper + vertex hook; 40-cell rows; RR11/RR14 setup-time name inserters integrated |
| RR06 | EBOOT cave patch — negotiation choice re-route | **complete** | Offset neutralization, s7 color forwarding; updated for type-11 BSS offsets |
| RR07 | EVE encoding tool for type=8 codes | **complete** | 21/21 files and 10,204 entries verified; space=96, null-pad=0 |
| RR08 | Full test ISO build and verify | **in progress** | Latest artwork candidate and verification are listed below; 21 known width exceptions unchanged. Core dialogue/name paths confirmed; full-game runtime sweep ongoing |
| RR09 | Inserter cursor position analysis | **complete** | All six handler ELF addresses found; ingest-cave approach confirmed; artifact at `artifacts/rr09_inserter_cursor_analysis.md` |
| RR10 | FNAME/LNAME inserter patch | **superseded by RR14** | Ingest-cave intercepts never fire (inserter words are consumed at the setup dispatcher, per RR11 traces); hardcoded names also rejected by user (2026-07-16) — retire code in RR14 |
| RR11 | DISTRICT/CITY inserter patch | **COMPLETE (runtime-confirmed 2026-07-16)** | Setup-time injection (`rr11_setup_inject`, file `0x13FA20`) confirmed working in PPSSPP: DDS-NET dialogue renders "Katsushika-ku in Tokyo City? Tokyo is nice. Katsushika is on the east side, I think." with no Japanese overlay, no blank names, no crash. Minor cosmetic follow-up noted, not blocking: no space/line-break between "City?" and "Tokyo" (the two sentences run together) — see `artifacts/rr11_district_city_patch.md` §11. RR13/NNAME untouched. |
| RR12 | Demon name table and DNAME patch | **static + MIPS execution tests pass; runtime pending** | Pointer writer found at ELF 0x14BB8; regdata section 6 has 319 slots, 306 named slots mapped. Corrected segment-based ID address in `/tmp/test_rr_menu_ui.iso`; 5 dynamic and 8 reserved slots use `??`. See `artifacts/rr12_dname_patch.md`. |
| RR13 | NNAME investigation and patch | **folded into RR14** | NNAME = player-settable 8×uint16 BSS buffer at ELF `0x3F6D04`; handled dynamically alongside FNAME/LNAME |
| RR14 | Dynamic FNAME/LNAME/NNAME inserters | **core runtime-CONFIRMED (v2); v3 overflow/spacing fixes pending retest** | Single-name scheme: all three tags render the real nickname master (BSS VMA `0x08D752C4`, grid codes A=0xDC) read at setup-dispatch time. v2 confirmed "Mail for MIKE." in PPSSPP. v3 adds row clamp + tag-width audit (41 breaks) + tag spacing pass (17 spaces); ISO `6b9cffc6…`; artifact `artifacts/rr14_dynamic_name_inserters.md` §7–8 |
| RR15 | Name-entry screen English input | **open** | Edit buffer BSS `0x3F6D9E` (8×uint16, `(page<<12)\|char12`); insert/delete at ELF `0xA87CC`/`0xA8714`; accessor `0xA76BC`; English/lowercase input remains open; RR14 already uses the live nickname master for name insertions |

## Current State — updated 2026-09-10 (read this first)

**`STATUS_LOG.md`'s dated entries are not reliable as a live status by
themselves.** Auditing them against actual code, tests, and git history on
2026-09-09 found at least three cases of completed work still described as
"open" or "untraced," and one case (this section's own first draft) of
confirmed-complete work described as "not audited." See **Corrections** at
the end of this section. `STATUS_LOG.md` stays as a historical
packet-by-packet record; this section is the audited ground truth, checked
directly against `build_iso.py`'s actual patch list,
`translated/*.json` catalog contents, `tools/tests/test_*.py` (145 tests /
8763 subtests passing as of 2026-09-10, plus 7 in the preview module for 152
total), and git log — not against prose claims. The 2026-09-10
refresh reconciles the latest build reports, help catalogs, and completed
Goumaden/artwork work; it is not a new full-game visual audit.

Legend: ✅ done + user-visually-confirmed in PPSSPP · 🟡 done in code, all
offline tests pass, not yet (re-)confirmed visually · ⬜ genuinely open ·
🔒 intentional, not a gap.

Latest artwork candidate:
`/private/tmp/test_rr_latest_art_20260910.iso` — includes the current 11 sprite
edits and launcher icon. Artwork hashes and exact launcher pixels verified;
game code matches the compact Goumaden candidate that passed 36 CPU checks.
The compact Goumaden layout is now user-visually-confirmed in PPSSPP.
Artwork appearance and other pending checks remain tracked separately below.

### Dialogue & core text engine
- Main/battle/negotiation dialogue reroute (RR05/RR06), 40-cell wrapping,
  type-11 font: ✅ core paths confirmed in PPSSPP; full 21-file/10,204-entry
  EVE corpus integrated; exhaustive runtime sweep is 🟡 ongoing, bundled into
  normal play by design.
- 113 fixed messages: ✅ translated and tested; runtime bundled with play.
- Latin font kerning/spacing, all 74 glyphs incl. the "Formation" `r`/`m`
  overlap: ✅ fixed (`latin_glyph_metrics.json`, commits `62d804d`/`37bbc54`)
  and visually confirmed ("Formation/help spacing... generally good"). One
  cosmetic nit remains: a leading space on the "Message" label inherited from
  a shared "Battle Message" substring.
- Narrower 6–7px font (FW-06): **out of scope by user decision.** The
  current font is sufficient; do not include this in remaining work.

### Items, equipment, spells
- Shop names, four inventory/equipment name loops: ✅ confirmed (Randall
  Knife, Desert Eagle, Normal Ammo, S'A Chain, Gaultier Suit, Summon Ring,
  Chelsea Boots, Golden Pill, etc.).
- Equipment-selection submenu ("Don't equip," "Equip nothing." help,
  ammunition 113–128, dimmed "6's Choker"): ✅ confirmed 2026-09-09 (the row,
  its help panel, and item names all render correctly in-game).
- **Main equipment/auto-equip overview screen's empty-slot description:** 🟡
  fixed 2026-09-09. User found the choice submenu worked but the main
  equipment screen showed Japanese for an empty slot's row label and
  description. Traced to a **second, separate untranslated record**
  (regdata section 27 index 38, "何も装備していません" — distinct from
  index 32's "何も装備しません" used by the submenu), read by native call
  `0x43F18` into the same shared renderer (`0x3EC30`) already proven correct
  for indices 32/33. Added the translation ("Nothing equipped.") and a CPU
  test that drives `0x3EC30` directly with this record and asserts the
  correct English output — not just a static byte check. Needs an in-game
  retest; if the row label specifically is still Japanese after this, that's
  a third, still-untraced consumer.
- Item/equipment catalog: **264/287 records translated**, 14 legitimately
  reserved, **9 blocked on glyph codes outside the native 1,529-entry
  character table** (codes 0x0621–0x0667) — nobody has visually identified
  those atlas cells yet; this is manual detective work, not a rendering bug.
  ID 9 (連延著) is now translated as "Uroboros Whip" (short form, fits the
  120px catalog limit) / "Ourobouros Whip" (full form, per the user's
  literal spelling — note the standard spelling is "Ouroboros," flag for the
  user to confirm intent).
- Item/spell help descriptions: ✅ 458 translated records, 19 real gaps, 61 reserved,
  5 native-undecided.
- Demon-analysis screen (names/races/affinities/skills): 🟡 Pixie
  re-confirmed no regression; the user wants more demon names covered —
  specifics not yet pinned down (could be other demons in the selection
  list, or the RR12 reserved/dynamic `??` slots, which are intentional; needs
  the user to point at a specific screen/demon next).
- **Spell/skill selection lists: 🟡 patched; offline verification passes.**
  All 208 names now share Analyse's English lookup in eight loops across
  battle and field menus (`0x30420`, `0x314F0`, `0x39E60`, `0x3E2D0`).
  Native costs, category filtering, selection, scrolling and dimmed rows are
  preserved. Earlier references to `0x73CF4`/`0x73E8C` were incorrect: those
  are dialogue item-name insertion readers, not spell-list consumers.
  This coverage excludes party COMP action names displayed when a move is used
  (confirmed gap below).
- **Battle/menu item lists: 🟡 patched; offline verification passes.**
  The enabled branches (`0x30D40`, `0x39A90`) now share the catalog hooks
  already installed on dimmed rows. All 264 translations are covered;
  untranslated entries retain native fallback. Dynamic dialogue item-name
  insertions remain ⬜ open as a separate feature.

### Locations, compass, overworld
- **Library exit / stuck `H` repair (2026-09-10): ✅ hardware-confirmed.**
  Equipment and compendium allocations moved out of native overworld data;
  final builds now require that entire data region to match the original.
  Overworld text allocations skip persistent glyph slots 0/1 even if freed,
  preventing the reproduced banner `H` from surviving screen clears.
  User confirmed the `H` did not appear and entering/exiting the library no
  longer leaves the player stuck. Tested build: `build-out/smtds-en-library-fix.iso`. See
  [investigation and repair](artifacts/library_transition_20260910.md).
- Compass panel, native location titles, 144 elevator floor-label records:
  ✅ confirmed by the user ("looks good on the places I've seen since it was
  restored").
- **Overworld city/district banner + destination list:** ✅ confirmed by the
  user ("I've seen the overworld city/district banner + destination list
  with my own eyes. It looks good."). `patch_overworld_names.py` +
  `translated/overworld_names_EN.json` (Asahi Ward, Rinkai Park, Mt. Kasagi,
  Yarai Ward, Chuo Ward, Hibarigaoka, dynamic "Hirasaki City — X" banner).

### Menus, help, config, fusion
- Command/title help, item-shop top level (Buy/Sell/Equip/Leave): ✅
  confirmed.
- Config screen, including the triangle-button glyph: ✅ confirmed by the
  user ("Config screen has been good. Triangle glyph appears as it should.").
- Fusion chart (race abbreviations + shortened titles): ✅ confirmed by the
  user ("Fusion chart did appear ok.").
- Fusion symbol legend explanations: ⬜ open; still Japanese. Source/rendering
  path remains unconfirmed; the user withdrew the sprite-based assumption.
- Goumaden/service top-level choice labels (63 records): ✅ text confirmed.
  **Panel layout: ✅ latest layout visually confirmed by the user.**
  Main panel is 120px wide at x=76; child panels are 140px wide. Valid
  Fusions cascades below its parent, within the central x=72–408 viewport.
  Text has an 8px origin inset; full labels, UVs, row heights, choice IDs
  and highlighting are retained. Integrated tests now check final glyph
  and background vertices together. See [layout correction](artifacts/goumaden_compact_20260910.md).
- **Compendium status view: 🟡 repaired and statically built; ordinary-play
  visual confirmation pending.** Both complete detail pages now share the COMP
  analysis English name, race, affinity, and skill rendering. The shared race
  helper `0x8A328` now reads the byte-encoded English table correctly, and the
  shared name helper `0x8A450` preserves caller color, layer, and custom-name
  spacing. List columns reuse COMP analysis's compact-name budget.
  **Summon is text, not a sprite:** its six-byte source at file `0x10D3BC`
  is stack-copied and drawn at `0x8AA48`. It now renders “Summon” within the
  native button frame; the Triangle icon, visibility, and input logic remain
  native. Ten dedicated tests cover complete pages, all 319 name IDs, all 42
  races, all 208 skill names, native costs/state/sprites, button visibility and
  input, and final glyph vertices. See
  [repair audit](artifacts/compendium_repaired_20260910.md) for verification
  and the original repair ISO. Screenshot follow-up adds centered Summon
  content and a 90px static header-name budget before LV. These fixes are
  included in the current artwork candidate above; the earlier dedicated ISO
  was `/private/tmp/test_rr_compendium_centered_v2_20260910.iso`. See
  [layout follow-up](artifacts/compendium_centered_20260910.md).
- **Compendium summoning list: ✅ user visually confirmed 2026-09-09.**
  Screenshot shows By Race, Registry, and five English names fitting cleanly,
  including Nachtkobold, with Knocker selected. The separate `0x89D44` texture-name consumer now
  uses COMP Analyse's English resolver and the existing 90px compendium
  variants. Native race abbreviations fit the narrow columns; level, price,
  selection and sort behavior are preserved. Six sort captions and the
  Registry percentage label are translated. All 22 compendium/list/Analyse
  tests passed on the dedicated list ISO
  `/private/tmp/test_rr_compendium_list_20260910.iso`; those fixes remain
  included in the current artwork candidate above.
  See [list audit](artifacts/compendium_list_20260910.md).
- Section 14 confirmations 11/17 (Yes/No layout) and 15/55 (need dynamic
  item/demon-name insertion): ⬜ open.

### Battle / COMP / negotiation
- **Party COMP action names: ⬜ open; confirmed untranslated path (2026-09-10).**
  User saw `Maha-AGION` in the top-left party COMP text when using the move
  during battle. `Maragion` exists in the catalogs and translated spell lookup,
  but this separate action-text path still reads retail compact names from
  regdata section 18. That table is unchanged in the library-fix ISO and the
  earlier inspected builds; this is a coverage gap, not a library-fix regression.
  Next: route this consumer to translated names and test actual move-use text.
  Investigation only so far; no gameplay fix applied.
- Battle results (Life Stone/Bead/None labels + position): ✅ confirmed.
- Battle reward item names: 🟡 fixed after the 2026-09-10 playtest. The
  `0x31C50` loop now uses all 264 catalog names, including Normal Ammo;
  four-drop order, numeric rewards and uncatalogued fallback are CPU-tested.
- Compact party H/M labels and zero-MP dots: traced to original game code;
  drawing block, symbol descriptors and font sheet 6 are unchanged.
  See `artifacts/playtest_fixes_20260910.md`.
- Auto Equip heading/help: ✅ confirmed.
- **Enemy escape/taunt responses (regdata section 19, IDs 252–359, all 108
  slots including 20 legitimately empty): ✅ fully covered and visually
  confirmed.** (Correction to this session's own earlier answer, which
  called this "not exhaustively audited" — it is; see Corrections.) This
  completion does not cover the separate party action-name path above.
- Negotiation fixed identity answer (`0x8016`): 🟡 fixed by replacing the
  static Kyouji token in English EVE text with Kyouji Kuzunoha (all 13 uses).
  Actual choice-dispatch CPU tests pass; `0x8015` remains a separate dynamic
  insertion and is still open. Playtest choice overflow and both reported
  broken-English lines are corrected. Fresh PPSSPP confirmation pending.

### Names, entry, RR12
- Demon name table: 306/319 slots translated. 5 dynamic + 8 reserved boss
  slots (256–260, 305, 313–319) intentionally show `??` — 🔒 **this is by
  design**, not a gap: they're runtime-generated names (e.g. fused demons),
  and baking a default Japanese/English name would misrepresent a live
  value. Making that dynamic buffer itself render in English at all is a
  distinct, unstarted feature.
- Player-name inserters (FNAME/LNAME/NNAME/DISTRICT/CITY): ✅ DISTRICT/CITY
  confirmed in PPSSPP (2026-07-16); NAME confirmed for uppercase (v2).
- Name-entry screen English input, needed for lowercase names (RR15): ⬜ open.

### Sprites / embedded art
- Sprite pipeline (extract/edit/reinsert across 54 sheets in
  datatit/datapack/statusw/eve_files): ✅ working; user is actively editing; several
  statusw sheets confirmed rendering in PPSSPP.
- Title logo layers and combined logo: exported under `translated/sprites/datatit`;
  normal candidate build imports edits. Launcher `ICON0.PNG` and `PIC1.PNG` are
  editable under `translated/sprites/launcher`, with lossless PNG
  import and verified unused-space relocation for oversized images. Legacy
  extraction upgrades preserve existing artwork. The earlier 17-test sprite/
  launcher suite passed; the latest relocation change passed all five launcher
  tests and the full candidate build/extent checks. Current artwork hashes and
  exact launcher pixels match the delivered ISO. Appearance still needs PPSSPP QA.
- Datapack section 0002 usage map: ⬜ open.
- `unit_pack.bin` (Goumaden's custom 4bpp choice-font atlas) text mapping:
  ⬜ open.

### Other
- Title/logo artwork: latest user edits are incorporated in the current
  candidate; further wording/artwork choices remain user-directed.
- Full-game QA: ongoing by design, bundled into the user's own playthrough
  rather than isolated grinding.
- **Single-command build wrapper (FW-05): ⬜ open.** Two older
  `patch_jp_iso.sh` scripts used to exist under `JPtoEN/` and
  `JPtoEN_Claude/`; both pipelines were deleted in the Phase 2 cleanup and
  were never reusable here anyway ("No EBOOT patching. The JP EBOOT renders
  everything natively."). Building still means invoking
  `tools/build/build_iso.py` directly with the right venv and
  flags; Phase 5 folds this into one release command.

### Corrections (why this section exists)
- **Overworld banners/destination list** — repeatedly described as "still
  untraced" through `STATUS_LOG.md`'s newest entries. Actually implemented;
  see above. The user subsequently confirmed these in-game, so their current
  status is ✅.
- **Font kerning** — the "Formation" `r`/`m` overlap was flagged in
  `STATUS_LOG.md` as needing "a coordinated width/layout pass, not an
  isolated redraw" and left that way in the entry that reported it. A later,
  separate entry a few lines further down that same file ("User screenshots
  visually confirmed Formation/help spacing...") records the fix and its
  confirmation, but nothing in the log reconciles the two — a reader
  stopping at the first mention would wrongly conclude it's open.
- **Enemy COMP** — this session's own first answer to "what remains" called
  COMP coverage "not exhaustively audited." Re-checking the catalog
  (`translated/enemy_comp_EN.json`, IDs 252–359, validated by
  `patch_enemy_comp.py` against the full range) and the section-19 record
  count (119 records, 108 of which are the message-ID range, matching
  exactly) shows this range is completely covered. The correction is
  intentionally recorded here so the same mistake isn't repeated.


- **Help count / deferred triangle note** — the current item-help catalog has
  458 translated records (previous summary: 457). Its deferred records remain
  19 untranslated, 61 reserved and five source-undecided. Section 14 index 45
  is implemented in `item_help_EN.json` and covered by the native triangle-help
  CPU test; the older `menu_help_EN.json` deferred note is obsolete and must
  not be counted as another gap.
