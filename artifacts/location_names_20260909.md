# Location names — 2026-09-09

Candidate: `/tmp/test_rr_location_names_20260909.iso`.
SHA-256: `a8fb96ef3dc5749f9db47cccfb9ac323da82395ddaef94c56f227796bbefbf6d`.
Built with `build_rr08_test_iso.py`, current sprites, and exactly the existing
21 baseline pixel exceptions. No new exception, font/artwork edit, commit or
publishing. CPU/static acceptance only; ordinary play remains the final audit.

## Implemented

`translated/location_names_EN.json` maps all 144 records in original EBOOT
file `0x17D900..0x17EB00` to 24 English names. The source record is 32 bytes;
only its four native name cells at +2 are used as lookup keys. All source
records, metadata, references and the eight-byte copy remain byte-identical.
The catalog retains exact source bytes and every source offset. Some long names
use explicit UI abbreviations (for example `Kitayama Univ.`); no automatic
truncation is used. Existing dialogue spellings are not rewritten.

Yarai Ginza: source `0x17DA02`, consumer ELF `0x16354` copies eight bytes to
`DATA_BASE+0x378704`; active frame `0x163F8` calls `0x1670C`, whose glyph JAL
at `0x16784` now performs signature lookup. Known names draw their complete
English string once and exit the native four-cell loop. Unknown signatures
retain exactly four native calls, with their original arguments. No shared
name record receives tagged English or a pointer.

The second confirmed consumer is the location-title loop at ELF
`0x48C94..0x48CD0`, glyph call `0x48CBC`. It indexes the same table with
`DATA_BASE+0x76D6A`. It now uses the same English lookup. This is coverage of
that specific title renderer, not proof that every city banner or destination
screen uses it. Its native floor formatter remains separate.

## Layout and storage

The original compass has 64px for four 16px cells. Full `Yarai Ginza` needs
90px of conservative quad span with the existing font. New labels have a
strict, unconditional 128px full-quad bound; the general overflow-reporting
mode cannot waive it. No font bitmap, advance, bearing or geometry helper
was changed.

The compass background right edge changes from base-x+78 to base-x+142,
through ELF `0x16530` and `0x165F8`. Its three native positions have x=248;
text starts at x=262 and is bounded by x=390. Native y positions, moon display,
floor row and compass enable/disable behavior are retained. The native backdrop
was executed for all three modes: 18 vertices per mode, width 136px, all inside
480x272. This establishes CPU geometry, not absence of every possible gameplay
overlap. The title floor starts at x=240 instead of x=176 (ELF `0x48D44`),
leaving the label at x=96 with a 128px bound and 16px gap before the floor.

- Location code: file `0x13FCB0..0x13FE00`, 336 bytes.
- Lookup/string data: file `0x1727C8..0x172A09`, 577 bytes.
- Shop code allocation now ends at `0x13FCB0`; its bytes are unchanged.
- Menu text allocation now ends at `0x1727C8`; its bytes are unchanged.
- Both caves require original and composed input zeros, executable segment
  containment, and no unexpected relocations. Hook source instructions and
  delay slots are checked; native JAL relocations are retained. The catalog
  requires exact source hash, full record coverage and unique native keys.

## Destination and banner tracing

A distinct, concrete destination family was traced to the eighteen
`MAZE/elev00.bin` through `elev11.bin` files:

1. ELF `0x175A8` selects filenames from data-relative `0x15BD8` (file
   `0x190218`), formats `MAZE/%s`, and loads section 0 via `0x2220`.
2. File section 0 starts at `0x10`. The copy at `0x17654` loads it into
   `DATA_BASE+0x39B060`; `0x19250` converts its big-endian fields.
3. `0x26948` stores that buffer in `DATA_BASE+0x3E7D5C`.
4. `0x27078..0x27088` supplies the destination count from payload +0x0D
   and four-cell grid rows from +0x0E to `0x15BCC -> 0x15EDC`. The native
   grid replay ultimately uses the glyph call at `0x156F0`.
5. `0x25E60 -> 0x16354` supplies the selected elevator's compass label from
   payload `0x5E + row*32`. Of 64 label rows, 56 have signatures already in
   the new catalog. Eight rows in `elev11.bin` decode as `えべれた`; they remain
   native and are not assigned invented proper names. This is source-match
   coverage, not an execution test of every elevator state.

The floor-choice grid contains numeric/F/B labels such as `4F` and `B1F`,
not the 144-record location-title table. Its layout/artwork is unmodified.
Exact rows, file offsets and matches: `tools/location_names_20260909/elevators.json`.

Another table consumer, ELF `0x6EB9C..0x6EBE8`, draws four native cells at
x=72/y=120 and then adjacent ID/floor fields beginning at x=136. It remains
unpatched: widening only its string would collide with those fields. Its
user-facing role is not established, so it is not called a completed travel
menu. ELF `0x11D90` is a separate native-to-text formatting consumer and also
remains unchanged.

**City/district banners and overworld travel destination lists remain open.**
A source-ISO search for native glyph sequences found no `平崎`, `朝日` or
`中央`, and `矢来` only in the original executable's compass record; `臨海`
also occurs in `MAZE/stay02.bin`. This search covers both byte orders and is
reproducible in `search_sources.py`; it does not cover every alternate encoding
or prove sprite ownership. No screenshot banner has been matched to an exact
source asset/rendering call, and no banner translation is claimed. The elevator
trace must not be mistaken for an overworld destination-list trace.

## Verification and preservation

- Full regression run: 54 tests passed, including six new location tests.
- Additional native backdrop geometry test passed after that run; current
  location suite has seven passing tests.
- Final ISO UI suite: 34 tests passed; one additional final-ISO backdrop
  test passed afterward (35 total final-ISO checks).
- All 144 compass records execute in all three positions; all 144 title
  records execute. Expected English glyphs, coordinates, layer/color, stack,
  native fallback, copy boundaries, full-quad bounds and collision rejection
  are tested after PSP relocation. GPU-facing draws are intercepted.
- Full comparison with `/tmp/test_rr_item_names_sprites_20260909.iso` finds
  **751 changed bytes**, all inside the seven declared location patch regions.
  Every other ISO byte is identical, including existing English, item names,
  descriptions, EVE, regdata, fonts and statusw artwork.
- All 21 pixel overflow records exactly equal the baseline report.
- Current PNG hashes match the builder's inputs. Sprite sections 4/6/7 retain
  their exact edits (219/740/1443 pixels respectively), no palette approximation;
  all other 42 sheets are unchanged. This proves packaging only.

Evidence and reproducible preservation audit: `tools/location_names_20260909/`.
Build report: `/tmp/rr_location_names_20260909/verification.json`.

The user's expanded equipment-name gameplay confirmation remains valid.
Sprite runtime failure is **not established**: incomplete sheet editing means
visible Japanese must first be matched to the exact edited region. A fresh boot
rules out old save-state assets but does not turn an unedited region into a
failed sprite replacement. No further sprite diagnosis is made here.

Ordinary play is the final visual audit of the new compass/title layout. All
previous COMP, negotiation, spell-name, service/config and other documented
coverage gaps remain open; no isolated grinding or reconfirmation of known
failures is requested.
