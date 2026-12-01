# Compact compass and English floor labels — 2026-09-09

The user screenshots establish that the preceding fixed 144-pixel-wide panel
was unnecessarily large. Library also retained the native 階 floor suffix.
This supersedes the preceding layout choice, without attributing anything to
sprite runtime failure.

## Result

- No floor: split multiword names at the most balanced space when needed.
  Yarai Ginza renders as `Yarai` / `Ginza`, inside the native 80-pixel panel.
- With a floor: reserve the second row for `1F`, `2F`, `B1F`, etc.; Library
  remains inside the native 80-pixel panel. Zero floor produces no floor label.
- The label budget starts at 64 pixels and grows in eight-pixel increments only
  when required. The native right edge remains x=406. Existing center-strip
  tiles fill the extension, with native border artwork and unchanged font metrics.
- All three compass positions use the same adaptive behavior. Native records,
  the 24 English location names, and map-title name behavior are retained.
- Compass frame hooks at ELF 0x1641C and 0x16440 prepare adaptive geometry and
  render the English floor respectively. The floor formatter covers signed byte
  values -128..127. Map-title floor formatting is a separate unmodified consumer.

## Allocation and guards

Main code: file 0x13FCB0..0x13FF30; background helper: 0x1400B0..0x140200;
string table/state: 0x1727C8..0x172B80; floor helper: 0x172B80..0x172CB8.
The RR12 reservation ends at 0x1400B0; its emitted code ends at 0x1400AC.
Original zero bytes, allocation sizes, source signatures, call instructions,
delay slots, executable segments, and relocations are strictly guarded.
Runtime state is held in the allocated eight-byte table prefix. Each frame
updates the native three-position x values; no font data is changed.

## Verification

Ten focused tests pass: all 144 native records, all three positions, all 24
names with and without a floor, actual native final glyph/background vertices,
continuous fill for both text rows, extension UVs, signed floor formatting,
native fallback, original record preservation, and strict rejection guards.
All 38 composed-ISO CPU tests pass. This is CPU/vertex evidence, not a claim of
PPSSPP visual acceptance. The ordinary playthrough remains the final audit.

Built with build_rr08_test_iso.py:
`/tmp/test_rr_compact_compass_20260909.iso`

SHA-256: `370e1fd17563be1d275ac177ebc3229d2f6532b75b18742d483354b1257997d8`

Build report: `/tmp/rr_compact_compass_20260909/verification.json`.
The overflow reporting option is limited by an exact equality check against
all 21 previously documented baseline exceptions; no new exception is accepted.

Final ISO comparison with the preceding icon-refresh repair finds 1,719 changed
bytes: 1,650 inside the union of the old/new location patch regions and 69 in
concurrently edited location-0 dialogue. All other ISO bytes are identical.
Every current dialogue source hash matches the built report. Decoded statusw
sections 4/6/7/8/9/14/19 exactly match current PNG pixels. Existing English,
fonts, icon untracking and artwork are preserved. No commit or publishing.

Audit and test logs: `artifacts/tools/compact_compass_20260909/`.
City/district banner attribution, overworld destinations, unmatched elevator
labels, other floor consumers and prior full-game coverage gaps remain open.
