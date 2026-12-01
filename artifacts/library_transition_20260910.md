# Library transition investigation — 2026-09-10

The user reproduced this on hardware, starting a new game with the latest
`build-out/smtds-en.iso`: overworld conversation/library entry leaves an `H`,
and leaving the library places the player outside the usable map.

**Update:** Repairs are now implemented; see the repair section below. The
original investigation and its limitations remain recorded here.

This investigation reads that ISO directly. Its EBOOT SHA-256 is
`07e831825da5803eb461feb027eb90e2019aec3f3d0fd13fc4b705345a1dd347`.
No gameplay patch or ISO was changed. Findings below distinguish executable
reproductions from remaining hardware attribution.

## Confirmed: patches overwrite the native overworld map

The native map array occupies file `0x172F18..0x176884`: six 35×35 grids of
16-bit cells. Two patches incorrectly treat zero-valued map cells as free space:

- `patch_inventory_names.py`: equipment submenu helper/text allocation
  `0x173820..0x1738E0`.
- `patch_demon_analysis.py`: compendium list helper/text allocation
  `0x1738E0..0x173AE0`.

The inspected build changes 157 bytes within the map array. These are persistent
on-disc changes; neither visiting the equipment menu nor opening the compendium
is required to trigger them.

The native return-position search at ELF `0xA1C9C..0xA1D70` scans all six grids.
Cells whose low-byte high nibble is `0x10` or `0x20` are destination markers;
the high byte is the destination ID. It uses the first matching cell to select
map and coordinates. Injected instruction and English-string bytes accidentally
satisfy that format before the actual destination cell.

Running those native MIPS instructions in Unicorn against original and patched
EBOOTs confirms these changed destinations (coordinates are native grid x/y):

| Marker ID | Original map, x, y | Patched map, x, y |
| --- | --- | --- |
| 48 | 1, 17, 28 | 1, 3, 4 |
| 49 | 1, 8, 8 | 1, 33, 4 |
| 51 | 1, 29, 28 | 1, 19, 3 |
| 54 | 1, 9, 25 | 1, 0, 5 |
| 58 | 1, 11, 17 | 1, 2, 4 |
| 96 | 3, 29, 14 | 1, 34, 4 |
| 104 | 3, 21, 29 | 0, 5, 33 |

There are also ten newly introduced marker IDs, including ID 202 outside the
native 160-entry destination-index table. The audit reports all encoded IDs;
it does not claim that every false ID is reachable through normal gameplay.
Other native map readers include ELF `0xA695C`, `0xA6C18`, `0xA6E1C`, and
`0xA703C`; overwriting this shared grid can affect movement as well as returns.
The complete collision routine was not executed in this investigation.

**This proves a return-position defect independently of any text rendering.**
The library's runtime destination ID is not yet resolved, so the exact library
exit has not been reproduced end to end. This is nevertheless a concrete,
severe defect in the reported build consistent with the observed failure.

### Why earlier checks missed it

`artifacts/equipment_submenu_20260909.md` incorrectly declares this space free
because the original bytes were zero, no other patch claimed it, and it belonged
to an executable segment. Those conditions do not establish that the game does
not read it as data. The original-zero/occupancy guards in both patchers share
that mistake.

The existing overworld preservation test compares the overworld-patched image
with an intermediate base which already contains the equipment patch. Therefore
it cannot detect the earlier map damage. It also does not include the later
compendium patch. Final integrated map bytes must be compared with the pristine
original, not an already patched intermediate.

## Reproduced condition for the persistent H; initiating caller remains open

The banner starts with `Hirasaki City`. Native font initialization allocates
blank glyphs in slots 0 and 1. The allocator at ELF `0x9EEA8` scans from slot 0,
but the normal clear routine at `0x9EFD0` deliberately clears only slots 2–253.
The free routine at `0x9EFA0` permits freeing slots 0 and 1.

The audit runs the actual patched banner composition and native queue routines:

1. With both reserved slots intact, compose the banner and clear the queue three
   times: no English glyph remains.
2. Free slot 0 through the native free routine, then compose the same banner:
   its first `H` occupies slot 0 and survives all three clears.
3. Repeat with slot 1: the same single `H` survives.

The retained glyph is code 18 (`H`), tagged `0x5252`, at screen position
`(84, 226)`, layer 9. Thus a mistakenly released reserved slot explains both the
specific letter and persistence across ordinary clears.

