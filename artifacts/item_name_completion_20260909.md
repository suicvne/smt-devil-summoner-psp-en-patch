# Item/equipment name completion batch — 2026-09-09

Candidate: `/tmp/test_rr_item_names_20260909.iso`.
SHA-256: `d7bf98531566c05ae3a34805b9e37ecc5e8895e869ac960bb95f8003e9f1b378`.

The user's playthrough is the final gameplay audit. The generated inventory is a
development tool used to find and implement gaps before that playthrough, not
a request for the user to hunt missing IDs.

## Delivered implementation

Expanded `translated/shop_item_names_EN.json` from **91 to 263 names**:
172 additions across melee weapons, guns, ammunition, armor, accessories, boots,
and consumables. All 91 prior entries are unchanged, verified against commit
`334aba860bbdfb7892008e6afaa7b9fc2186db93`. This includes every missing item name
in the user's 13:46–13:47 screenshots: IDs 86/87/113/129/130/150/151/170/171/
190/191. English remains subject to normal localization review; romanized proper
names are not asserted to be official franchise spellings.

The two shop wrappers and four inventory/equipment loops use the expanded
catalog. Existing Medicine/help repair code, native regdata names, descriptions,
controls and font metrics are unchanged. Only new labels were shortened to fit
the existing strict 120px final-quad limit; longer labels are retained in catalog
metadata where supplied. No new pixel exception was introduced.

## Storage expansion

The preceding code/map allocation supported only about 100 item names, and its
contiguous string space was nearly full. The new allocator places linked
`id:uint16, next_offset:uint16, Latin name, NUL` records in unused **padding after
the first NUL** of RR12's fixed 32-byte English demon-name slots. Both RR12 and
the native-menu English DNAME insertion stop at the preserved first NUL.

- No demon-name character, first terminator, slot address, stride, dynamic
  buffer or reserved-name semantics changes.
- Allocation starts after each slot's first NUL, aligns halfword headers, checks
  zero bytes and rejects exhaustion. It requires the exact original generated
  RR12 table before writing. Every region is checked for unexpected relocations.
- Current item records use 4,106 bytes in disjoint padding spans within file
  `0x16F428..0x171AFA`, inside the existing loaded RR12 allocation.
- Shop lookup code is 272 bytes at `0x13FBA0`; inventory code is 396 bytes at
  `0x140A80`. Both retain their prior guarded cave limits. Lookup has a count
  bound, and native fallback remains available for misses/reserved IDs.
- The old contiguous item string pool and map are no longer emitted. The
  existing menu text pool, helper caves and font data are untouched.
- A new execution test populates this padding and executes every RR12 name ID
  to confirm identical output and register/stack behavior. All item names run
  through both shop wrappers and all four inventory/equipment loops, including
  queue replay, color handling and native fallback.

## Complete inventory and glyph work

`tools/audit_name_coverage.py` enumerates all **542** section-4/5 records with
ID, original source bytes, Japanese name, resolved reading, existing English,
status, help status and separately stated consumer coverage. It also retains
RR12 dynamic/reserved distinctions and lists unresolved glyph references.
It writes JSON plus a readable remaining-name report automatically from the
normal ISO builder, next to `verification.json`.

Original datapack font cells were extracted read-only to a temporary contact
sheet. `translated/native_name_glyphs.json` records 102 clear identifications;
ambiguous readings remain explicitly unresolved. This includes 鎧/輪/丹 in the
user's equipment/shop screenshots. The extractor's original `source_hex` and
`jp` fields were not rewritten, so existing catalog source checks remain intact.
No artwork was edited or added to Git. The local contact sheet is diagnostic,
not a sprite asset for distribution.

Name coverage after this batch:

| Table | English names | Missing English, readable source | Unresolved glyph | Reserved |
| --- | ---: | ---: | ---: | ---: |
| Item/equipment (287) | 263 | 1 | 9 | 14 |
| Spell/skill (255) | 0 | 204 | 4 | 47 |

The remaining ten non-reserved item IDs are **9, 11, 41, 42, 47, 49, 58, 66,
135, 251**. ID 9 still needs a reliable source/name reading; the other nine
retain ambiguous atlas glyphs. No invented replacement was added for them.
Spell names remain a separate untranslated/unintegrated consumer family,
regardless of their mostly translated help descriptions.

This is complete enumeration of these two tables, not all UI text. Battle item
lists/dynamic item insertion, spell-list consumers, equipment stat/category
labels and recommended-equipment heading remain separate coverage work. The
report distinguishes catalog integration from visual acceptance and does not
count a translated description as a translated name.

## Validation and preservation

- 48 regression tests pass; 30 tests pass against the final ISO's combined
  executable/regdata, including the new all-ID RR12 padding execution test.
- Stronger RR12 input-table guards and allocation cleanup were checked again
  with the five name tests. Current allocator/code readback matches the ISO.
- All 21 documented baseline pixel exceptions match the repair report exactly.
  All added names pass the existing strict width limit.
- Relative to the preceding repair candidate: EBOOT changes 4,892 bytes;
  regdata, EVE and datapack are unchanged. All 542 native item/spell names and
  every untranslated/reserved help record are preserved. Help integration
  remains 457 translated / 19 real untranslated / 61 reserved / 5 undecided.
- The builder automatically imported the user's local
  `statusw/section_0004.png` edit: 219 pixels/bytes changed, zero palette
  approximations. The other 44 local sheets were unchanged. No agent artwork
  change occurred. Sprite-aware audit verifies the section's baseline/output
  hashes and rejects changes outside the declared edited section.
- The original repair candidate remains available. No commit, staging, reset,
  publication or sprite untracking by this session. Concurrent user changes
  and prior STATUS/runtime-feedback edits were preserved.

No new PPSSPP visual acceptance is claimed. The user can continue ordinary play
with this candidate; there is no separate equipment-ID or negotiation grind.
The prior shop confirmations remain specific to the earlier repair candidate.

Evidence: `artifacts/tools/name_completion_20260909/` contains build report,
complete name inventory, remaining-name report, preservation audit and test logs.
Reproduce the development inventory independently with:

```sh
python3 JPtoEN_RealReRoute/tools/audit_name_coverage.py --candidate /tmp/test_rr_item_names_20260909.iso --output-dir /tmp/rr_names_report
```

Retain all earlier gaps: COMP section-19 body, negotiation native/dynamic options
(regression still unconfirmed), compass layout, city/district banners and
destinations, service/config families, fusion-symbol explanations, section 14
confirmations 11/17 and dynamic help 15/55, RR12 dynamic IDs 256–260 and reserved
305/313–319, and normal-play/full-game validation. This batch does not claim
those paths are fixed.
