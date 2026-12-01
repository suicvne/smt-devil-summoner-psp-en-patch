# Menu help and shop choices — 2026-09-09

The screenshots exposed missing renderer coverage. The previous 157-string
menu patch covered the queued shop prompts (including the visibly English
“Buy items”), but did not cover title help, command help, or the shop's
persistent choice list. “Menus translated” was too broad a claim.

## Candidate

- ISO: `/private/tmp/test_rr_menu_help.iso`
- SHA-256: `eb90b6a8d0f33902c7da6d47b36c112f24fd38fd3e031857689225459e04e7a5`
- Build work directory: `/private/tmp/rr_menu_help_build`
- Build report: `tools/menu_help/verification.json`
- Difference/test summary: `tools/menu_help/validation_summary.json`
- Source-checked translations: `translated/menu_help_EN.json` at repository root
- Patcher: `JPtoEN_RealReRoute/tools/patch_menu_help.py`
- CPU execution tests: `JPtoEN_RealReRoute/tools/test_menu_help.py`

## Coverage added

65 additional records: 52 command/help records in regdata section 14,
all six title descriptions in section 30, and seven item/MAG shop choices
in EBOOT. The seven main command descriptions (COMP, Magic, Items, Equipment,
Status, Formation, Configuration), their static submenu/configuration help,
and the photographed Buy/Sell/Equip/Leave choices now use Latin glyphs.

The original 84-byte big-endian help records and 32-byte little-endian choice
records keep their locations and sizes. Each Latin character has a 0x1000 tag;
0x8000 END and 0x8001 newline remain native controls. All strings have an
explicit terminator and fit the original record and window budgets.

Native command-help glyph call ELF 0x3D6E8 and title calls 0x13CC4/0x13FC8
route tagged characters through the existing RR05 Latin geometry/advance
helpers. Untagged characters fall through to C998. These native calls retain
their R_MIPS26 relocations, so their new targets are written as ELF addresses,
without pre-adding the runtime base.

Shop hook ELF 0x79AC4 handles tagged characters in the existing persistent
choice renderer. It retains menu IDs, original allocation/clearing, coordinates,
and the record's current color. Untagged choices retain the native atlas path.
The shop coordinates are absolute and require offset neutralization; title
and command-help coordinates are already relative to C998 and do not.

New helper code occupies file 0x140400..0x140560 (352 bytes). The preceding
menu entry cave is now bounded at 0x140400 to prevent future overlap.
The integration builder additionally patches and verifies the regdata extent
at ISO offset 0x6480000, size 0x3CB10. It still starts from the verified
original ISO and refuses to overwrite it.

## Validation

All 12 tests in the two menu suites pass. Tests execute the original loops
after PSP relocation, intercepting glyph draws to verify letters, variable
spacing, newlines, title fading, shop colors, clearing by ID, native fallback,
stack balance, and rejection of occupied caves or invalid source records.
The title test runs all six records at three alpha values. Static command
help runs every translated record. Existing 157-string queue, dynamic name,
MAG formatting, and replay tests also pass.

The new ISO differs from the previous menu ISO by exactly 4,343 bytes:
393 EBOOT bytes and 3,950 regdata bytes, all within the declared new patch
regions. Every other ISO byte is identical, including EVE, the demon-name
table, and datapack. Sprite files were not edited.

PPSSPP visuals for this new candidate are pending. The user's screenshot
confirms that the previous build rendered “Buy items”; it does not validate
this new candidate or all other menu paths.

## Remaining scope

This is still partial menu coverage. Section 14 records 11 and 17 retain their
native confirmation text because YES/NO positions need a separate layout
patch; 15 and 55 contain dynamic item/demon names; 45 contains an unidentified
controller-button glyph (0x0671). The catalog records these five omissions.
Other shop families (recovery/bar, etc.), actual inventory item/spell
descriptions, and additional UI consumers remain separate work. The Japanese
name-order sort keeps its original ordering; its help says so explicitly.

Sprite extraction already exists. The user owns manual sprite editing;
previously identified PNGs should not be changed by the agent. Main embedded
text targets are statusw sections 0004, 0006, 0007, 0008, 0009, 0014, and
0019; 0018 is optional. Datapack section 0002 needs a usage map before editing.

For the next ordinary play session, cold-boot this ISO and load an in-game
save, so an old save state's code/data do not replace the new executable.
Check title help, the seven main commands, and Buy/Sell/Equip/Leave when
convenient, alongside the existing dialogue/name checks. No negotiation grind
or isolated memory-reading session is required.

## Reproduce

```sh
/tmp/rr12-test-venv/bin/python -m unittest discover -s JPtoEN_RealReRoute/tools -p 'test_menu*.py' -v
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py --output /tmp/test_rr_menu_help.iso --work-dir /tmp/rr_menu_help_build --report JPtoEN_RealReRoute/artifacts/tools/menu_help/verification.json
```

## Continuation candidate — 2026-09-09

The street/item-help/Goumaden/config batch is documented in
[ui_continuation_integration.md](ui_continuation_integration.md). Its separate
candidate is `/tmp/test_rr_ui_continuation.iso`; the prior menu-help ISO and the
user's gameplay confirmations above remain preserved. The builder now includes
source-checked item help, service/race tables, packed street cells and config
labels. See the continuation report for the new catalog locations, required
fusion README key, 31 regression/18 candidate CPU checks, exact ISO comparison,
font-overlap findings, and bundled gameplay checklist. No new runtime confirmation
is implied by these CPU checks.