**The slot release is an injected test precondition.** The conversation path
that causes it in gameplay has not been captured. It could be stale/incorrect
handle bookkeeping; that remains a hypothesis. No claim of a full hardware
reproduction, or a confirmed common cause linking the two symptoms, is made.
The map defect above does not depend on this condition.

## Repair work identified

1. Move both equipment and compendium allocations out of the map into storage
   whose original ownership is established. A zero-byte survey is insufficient.
2. Add a final-build guard preserving the entire original map array, plus native
   return-search regression coverage. Keep equipment and compendium tests.
3. Trace dialogue handle allocation/freeing around the transition, especially
   releases of handles 0/1. Repair ownership or ensure transient banner glyphs
   cannot use persistent slots; preserve the legitimate native reserved slots.
4. Build a corrected candidate and retest overworld → library → overworld on
   hardware, including a conversation before entry and multiple transitions.

## Reproduction

Run from the repository root:

```sh
.venv-rr/bin/python tools/audits/investigate_library_transition.py build-out/smtds-en.iso
```

The audit reads the ISO without modifying it, independently parses the map,
and asserts that native MIPS search results match the parsed first markers for
every differing destination ID. It also asserts the three glyph-lifecycle
outcomes. Detailed output is saved in `artifacts/library_transition_20260910.json`.

## Repair implemented

Candidate: `build-out/smtds-en-library-fix.iso`; distributable patch:
`build-out/smtds-en-library-fix.xdelta`.

- Equipment helper now occupies file `0x73F38..0x73F88`, the original
  DNAME/DISTRICT/CITY handlers which RR12/RR11 already bypass. Guards require
  all three dispatch redirects, unchanged displaced bytes, no outside direct
  entry or remaining relocated pointer, and executable storage. Only those
  handlers' old relocations are removed. Battle-results relocation compaction
  now preserves removals performed earlier in the pipeline.
- Compendium list helper is bounded to file `0x172C80..0x172CB8`, the unused
  tail after the translation's floor helper. The floor helper's own limit now
  excludes that allocation. Six English sort labels use the last 16 bytes of
  their original 32-byte slots, after the original native terminators. This
  preserves the separate native consumer at ELF `0x88E34`. Registry fits its
  original 11-byte slot, whose consumer is already redirected.
- Overworld text uses a 20-byte allocator entry in the retired FNAME handler
  (file `0x73EF0..0x73F04`). It starts the native allocation search at slot 2,
  preserving the native index and texture-address calculations, capacity limit,
  failure return, and persistent slots. Both English and custom native city/
  district paths use this entry. This closes the reproduced persistent-H path
  without requiring a speculative change to conversation cleanup.
- The final build rejects ANY difference in native overworld data
  `0x172CB8..0x1786F8`, including damage introduced by later patchers.

Regression coverage includes released slot 0, slot 1, both slots, default and
custom banners, repeated clears, queue exhaustion, retired-handler reachability,
shared compendium label preservation, and rejection of the previous map writes.
The final-image audit in `artifacts/tools/library_fix/transition_checks.json`
checks original return-marker coordinates and the stuck-H reproduction against
bytes extracted from the delivered ISO. Build/patch verification is in
`artifacts/tools/library_fix/verification.json` and the generated release note.

Hardware confirmation (2026-09-10): the user reported, "H didn't appear. No
longer stuck when entering/exiting library." Both reported symptoms are now
confirmed resolved on hardware. The original conversation caller freeing a
reserved slot remains untraced; the repaired banner no longer depends on those
slots remaining allocated.

### Completed validation

- Final ISO SHA-256: `85dc16f91dd1f25f8571290b374149adcbfc37d800745f1acea0c0dddefdb4e0`.
- Final ISO audit: zero modified map bytes, no changed destination results,
  no English glyph surviving any of the three repeated-clear cases.
- 11 overworld tests pass, including custom/default names, both freed reserved
  slots, queue exhaustion, and required FNAME dispatch redirection.
- 14 compendium tests pass against the final ISO. The additional shared-label
  preservation test also passes against that ISO.
- Full suite: 154 tests run, one skipped. Two failures were a changed guard
  error string and a pre-existing launcher test assuming the user's title was
  null. The guard message contract was retained and the launcher test now uses
  an explicit temporary null-title config. Both pass on targeted rerun; all
  other executed cases passed. The whole suite was not repeated after those
  test-only/message corrections.
- Build preserves the existing exact 21 width exceptions; no new exceptions.
  Xdelta decode/reconstruction verification passes. `git diff --check` passes.

Logs are stored alongside the build verification report.
