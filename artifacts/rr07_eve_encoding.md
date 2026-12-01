# RR07 — Packed type-8 EVE encoding

Date: 2026-06-18  
Scope: encoding and static/structural verification only. No EBOOT, datapack,
EVE archive, or ISO was added to the repository, and RR08 was not started.

## Result

[`encode_english_eve.py`](../tools/encode_english_eve.py) parses the actual
Atlas source grammar used by the 21 `translated/loc_*_EN.txt` fixtures, packs
printable runs as type-8 code pairs, and emits every control as a standalone
big-endian `uint16`. It can produce either a concatenated location payload or
a full test copy of `eve_files.bin`; all binary test outputs are written under
`/tmp`.

All 21 corpus files pass encoding, semantic decode-back, block fit,
deterministic repeat, pointer rebuilding, and complete byte-diff verification.
The eleven former raw JP glyph words in locations 2 and 3 were resolved to
English text after confirming `0x1117 = 祠` and `0x1118 = 拉` from their JP
contexts.

Machine-readable summary:
[`verification.json`](tools/rr07_eve_encoding/verification.json)

## Confirmed source grammar

The repository does not use the packet's proposed `[END]` notation. The
extractor and translation corpus use these forms:

- Entry boundary and pointer metadata: `// Ptr:`, followed by `#WRITE(PTR, ...)`.
- Named controls: `<END>`, `<CLEAR>`, `<PAUSE>`, `<DPAUSE>`, `<LNAME>`,
  `<FNAME>`, `<DNAME>`, `<DISTRICT>`, `<CITY>`, and `<NNAME>`.
- Unknown/raw controls: paired byte escapes such as `<$80><$25>`.
- A blank source line represents the extracted `0x8001` line break. Formatting
  newlines surrounding block controls are consumed as syntax, matching the
  existing extractor/reinserter grammar.
- A pointer may contain multiple `<END>` words. The encoder preserves them all.
  It appends `0x8000` only when a newly authored entry has no final terminator.

Packing never crosses a control boundary. An odd printable run gets a zero low
byte. Literal space is code 72 and therefore consumes width; code 0 is used
only as null padding.

Example:

```text
A B<FNAME>!
0C 48  0D 00  80 07  49 00  80 00
^^^^^   ^^^^^  ^^^^^  ^^^^^  ^^^^^
A+spc   B+pad  FNAME  !+pad  END
```

## Character map

| Code(s) | Characters |
|---:|---|
| 1 | `●` (existing marker; supported by the tool but absent from this corpus) |
| 2–11 | `0`–`9` |
| 12–37 | `A`–`Z` |
| 38–63 | `a`–`z` |
| 64–72 | `- _ ↑ ↓ & ( ) '` and visible space |
| 73–95 | `! " # $ % * + , . / : ; < = > ? @ [ ] { \| } ~` |

Backslash, caret, and grave accent have no atlas cells and are rejected with
file, line, column, entry, Unicode value, and local context. No unsupported
ordinary printable character occurs in the current corpus.

## Control map

| Source form | Word |
|---|---:|
| `<END>` | `0x8000` |
| blank/bare source newline | `0x8001` |
| `<CLEAR>` | `0x8002` |
| `<PAUSE>` | `0x8003` |
| `<DPAUSE>` | `0x8004` |
| `<LNAME>` | `0x8006` |
| `<FNAME>` | `0x8007` |
| `<DNAME>` | `0x8019` |
| `<DISTRICT>` | `0x801B` |
| `<CITY>` | `0x801C` |
| `<NNAME>` | `0x8023` |
| `<$80><$XX>` (and other high-bit paired escapes) | exact raw word |

For packet compatibility, the encoder also accepts the equivalent bracketed
names (`[END]`, `[FNAME]`, `[NICK]`, and so on) plus `[0xHHHH]` for high-bit
numeric controls. These aliases do not occur in the current repository corpus.

The packet called `0x8023` `[NICK]`; repository source and shared tooling call
it `<NNAME>`. RR07 follows the actual corpus grammar while preserving the same
numeric word.

## Dialogue versus negotiation choices

Both consumers read the same EVE `uint16` stream. Control dispatch happens
before the replaced glyph-decode calls, and both RR05 and RR06 interpret a
printable word as high-byte code followed by low-byte code, with low zero as
padding. Therefore dialogue and negotiation choices use the same wire
transformation. Their runtime handling differs only after decoding: RR05 owns
dialogue grid columns and two sentinel slots, while RR06 owns one choice handle
and advances its pixel cursor by 15 or 30. RR07 does not need or apply a second
choice encoding.

