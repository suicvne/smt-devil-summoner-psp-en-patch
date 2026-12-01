# Live text repair — 2026-09-09

Candidate: `/tmp/test_rr_live_text_repair_20260909.iso`.
SHA-256: `db2b5e820d2b31a3781fee9c488e2ed1335ed5799785647d46224ab29253fd8a`.
Built through `tools/build_rr08_test_iso.py`, with local sprite integration.
The prior candidate and baseline were not overwritten. No PPSSPP session was
run: this is a CPU-tested repair candidate, not visual acceptance of the shop.
The user's demonstrated failure of the preceding candidate remains authoritative.

## Shop description repair

The actual shop description chain is ELF `0x92E7C -> 0x9F89C -> 0x9EEA8`.
The wrapper reads section 4, one-based ID, stride 104, record+20; callers include
`0x94F68`, `0x95BB0`, and `0xAE56C`, supplying panel coordinates `(80,32)`.
`0x9F89C` byte-swaps each word, handles native end/newline controls, and queues
printable words with native-atlas mode 1. It did **not** recognize help's
`0x1001..0x1060` tags. The earlier `0x3D610` tests missed this consumer.

The Medicine ID 215 test reproduces the mismatch from the broken ISO itself:
first queued words are `0x1012, 0x1029` with mode 1 and 15px spacing. Baseline
instead queues native `0x014B, 0x0164`; it does not contain this tagged Medicine
record. The repaired ISO queues Latin `0x12, 0x29` with mode `0x5252`, at x=80
and x=93. This establishes a CPU-level cause consistent with the screenshot's
oversized atlas fragments. GPU output still needs ordinary-play validation.

The new hook at `0x9F940` selects the existing Latin queue/replay only for valid
tags. Native words keep the original queue path. Space skips drawing but advances;
newlines and terminators remain in the original loop. Coordinates, layer 6,
white color, frame replay and native clear behavior are tested.

Also repaired the separate direct description loop `0x3EB54`, at its glyph call
`0x3EBF8`. It is used by inventory/equipment help pointer consumers, including
`0x6E40C`; record pointers are assembled in inventory loops around `0x30C40`,
`0x39698`, and `0x2EF64`. This loop needs its own cursor correction: it has
already applied a 16px advance before calling the helper. All 457 translated
item/spell descriptions execute through it in tests. The pre-existing command
help loop `0x3D610` remains covered separately. All 256 translated section-4
records also execute through the actual shop wrapper and queue replay.

No additional shared help records were changed in this repair. These tests cover
the traced consumers, not proof of exhaustive game-wide rendering. Readers that
copy native names (e.g. dialogue insertion) are unaffected because names remain
native. Section 14/30 help and persistent service choices retain their existing
separate tests and limitations.

## Inventory and equipment names

New `patch_inventory_names.py` hooks four native eight-cell name loops:

| Glyph call, ELF | Native source / loop state | English route |
| --- | --- | --- |
| `0x30BE8` | ID-1 at caller stack+8; pointer in s0 | direct, layer 5, native color |
| `0x39610` | ID-1 in s6; pointer in s1 | direct, layer 5, native color |
| `0x48518` | ID-1 at caller stack+0x54; pointer in s0 | direct, layer 5, native color |
| `0x2EF38` | equipment ID at s1+0x50 | direct, layer 5, white |

The shared shop catalog supplies all 91 names, including Randall Knife and
Jambiya. A match draws the complete English name and finishes the native
fixed-cell loop; a miss retains the original glyph call. Tests run the actual
loops, including null-cell early termination on native fallback, and preserve
coordinates, color and stack behavior. This extends the two existing shop
wrappers without changing their English prose or shared regdata name records.

Added item 239, **Golden Pill**, for the user's `金丹` finding. The extractor
spells its source `金<0x0666>` because its character table ends before that atlas
glyph; the catalog retains the exact decoded source and bytes, with a note that
the user identified 丹 visually. All previous 90 English names are unchanged.
Spell-list names and uncatalogued item names remain open.

## Negotiation comparison and exact limits

