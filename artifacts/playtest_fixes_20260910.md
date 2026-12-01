# Fixes for the 2026-09-10 runtime notes

Source report: `artifacts/tools/playtest-20260910/runtime-notes.md`.
The original report and screenshots are retained as observations of the old ISO.

## Translation and renderer fixes

- Location 12, entry 39: “How do you know?” → “How so?”. The shorter right-column
  reply preserves the question and clears the box edge.
- Location 12, entry 236: “lie- amazing mean…” → “You liar! / You are a real
  meanie, / Mister...”.
- Location 12, entry 240: “Mister, you dummy!! / why !!” → “Mister, you dummy!! /
  Why won't you say you weren't / bullying them?!”.
- The identity choice is **not saved player-name data**. `0x8016` dispatches via
  the jump table at ELF `0x178A38` to `0xAB930`, which reads the fixed native
  葛葉キョウジ record at EBOOT file `0x1CC938`. All 13 English uses in locations
  7, 12, 15 and 18 now say “Kyouji Kuzunoha” as ordinary translated text. Original
  Japanese catalog fields remain intact. This also covers subsequent dialogue
  references to that fixed identity. The separate dynamic `0x8015` path remains
  untouched; it is not the fixed Japanese answer reported here.
- Battle rewards previously bypassed the English inventory path. Added the
  native glyph call at ELF `0x31C50` to the inventory hooks. The new stub reads
  the one-based item ID from `s3+0x10`, uses the existing 264-name catalog, and
  ends only the inner eight-cell loop after drawing English. The native outer
  loop still selects and orders up to four drops. Uncatalogued names fall back
  to the original glyph call. No item records, quantities, or reward state change.
  Branch delay-slot packing keeps the code within its existing 396-byte cave.

## HP/MP observation: original behavior

The compact panel's original block at ELF `0x2AD50..0x2AE64` draws symbol 12 (H),
HP digits, and symbol 13 (M). A zero maximum MP branches at `0x2ADB8` to three
symbol-11 dots at `0x2AE04..0x2AE5C`. Nonzero maximum MP instead draws the MP value.
This explains the observed H/bar/79/M... arrangement without a translation change.

The rebuilt ISO and original EBOOT have identical HP/MP instructions, small-symbol
renderer `0xC7E0..0xC890`, and descriptors at ELF `0xEC170` (24-byte records).
The H/M/dot descriptors sample datapack sheet 6 at y=120, x=96/104/88 respectively.
That entire sheet is byte-identical to retail in the new ISO. CPU tests compare
original and patched drawing arguments for zero and nonzero maximum MP.
Existing emulator texture replacements were enabled during the reported playtest;
their visual effect is not certified by these ISO checks.

## Emulator/tooling observations

The notes identify host audio and WebSocket debugger crashes, with no established
failure in game code. No emulator source is part of this repository. The reported
successful workaround—persistent WebSocket input with explicit frame durations—
remains applicable. This fix does not claim to repair PPSSPP itself.

## Candidate and validation

- ISO: `build-out/smtds-en-playtest-fixes-20260910.iso`
- SHA-256: `4d33c929a0c7cf912842931b9c78f77b390b9f5fdb7e109d9319cd1fa3d13502`
- Xdelta: `build-out/smtds-en-playtest-fixes-20260910.xdelta`; reconstruction passed.
- Static verification: `artifacts/tools/playtest-fixes-20260910/verification.json`.
  The exact existing 21 build width exceptions remain unchanged.
- New choice tests execute `0xAB4B0` with the translated location-12 entries,
  verifying English identity rendering, the shorter reply, and right-edge bounds.
- Results tests execute the native results flow for all catalog drops in batches
  of four, reserved-item fallback, zero/nonzero rewards, final glyph vertices,
  counts, colors, and unchanged reward state.
- No new PPSSPP playthrough is claimed. No game save or emulator state was altered.

The full regression run passed 159 tests and 8,834 subtests, with the Tk-dependent
preview module skipped, and exposed one stale test address: inventory renderer
compaction moved its terminal delay slot four bytes earlier. The overworld test
now derives that address from the generated code and still proves that claiming
an executable delay slot is rejected. The complete overworld module passed on
recheck; logs are saved alongside the build report. No production change was
needed after the build.