## Corpus and block fit

The stable test fixture is
`JPtoEN/extracted/tmp/eve_files.bin`, size 2,830,640, SHA-256
`d524fa3cd1ecb575d346b143f10ed5618a5b79842076840fdaa2fe16244000b7`.
The verifier also records the SHA-256 of every translation input.

| Location | Result | Packed bytes | Block capacity | Entries larger than original span |
|---:|---|---:|---:|---:|
| 0 | pass | 41,140 | 45,112 | 268 |
| 1 | pass | 17,798 | 31,134 | 202 |
| 2 | pass | 38,752 | 40,194 | 178 |
| 3 | pass | 39,356 | 40,184 | 127 |
| 4 | pass | 9,606 | 9,880 | 43 |
| 5 | pass | 23,792 | 25,976 | 175 |
| 6 | pass | 28,676 | 29,934 | 231 |
| 7 | pass | 23,052 | 25,180 | 225 |
| 8 | pass | 20,058 | 35,216 | 104 |
| 9 | pass | 20,976 | 33,046 | 87 |
| 10 | pass | 20,124 | 31,522 | 88 |
| 11 | pass | 21,640 | 33,844 | 125 |
| 12 | pass | 15,710 | 28,636 | 81 |
| 13 | pass | 15,008 | 30,212 | 67 |
| 14 | pass | 26,866 | 28,910 | 181 |
| 15 | pass | 30,092 | 34,360 | 155 |
| 16 | pass | 30,962 | 33,382 | 216 |
| 17 | pass | 32,670 | 34,366 | 200 |
| 18 | pass | 27,906 | 30,528 | 172 |
| 19 | pass | 16,342 | 19,496 | 80 |
| 20 | pass | 678 | 730 | 6 |

Individual entries may exceed their original JP span, but pointers are rebuilt
and the packed aggregate fits each passing location's fixed text block. Exact
per-entry excess data is present in each location's diff manifest.

Across all 21 files: 10,204 entries, 414,149 printable characters,
36,054 controls, 14,947 odd-run padding words, and 58,345 visible spaces were
verified.

## Resolved raw JP glyphs

Locations 2 and 3 previously contained six uses of raw word `0x1117` in
location 2, four in location 3, and one use of `0x1118` in location 2. These
are custom JP glyphs in otherwise undefined Shift-JIS slots: `0x1117` is `祠`
(*hokora*, shrine) and `0x1118` is `拉`, forming `拉致` (kidnapping) with the
following `致`.

The translated sources now use `shrine` and `kidnapping`. One context was
rendered idiomatically as `sealing sanctuaries and shrines` to avoid the
redundant `shrines and shrines`. No raw low-word glyph escapes remain:

```text
rg -n '<\$11><\$(17|18)>' translated/loc_*_EN.txt
```

Both repaired locations pass the same round-trip, capacity, deterministic, and
complete-diff checks as the other 19 files. No EBOOT patch change was needed.

## Verification

`--self-test` covers empty strings, one character, odd/even lengths, visible
spaces, all punctuation codes 73–95, controls adjacent to text, line breaks,
raw high-bit controls, and terminators. `--verify-corpus` additionally checks:

- semantic encode/decode round trips for every entry;
- exact source EVE identity and exact translation hashes;
- pointer count, monotonic source pointers, block bounds, and even lengths;
- deterministic repeat output;
- equal full-EVE size and preservation of every byte outside the selected
  pointer table and written text prefix;
- complete changed runs with old/new bytes in 21 per-location JSON manifests.

Reproduction:

```text
python3 JPtoEN_RealReRoute/tools/encode_english_eve.py --self-test
python3 JPtoEN_RealReRoute/tools/encode_english_eve.py \
  --verify-corpus JPtoEN_RealReRoute/artifacts/tools/rr07_eve_encoding
python3 JPtoEN_RealReRoute/tools/encode_english_eve.py \
  translated/loc_0012_0x001D10C0_EN.txt /tmp/rr07_loc12.bin
```

No PPSSPP runtime test or integrated archive/ISO test was performed. Those
remain unclaimed; RR08 was not started.
