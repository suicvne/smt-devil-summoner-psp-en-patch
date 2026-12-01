# Compendium status repair audit

Candidate: `/private/tmp/test_rr_compendium_repaired_20260910.iso` (409,468,928 bytes).
SHA256: `f91516ca1ede5a4859493dc811fd4e522504bbf318db924abb118eaa24be0912`.

The earlier report missed a broken shared race reader and misidentified the
Summon text as a sprite. The two header paths are stats and affinity/skills
pages; the two skill paths calculate MP and percentage-HP costs. These are
verified by executing the original paths and comparing their behavior.

## Changes

- The full `0x865B8` detail pages use the existing COMP analysis English
  name/skill resolvers. Header names begin at x=82, leaving room for full races.
- Shared race helper `0x8A328` reads the translated byte table, preserving
  coordinates, layers, colors, native fallback, and all four callers.
- Shared name helper `0x8A450` uses the same English names and compact variants
  as COMP analysis. It retains layer 6, gray/white colors, and 15-pixel custom
  name spacing. The analysis paths retain 14-pixel custom name spacing.
- The narrow compendium list uses the COMP analysis columns x=21/92 and
  110-pixel name budget; wider detail names remain full-length.
- Summon comes from the six-byte legacy text record at EBOOT file `0x10D3BC`,
  `a9 0a 06 07 00 80`. Parent `0x8A4E8` copies it onto the stack before the
  text call at `0x8AA48`. That call now renders “Summon” in English, using spare
  space in a displaced skill loop. It fits inside the native frame. Native
  Triangle artwork, blink, eligibility, page visibility, and input remain intact.

## Verification

Ten independent compendium tests execute both complete detail pages, the
parent screen, all 319 name IDs, all 42 races, all 208 skill names, native
custom-name buffers, white/gray styles, blank-row compaction, and MP/HP costs.
Original-versus-patched comparisons cover sprite calls, numeric draws and state.
The parent tests exercise button visibility, blink phases and Triangle input.
Renderer tests execute actual glyph rendering and check final vertices against
race/name, skill/cost, list/level and button boundaries. These are CPU and
geometry checks, not a PPSSPP screenshot comparison.

The full regression suite passes: **110 tests in 196.278 seconds**.
Nineteen compendium and COMP analysis tests also pass against the EBOOT and
regdata read back from the final ISO; those bytes exactly match the tested
patch composition. The additional list geometry assertions pass separately.
The build retains exactly the same 21 previously accepted pixel exceptions.

The preservation audit compares every ISO byte against the prior compendium
candidate. EBOOT changes are confined to reported patch/relocation regions;
regdata, statusw and datapack are identical. All eight user-edited sprite PNGs
match the built pixels exactly. EVE changes are confined to location 1, which
was being edited concurrently by the user. Its current source changed again
after this build; this ISO contains the dialogue snapshot taken during the
build, not subsequent edits. Those edits were not modified by this task.

No live PPSSPP process, debugger, save state, or settings were accessed.
Ordinary-play visual confirmation remains pending. No commit was made by this
task (the user committed interim work while it was running).

## Evidence

- [Full regression log](tools/compendium_repaired_20260910/full_suite.log)
- [Build report](tools/compendium_repaired_20260910/verification.json)
- [ISO regression log](tools/compendium_repaired_20260910/iso_tests.log)
- [List geometry log](tools/compendium_repaired_20260910/list_geometry.log)
- [Preservation results](tools/compendium_repaired_20260910/preservation.json)
- [Original disassembly](tools/compendium_repaired_20260910/source_disassembly.txt)
- [ISO test runner](tools/compendium_repaired_20260910/iso_tests.py)
- [Preservation audit script](tools/compendium_repaired_20260910/audit.py)
