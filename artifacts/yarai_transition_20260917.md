# Yarai / Yatou Building transition investigation — 2026-09-17

Reported sequence: load a save, leave Yarai Ginza shopping, enter Yatou Building, encounter the police officer, exit and appear outside the usable overworld grid.

## Verified findings

The officer dialogue is in translated/eve/loc_0000.json:872. The nearby ticket dialogue identifies the building as Yatou Building.

Direct extraction of each local ISO executable and comparison against the pristine executable shows:

| ISO | Changed bytes in native overworld region | Changed first destination markers |
| --- | ---: | ---: |
| smtds-en.iso | 157 | 17 |
| smtds-en-library-fix.iso | 0 | 0 |
| smtds-en-playtest-20260910.iso | 0 | 0 |
| smtds-en-playtest-fixes-20260910.iso | 0 | 0 |

The compared region is file 0x172CB8..0x1786F8. Destination markers were independently parsed across all six 35x35 grids at 0x172F18. The 17 differences in the old ISO comprise seven altered existing destinations and ten introduced IDs. See yarai_transition_20260917.json for executable hashes and coordinates.

The generic smtds-en.iso still contains the original defect; the repaired candidates were saved under different filenames. The fix has not regressed in the on-disc map data of either later playtest ISO.

## Limits and next evidence

The actual played ISO and whether the save was an in-game save or emulator state are not yet known. Do not attribute this report to an old build without that information. A restored emulator state could restore old runtime memory, but that has not been demonstrated here. If a corrected ISO was cold-started using an ordinary save, the specific police refusal/exit path needs runtime reproduction and destination/state tracing; preserved static map bytes do not prove all runtime paths correct.

The existing Unicorn investigation exited with status 132 on this host before producing results. This investigation therefore used standard-library binary comparison and marker parsing, and does not claim a new native-instruction or gameplay reproduction. No gameplay patch was changed.

## Exact played ISO identified

The user identified `smtds-en-title.iso` (the 2026-09-10 title build) and confirmed a normal in-game save. Its extracted executable is byte-for-byte identical to the old `build-out/smtds-en.iso` (zero differing executable bytes), SHA-256 `07e831825da5803eb461feb027eb90e2019aec3f3d0fd13fc4b705345a1dd347`. It retains all 157 modified overworld bytes and the same 17 marker differences. This definitively establishes that the played ISO lacks the library repair. The exact Yatou runtime destination remains unmapped, but the previously proven general return-position defect is present in the played executable. Use `build-out/smtds-en-playtest-fixes-20260910.iso` for the corrected build and retest from the pre-transition in-game save. No user ISO or save was modified. Exact comparison results: `yarai_title_iso_20260917.json`.
