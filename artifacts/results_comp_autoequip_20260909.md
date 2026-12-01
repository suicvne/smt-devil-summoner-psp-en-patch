# Results layout, enemy COMP, and auto-equip — 2026-09-09

Candidate: `/private/tmp/test_rr_results_comp_autoequip_20260909.iso`

SHA-256: `5a38dec7009b6c18c7336d987d21602e4c84978f98df79434d38f94aab152530`

Built with the required RR08 builder, current translation sources and current
user sprites. This is a statically verified, CPU-tested candidate. PPSSPP visual
acceptance is still pending ordinary play. No sprite artwork, font metrics,
user dialogue, or unrelated files were edited by this session. Concurrent user
commits were preserved; this session did not stage, commit, or publish.

## Battle-results geometry

The native glyph renderer adds `(72,24)` to its input coordinates; the number
renderer receives screen coordinates. The old Life Stone origin 235 therefore
became screen x=307 and its complete quads reached x=387, crossing both the count
column and the native result backdrop's right edge at x=376. The old 329 bound
was in the wrong coordinate space and did not establish a correct layout.

Both fixed reward labels now use logical x=186. Final textured quads are:

| Content | Screen horizontal bounds | Screen top |
| --- | --- | --- |
| Life Stone | 255–338 | 92 |
| Bead | 255–296 | 109 |
| Two-digit native counts | 346–362 | 91 / 108 |
| Separate eight-cell ITEM names | 133–254 maximum | 92, then 17px per row |

The separate ITEM list moved left 20px, keeping its eight-cell names clear of
the longer fixed labels. None follows the same moved list origin. Drop IDs,
list length/visibility, rewards, digit formatting, active/dimmed colors and
continuations remain native. The existing numeric formatter caps counts at 99;
255 inputs retain that original behavior. No numeric value or formatting change
was made. The background, border and EXP artwork are untouched.

The stronger test runs real glyph and numeric rendering through final vertex
writes and reproduces the old overlap and clipping. Unicorn does not implement
Allegrex MIN: the harness independently models just that one native instruction,
then executes the decimal formatter, sprite descriptors and vertex writes.
Zero, one-, two-digit and 255 inputs, colors, None visibility, nonzero item drops,
and unchanged number-call arguments are covered. Textured glyph bearings are
included rather than checking only pen origins.

## Enemy COMP

Section 19 IDs **252–359** are the enemy flee/escape-response groups, including
20 empty slots. All **88 nonempty responses** now have English; the empty slots
remain empty. Source bytes and catalog hashes are validated. The confirmed
message 253, formerly at regdata `0x2EA76`, reads **You dare flee...**.

English uses two seven-bit Latin codes per tagged 16-bit word. Each native
`0x8010` timing word, `0x8001` newline and `0x8000` terminator is preserved in
sequence. Packing stops at each control. Message 253 emits one dot before each
of its three original timing controls. The actual native timing helper remains
unchanged, with all four speed settings tested.

Bodies are repacked only within `0x2EA58..0x2F2AA`: 1,984 of 2,130 bytes used.
Only IDs 252–359 receive new section-relative pointers. All earlier allied
message pointers and body bytes, later bodies, and other section-19 pointers
remain unchanged. The message index remains the stable identifier after repack;
253's old body offset is a source trace, not its new output address.

The native reader still handles controls. Its queue call at ELF `0x6C33C`
expands tagged printable words into the existing 64-cell queue. The replay call
at `0x6C080` draws those tagged cells through the existing proportional Latin
renderer. Native glyphs retain the original path. The pixel cursor continues
from the preceding tagged queued cell across timing calls and resets on a new
y row. Spaces advance without drawing. All catalog messages fit the 176px
full-quad budget and 64-cell queue.

New code occupies file `0x1087B0..0x1088FC`, guarded zero alignment padding after
an embedded archive's `PSPCHECK` footer, before debug strings at `0x1089C4`.
It does not occupy native map/sprite zero cells. Guards verify the footer,
original/current zero bytes, executable segment and expected relocations.
Existing JAL relocations and their native delay slots remain intact.

Regression coverage compares native reader progress, complete queue snapshots,
glyphs, coordinates, colors and timing for **all 252 earlier allied IDs** against
the preceding implementation. All 113 previously translated fixed messages,
including the existing player COMP status text in its separate table, retain
exact bytes and translation round trips. This is CPU/static regression evidence;
it does not replace seeing the user's working player panel during gameplay.

## Auto-equip

There are two identical Japanese descriptions. The previously translated one is
section 14 index 19 at `0x2984C`. This screen uses **section 27 index 33 at
`0x382D4`**, through the distinct native reader `0x3EC30`. Its glyph call at
`0x3ECC8` was also outside the tagged-Latin routes. The corrected record reuses
**Equip everything automatically.**, and this call now shares the existing
`s3` cursor help helper. No dynamic section-27 records were translated.

The heading is six little-endian native glyphs at EBOOT file `0xEF9AC`, copied
to the equipment function's stack by ELF `0x2EB8C` onward. Its fixed six-cell
loop calls `0xC998` at `0x2EFD8`, separately from item-name rendering. That call
now draws **Auto Equip** once and terminates the six-cell loop. The original
Japanese source, stack copy, native delay slot and surrounding equipment logic
remain intact. Code/string storage uses file `0x108900..0x108923` in the same
guarded padding area, separate from COMP. Complete heading quads are x=263–350.

Tests execute the exact heading loop and actual section-27 description reader,
check a separate untranslated section-27 record's fallback, and retain existing
item/equipment/name regression coverage.

## Validation and preservation

- 78 full regression tests passed.
- 53 final-ISO functional tests passed, extracting actual EBOOT/regdata from
  the ISO. Results are in `ui_tests_final.log` in the evidence directory below.
- Required builder guards pass. The same 21 previously documented pixel-width
  exceptions match exactly; no additional exception was accepted.
- Full comparison with `/tmp/test_rr_battle_results_20260909.iso`: 262 EBOOT
  bytes and 2,181 regdata bytes changed, confined to these three patches.
  All remaining ISO bytes are identical, including EVE, datapack/fonts and
  statusw sprites.
- Final-ISO decoded pixels exactly match all eight edited statusw PNGs:
  sections 2/4/6/7/8/9/14/19. Current dialogue source hashes match the build.

Build command:

```sh
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py \
  --output /tmp/test_rr_results_comp_autoequip_20260909.iso \
  --work-dir /tmp/rr_results_comp_autoequip_20260909 \
  --report /tmp/rr_results_comp_autoequip_20260909/verification.json \
  --pixel-overflow-baseline /tmp/rr_battle_results_20260909/verification.json
```

Evidence: `/tmp/rr_results_comp_autoequip_20260909/`; persistent audit script,
readback report and test logs under
`artifacts/tools/results_comp_autoequip_20260909/`.

During ordinary play, visually check result labels/counts and ITEM drops,
enemy COMP text with timed dots and the existing player COMP panel, and both
auto-equip heading and help while navigating equipment. No isolated grind is
requested. Nonzero battle-drop name translation, other section-27 dynamic
messages and previously recorded broader coverage gaps remain separate work.