Location 12 EVE entries 13–16 (pointer file offsets `0x1D08DA..0x1D08E0`) contain:
“I will not tell you”, control `0x8016`, control `0x8015`, “It does not matter”.
The “Mister, who are you?” speech occurs at pointer file `0x1D09B8` and again
elsewhere in that location. The four-option arrangement is a controlled fixture;
the live selection/result-command chain for that exact saved prompt was not
replayed or asserted from its screenshot.

`0xAB4B0` routes ordinary packed English through RR06 at `0xAB780`, but negative
control words use its jump table at ELF `0x178A38`. `0x8016` branches to `0xAB930`,
reads EBOOT file `0x1CC938` (葛葉キョウジ), then calls the separate native option
renderer `0xAB3AC`. `0x8015` branches to `0xAB908`, reads three native cells at
`DATA_BASE+0x3F6CFE`, and uses the same native renderer, with mode 0 rather than
mode 1. These paths bypass the packed-English cave.

`compare_paths.py` executes the same four entries from each ISO's actual EVE
through `0xAB4B0`, with identical synthetic state and a deliberately specified
three-cell dynamic buffer. Baseline, broken and repaired candidates produce
identical direct draws, native queued glyphs, dynamic-call arguments and colors.
The native static option queues 葛葉キョウジ; the synthetic dynamic buffer queues
平. This is **not** evidence that the user's saved buffer contained that fixture,
nor that the intended lower-left answer is simply 平. It demonstrates an
uncovered dynamic renderer and excludes a difference for the tested state only.
Regression status remains unconfirmed until the same live prompt/state is
compared. No negotiation source, renderer or dynamic buffers were patched here.

## COMP body trace

`逃げるが勝ちかい` starts at regdata `0x2EAEE`, in **section 19**, not the item,
spell or menu-help tables. Section 19 starts at `0x2D480`; its first `0x400` bytes
are a 512-entry big-endian pointer table. Message **257** points to body word
`0x937`, resolving exactly to `0x2EAEE`.

`0x6C0F8` loads the section-19 pointer into `DATA_BASE+0x3EC09C`.
`0x6C26C` resolves the message pointer and processes the body. Native `0x8000`
ends it, `0x8001` changes line, and `0x8010` calls timing helper `0x6C3FC`.
The actual source suffix repeats `・, 0x8010` three times, so delay words must
not be translated as punctuation or blindly sent as glyphs.
`0x6BFD4` stores eight-byte glyph queue records at `DATA_BASE+0x3EC0A0`;
`0x6C028` replays them through `0xC998` at call `0x6C080`. This is a distinct
native queue, not RR05 dialogue or the shop queue. No COMP patch is included;
its text, controls, pacing and geometry need a dedicated implementation/test.
Source punctuation does not establish the visual correctness of the screenshot's
trailing marks.

### Enemy COMP report — 2026-09-09 16:36

The new screenshot shows `ニゲル、ナドトハ・・・` beneath the ENEMY header,
while the user reports player COMP text is translated. Matched the visible line
to original regdata section 19, message **253**, body offset **0x2EA76**.
Its decoded source is `ニゲル、ナドトハ・<8010>・<8010>・<8010>`.
This confirms untranslated enemy message coverage in the native COMP family;
it is not text embedded in `statusw/section_0019.png`. The player's working
COMP output does not establish coverage of this enemy message table.

Track next: translate the enemy COMP bodies and integrate their native queue
with English rendering, preserving timing controls and the working player path.
Suggested wording for this line: “You dare flee...”. Acceptance requires the
same enemy response in English, correct pauses and red-panel bounds, plus a
player COMP regression check. This report adds tracking only; no ISO change.

## Locations

The compass consumer is now traced: location table base file `0x17D900`, stride
32, glyph field +2; Yarai Ginza is row 8 at `0x17DA02`. Callers such as
`0x19B08`, `0x1B31C`, and `0x1F2C8` pass this field to `0x16354`, which copies
only eight bytes into `DATA_BASE+0x378704`. The active compass path `0x163F8`
calls `0x1670C`; its native four-cell glyph loop calls `0xC998` at `0x16784`.
This establishes string rendering, not a baked compass name sprite.

The original name uses four 16px cells (64px full glyph span). With unchanged
metrics, “Yarai Ginza” requires 81px advance / 90px final-quad span. No truncation,
font adjustment, metadata overwrite or undocumented pixel exception was used.
The compass remains Japanese pending a layout-aware replacement that handles
its eight-byte copy and the other location names.

