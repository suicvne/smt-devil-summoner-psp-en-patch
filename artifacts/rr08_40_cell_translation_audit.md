# RR08 40-cell translation audit

Date: 2026-06-19

## Result

- Status: pass; zero rendered logical lines exceed 40 type-8 cells.
- Corpus: 21 files, 10,204 entries, 24,865 resulting logical lines.
- Baseline: 842 violations; maximum 115 cells.
- Result: 0 violations; maximum 40 cells.
- Changes: 851 explicit `0x8001` breaks in 689 entries across 19 files.
- Every insertion used an existing space as a semantic word boundary. No
  punctuation or hard-cell split was required, and no segment produced by an
  insertion was shorter than eight cells at insertion time.

The exhaustive per-insertion record is
`artifacts/tools/rr08_40_cell_audit/inserted_breaks.json`. Each record contains
the file, entry, source line, original logical-line length and text, resulting
segment lengths at that insertion, visible break position, and break kind.
`audit_before.json` and `audit_after.json` in the same directory contain all
logical rows and the complete violation sets.

Unchanged files: `loc_0008_0x001890C0_EN.txt` and
`loc_0013_0x001E30C0_EN.txt`. All other `loc_*_EN.txt` files contain inserted
breaks. No identifiers, entry boundaries, wording, or non-line-break control
tokens were edited.

## Counting and syntax

- An entry begins at `// Ptr: HHHH @ file 0x...`; its `#WRITE` identifies the
  same pointer slot.
- The encoder maps every printable character through `CHAR_TO_CODE`. Letters,
  digits, spaces, punctuation, and escaped printable characters each consume
  one visible type-8 cell, independent of source byte length.
- Named controls (`<END>`, `<CLEAR>`, `<PAUSE>`, `<DPAUSE>`, and insertion
  controls), bracket aliases, `[0xHHHH]`, and `<$HH><$HH>` raw control words
  are emitted as standalone 16-bit controls and consume zero visible cells.
- `0x8001` is the explicit line break. A source newline not consumed as
  block-control formatting emits it. The extractor's blank source line also
  represents one `0x8001` word. Counts reset on `0x8001`, `0x8002` CLEAR
  (which resets the rendered buffer), and entry boundaries; PAUSE/DPAUSE/END
  themselves add no width.
- The audit imports `parse_atlas_file()` and `tokenize()` directly from
  `tools/encode_english_eve.py`, so source syntax and rendered-cell accounting
  use the production encoder grammar.

## Verification

- `tools/audit_loc_files.py`: pass, 21 files, 10,204 entries, 24,865 logical
  lines, maximum 40, zero violations.
- `tools/encode_english_eve.py --verify-corpus`: 21/21 files pass; 10,204
  entries encode/decode with semantic equality; no unsupported characters;
  every payload fits its location capacity; repeat encoding is deterministic.
- `tools/build_rr08_test_iso.py` was run twice with separate output ISOs,
  reports, and work directories. Both static builds passed.
- `cmp` reports the two ISOs byte-identical (exit 0).
- Final ISO SHA-256:
  `25b1802cdeed0b195022a3a2c965b71de3805d0ed5f7bd38199c2ad843c35192`.
- Build outputs: `/tmp/test_rr08_40cell_a.iso` and
  `/tmp/test_rr08_40cell_b.iso`.
- Detailed encoder and build reports are under
  `artifacts/tools/rr08_40_cell_audit/`.

No screenshot or extensive visual test was performed. Targeted runtime
confirmation of 40-cell line wrapping and PAUSE/END behavior remains pending.
