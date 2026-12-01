# Compendium summoning list

Candidate: `/private/tmp/test_rr_compendium_list_20260910.iso`

SHA256: `efc5c0d9ffa9a60dc36fac303eff1affbbcf11d838a1cca4031b8007cbcfda3e`

The screenshot's summoning list is native function `0x89D44`. Its name
consumer calls `0x7E5D4` (texture text), unlike the previously repaired
registration list at `0x8B628` and shared detail pages. The new row adapter
resolves the native ID through `0x74360` and reuses COMP Analyse's styled
English name resolver, including the existing compendium 90-pixel variants.
The name starts at the original column, converted to the English renderer's
coordinate convention. Race abbreviations remain native because full race
names would consume the limited space before level and price.

All six sort captions now render in English: By Race, Law First, Chaos First,
High Level, Low Level, and JP Name Order. The last caption describes the
unchanged native Japanese-name ordering. The registration percentage caption
is now Registry. The sort and rate strings use new storage; original Japanese
source records are retained. The adapter and strings occupy verified free
executable padding at file `0x1738E0..0x173AE0`. Displaced code, source bytes,
relocations, allocation overlap, and loaded-segment boundaries are checked.

Three dedicated tests execute the complete summoning list, check every static
name ID, all six sort modes, empty and scrolling lists, and actual glyph
vertices. Original-versus-patched comparisons verify race draws, native
numeric prices and levels, highlight geometry, frame sprites, and screen
state. The final ISO's extracted EBOOT and regdata exactly match the patch
composition; all 22 compendium/list/Analyse tests pass against those bytes.
The full offline regression suite passes: 113 tests in 211.646 seconds.
User visually confirmed the summoning list on 2026-09-09 (9:58:37 PM
screenshot, “Looks pretty good.”): By Race, Registry, Ba, Pixie, Kabuso,
Knocker, and Nachtkobold render cleanly alongside levels and prices, with
Knocker highlighted. The other five sort modes retain CPU-test coverage;
this screenshot confirms the displayed By Race view.

Regdata, datapack, and EVE are byte-identical to the previous centered-detail
candidate. Statusw incorporates newer user PNG edits already present when
this task began; all eight imported PNG hashes match the current files.
The same 21 accepted pixel exceptions remain. No PPSSPP session or save data
was accessed, and no commit was made.

- [Build report](tools/compendium_list_20260910/verification.json)
- [Final ISO tests](tools/compendium_list_20260910/iso_tests.log)
- [Full regression log](tools/compendium_list_20260910/full_suite.log)
- [Asset preservation](tools/compendium_list_20260910/preservation.json)
