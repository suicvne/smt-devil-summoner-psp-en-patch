# Fixed-message translations — combined RR12 candidate

2026-09-08. Static build and content checks pass; gameplay validation is pending.
This work is bundled with RR12 for a later broad playthrough. It does not
require a separate negotiation-testing session.

## Coverage

The original fixed-message table contains 113 contiguous, terminated records,
indices `0x00..0x70`, at EBOOT file offsets `0x1CB09C..0x1CC4E9` inclusive.
Each record is 46 bytes. The next bytes do not form another terminated record.

The previous build patched only 88 records: three translations and 85 `...`
placeholders. This candidate translates all 113 records, replacing those 85
placeholders and adding the 25 records past the old cutoff. Every record keeps
its original PAUSE followed by END. Seven source records (indices ending in
hex F) are internal diagnostics, and record `0x70` is a COMP status message;
these are translated as such rather than treated as character speech.

Translations are in `translated/eboot_menu_region_EN.txt`, section 2. Section
1's menu/UI strings are unchanged and still need their separate renderer work.
Every fixed-message translation is accompanied by its decoded Japanese source.
The full binary provenance is in `tools/fixed_messages/translation_manifest.json`
under this artifacts directory.

## Decoding correction

`regdata.bin` section 29 stores 1,529 **fixed three-byte UTF-8 slots**. Most
characters occupy all three bytes; two-byte symbols such as multiplication and
Greek letters use a trailing NUL. Decoding the whole section into a Python
string and then indexing Unicode characters shifts later glyph IDs because
the padding becomes an extra character.

The shared extractor now strips padding within each three-byte slot. This
decodes the fixed-message kanji without requiring new emulator traces. All
319 previously extracted demon-name records remain identical: those names
use byte-sized indices below the first padded symbol.

The prior record `0x47` translation, "Mister! Poku is mad at you!", came from
an incorrect reading of ボク as ポク. The source is the demon saying "I";
the corrected line is "Mister! I'm mad at you!". Record `0x48` also now has
a fully decoded source instead of guessed glyphs.

## Build and validation

The integration builder now requires every index `0x00..0x70` and rejects the
old placeholder text. It no longer silently fills missing records with dots.
The patcher rejects out-of-table indices, including negatives, and excessive
stub ranges. Translation parsing rejects duplicate, malformed, and empty
record directives.

Independent readback verifies packed character order, odd-character padding,
terminators, END-only padding, and the 40-cell row limit. All current English
lines occupy at most 39 cells and fit in their original records. No renderer
code or record stride changes are needed.

Five tests pass:

- Exact native character alignment, including padded symbols and known kanji.
- Complete 113-record coverage and preservation of every source control.
- Packed-pair ordering, odd-length padding, maximum width, and overflow rejection.
- Rejection of writes outside the verified table.
- Rejection of invalid translation directives.

The combined ISO passes the full integration verification. Compared with the
previous RR12 ISO, exactly 3,784 bytes differ, all inside the fixed-message
table. All other ISO bytes are identical, including demon-name and renderer
patches. This is static evidence, not a PPSSPP graphics or timing result.

Output: `/tmp/test_rr12_fixed_messages.iso`

SHA-256: `318a3f47643752f5a29aac758770e8723994e3341a46c6310331249e26b1bf7e`

Reports: `artifacts/tools/fixed_messages/verification.json` and
`artifacts/tools/fixed_messages/validation_summary.json`.

```sh
python3 JPtoEN_RealReRoute/tools/extract_eboot_fixed_messages.py
python3 JPtoEN_RealReRoute/tools/test_fixed_messages.py
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py \
  --output /tmp/test_rr12_fixed_messages.iso \
  --work-dir /tmp/rr12_fixed_messages_build \
  --report JPtoEN_RealReRoute/artifacts/tools/fixed_messages/verification.json
```

## Next batch

Integrate the existing menu/fusion/UI translations, then test them alongside
demon names, status-related negotiation speech, full-moon dialogue, spacing,
and scene transitions during ordinary gameplay. RR12's five dynamic slots and
eight reserved slots still use the documented `??` fallback. Do not treat the
fixed-message coverage result as completion of all game text.
