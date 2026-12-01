# Battle-results fixed text — 2026-09-09

Tracked from the user's 16:34:45 screenshot. The selected work is the muted
red results text; the two EXP labels are embedded in the user's section 19
artwork and remain unchanged. The earlier identification of the ITEM fragment
as a suffix was incorrect: it is native `なし` (None).

## Source and implementation

Native results function ELF `0x31AC4` draws each fixed Japanese character with
individual immediate glyph codes and calls to `0xC998`. There is no string to
replace in the ordinary translated EVE/menu catalogs.

| Original | English | Original instruction span (ELF, exclusive end) |
| --- | --- | --- |
| 魔石 | Life Stone | `0x31D68..0x31D98` |
| 宝玉 | Bead | `0x31DC0..0x31DF0` |
| なし | None | `0x32054..0x32088` |

`translated/battle_results_EN.json` records the exact native bytes and label
placements. `patch_battle_results.py` replaces only those blocks. Item names
reuse the existing shared item catalog; None is stored behind an unconditional
jump in its replacement block. Drawing reuses the inventory string renderer
with layer 5, original coordinates, and original disabled/active colors.
No extra code cave is allocated. The inventory generator now optionally
returns its symbol labels, without changing the generated inventory code.

The six replaced native JAL relocations are removed by compacting their ELF
relocation section and shortening its section-header size. Other relocation
entries remain identical and ordered. The native None continuation at 0x32088,
including its paired address relocation in the delay slot, is untouched.
Existing program segment sizes, binary length, rewards, input handling, and
save data are unchanged.

## Verification

Focused CPU tests execute the native results function through its drawing
phase, stopping before reward acceptance. They compare original vs corrected
numeric draw calls, reward buffers and unrelated native glyphs. Cases include
zero, mixed, 99 and 255 stone/bead counts, plus an actual item drop hiding None.
Tests verify dimmed/active colors, full glyph-quad horizontal bounds, unchanged
shared renderer bytes, exact relocation removal and allowed changed regions.

Candidate: `/tmp/test_rr_battle_results_20260909.iso`

SHA-256: `e86153cf10a3df03ec79620083fbcefed2ef56f8043856b660c87e179926c3aa`

Build/CPU evidence: `/tmp/rr_battle_results_20260909/`.
Readback confirms statusw, datapack, regdata and EVE are byte-identical to the
preceding radar candidate; all eight edited sprite PNGs match the new ISO.
Known pixel-width exceptions remain explicitly accepted by the build.

All 47 composed-ISO UI tests pass (`ui_tests_final.log`). The corrected test
fixture exactly matches the built EBOOT; an earlier preservation-test fixture
omitted the pre-existing fixed-message patch and was corrected.

## Remaining work

In-game visual confirmation of these three labels remains pending. Nonzero
item-drop names still use their native eight-cell loop at ELF `0x31C18` and
are a separate consumer to translate. Negotiation fixed/dynamic identity
answers are tracked separately and are not changed by this results patch.

## Additional runtime reference — 2026-09-09 16:36:44

User screenshot shows AA, EXP 56, native None (`なし`), Life Stone (`魔石`)
in white with count 1, Bead (`宝玉`) dimmed with count 0, and currency 28.
This provides a mixed-count visual reference: the English replacement must
preserve both the active Life Stone appearance and the dimmed Bead appearance.
The three native labels are within the existing battle-results patch scope;
the duplicate embedded EXP labels are a separate sprite edit.
The screenshot does not identify the running ISO, so it neither confirms nor
refutes installation of `/tmp/test_rr_battle_results_20260909.iso`. Visual
acceptance on that candidate remains pending.