City/district banners and destination-list consumers remain **unconfirmed**.
Decoded native EBOOT/regdata searches did not locate the complete screenshot
labels; this negative result is not proof that they are sprites. The compass
trace does not establish their source or renderer. No artwork was edited or
assigned to the user without an asset trace.

## Validation and preservation

- 45 regression tests; 29 tests against the final ISO's combined EBOOT/regdata.
  GPU-facing draws are intercepted: no PPSSPP visual/navigation acceptance.
- Same 21 documented pixel exceptions as the preceding live candidate, exact
  report equality. New names retain strict 120px full-quad bounds; help retains
  strict source, record size, control count and width checks.
- Added helpers: file `0x13FF30..0x13FFF4` (196 bytes). Shop map now has explicit
  limit `0x13FF30`; its 91 entries end at `0x13FF0C`. Inventory code is
  `0x140A80..0x140C0C` (396 bytes), limit `0x140CB8`; replay's allocation now ends
  at `0x140A80` and its existing code ends at `0x140A74`. Shop strings occupy
  `0x1727C8..0x172BBF`, below `0x172CB8`. Original-zero, occupied-cave,
  executable-segment and expected-relocation guards remain active.
- All new glyph-call hooks retain native JAL relocations and delay slots.
  The builder checks the combined patch composition and final readback.
- Baseline differences: EBOOT 1,791 bytes; regdata 17,379 bytes. EVE, datapack,
  statusw and all bytes outside audited extents are identical. Relative to the
  broken candidate, regdata is unchanged; only EBOOT changes.
- All 542 native item/spell names and all untranslated/reserved help are intact.
  Help integration counts remain 457 translated, 19 real untranslated,
  61 reserved, 5 source-undecided. These counts do not mean universal rendering.
- Sprite stage checked 45 local sheets, all unchanged at build time. No font
  artwork, advance/bearing data, or sprite files were edited. Existing English
  prose was preserved. Concurrent user staging and commits were observed and left intact;
  this session did not stage, commit, reset, untrack or publish anything.

Evidence is in `artifacts/tools/live_text_repair_20260909/`: build report,
coverage/readback, regression and final-candidate logs, and reproducible
three-ISO path comparison. The comparison script runs from repository root and
uses the existing `/tmp` candidates.

## Remaining work and ordinary-play checklist

Retain the prior exact help IDs and reserved/dynamic distinctions in
`live_text_20260909.md`: help section 4 IDs 39/40/47/51/60/105/146–149/168/169/
188/189/207/208/278, section 5 IDs 119/120; native-undecided 125/129/141/222/225.
Service/config families, fusion-symbol explanations, section 14 confirmations
11/17, dynamic help 15/55, RR12 dynamic names 256–260 and reserved 305/313–319
remain unchanged. Locations, COMP body, negotiation dynamic/static native
options, spell names, other item IDs/consumers and full-game QA remain open.

1. On the next ordinary shop visit, check Medicine's two description lines,
   switch a few items, inspect Golden Pill, then close/reopen buy/sell.
2. Check Randall Knife/Jambiya and equipped names in inventory/equipment;
   inspect descriptions and selection colors while changing rows.
3. Continue normal play with save/reload and naturally encountered battles or
   negotiations. No separate grind or reconfirmation of the old defects is
   requested. COMP, locations and the negotiation options are known open work.

## User runtime follow-up — 13:46–13:47

The user now visually confirms readable Medicine shop help, Golden Pill, and
other visible English shop names. The earlier corrupt Medicine panel is absent
in this screenshot. Randall Knife/Jambiya appear in inventory, and Randall Knife
appears in equipment. Readable selected-item/equipment help is also shown.
This supersedes the earlier absence of visual evidence only for those frames.

The remaining visible Japanese names are missing catalog entries, section 4
IDs 86/87/113/129/130/150/151/170/171/190/191. They are not already-translated
names failing to reach these consumers. Most visible armor/accessory names,
equipment stat/category labels and the recommended-equipment heading remain
untranslated. See the latest STATUS entry for exact source names and limits.
No additional implementation or candidate accompanies this feedback update.
