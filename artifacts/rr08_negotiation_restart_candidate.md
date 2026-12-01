# RR08 — Negotiation-restart format dispatch candidate

Date: 2026-06-19  
Status: static-build-pass; runtime pending

## Supplied human runtime evidence

The tester observed a corrupt negotiation-restart frame that continuously hit
RR05 replay draw VMA `0x08943438`.  RR05 cave VMA `0x0894303C` received
single-cell values `0x43`, `0xD3`, `0x49`, `0x6C`, `0xB3`, `0x00`, `0xFA`,
and `0x7D` in context `0x08D6B14C`.  RR05 incorrectly unpacked these as RR07
high/low byte pairs, explaining the visible type-8 arrow and punctuation.

These observations are supplied runtime evidence.  The candidate described
below has not been run and makes no runtime claim.

## Producer and source

Context `0x08D6B14C` is dialogue context 1: context-array runtime base
`0x08D6A8AC` plus one `0x8A0` stride.

The producer is the fixed-message branch of `talk_eve_dispatch_tick` at ELF
`0xA7EDC`.  When fixed-message override BSS `0x571298` is nonnegative, it:

1. selects `0x1CB01C + override * 0x2E`;
2. initializes dialogue context 1 at `(0x5A,0xBC)`; and
3. sets context fields `+0x94` and `+0x98` to 1.

The captured sequence is fixed-message index `0x47`.  Its 46-byte record starts
at ELF `0x1CBCDE`, file `0x1CBD5E`, with native-endian words:

```text
0043 00D3 0049 006C 00B3 0000 00FA 007D ... 8003 8000
```

This is static EBOOT data, not dynamically generated text and not an EVE/RR07
record.  Repository searches found no extracted or translated source owning
the fixed-message table; the 21 translated corpus files own only EVE pointer
and text blocks.  Therefore this candidate preserves the original Japanese
decoder.  It prevents corruption but does not translate fixed-message text.

## Reliable format dispatch

The candidate does not use the proposed `value < 0x100` heuristic.  Some
legacy fixed-table and insertion cells exceed `0xFF`, so value alone is not a
complete discriminator.

RR05 instead derives the active context from `s0 - t3*4` and selects the
legacy decoder when either established field is nonzero:

- `context+0x98`: native-endian legacy stream; explicitly set by the talk
  fixed-message producer;
- `context+0x88`: active control-code insertion; insertion handlers pass
  individual legacy name/dynamic cells to `dialogue_glyph_cell_request` even
  when the parent EVE stream is packed.

Only when both fields are zero does RR05 tag and unpack the input as an RR07
word.  Controls are dispatched before the cell request.  Static validation of
all 21 RR07 translation files found 214,548 normal printable words, all with a
high byte in `1..95` and a low byte of zero or `1..95`, plus 36,054 standalone
controls and zero ambiguous/invalid words.

The legacy branch reproduces the displaced call to `glyph_texture_decode` and
returns to the original handle store at ELF `0x736B4`.  This retains the
legacy handle, column counter, row accounting, and teardown.  The packed branch
continues to return at ELF `0x736B8`, skipping that store and using RR05's
tagged per-frame replay.

## Preserved paths

- RR05 shared-tail replay hook remains at ELF `0x73280`.
- RR06 offset neutralization and 8-pixel advances are unchanged.
- RR06 continues to forward `s7` as color.
- The runtime-confirmed general-option hook and cave are unchanged.
- Control dispatch remains before `dialogue_glyph_cell_request`.
- Replay still ignores legacy handles and scans only active row counts.

An ISO comparison against `/tmp/test_rr08_general_options.iso` found 85 changed
bytes, all within RR05 cave file range `0x13F0BC..0x13F16C`.  No RR05 hook,
replay cave, RR06 region, general-option region, EVE payload, or datapack byte
changed relative to that candidate.

## Static candidate

| File | SHA-256 |
|---|---|
| `/tmp/eboot_rr08_negotiation_dispatch.bin` | `fb13de7116871a0d93c846751d8ed2b3f8f5ad7fccae972d5d2aa91b1768ae53` |
| `/tmp/test_rr08_negotiation_dispatch.iso` | `5afc8cf1f8dc11caa44758a6f5f8e4bafc98c0de156a90ca6e6b03d6090ca972` |

Reports remain outside the repository:

- `/tmp/rr08_negotiation_dispatch_patch.json`
- `/tmp/rr08_negotiation_dispatch_iso_verification.json`

Static checks passed original-byte guards, executable cave containment, source
zero ranges, relocation expectations, jump/branch targets, delay slots,
declared change regions, complete RR07 word classification, patched extent
readback, and byte identity outside EBOOT/EVE/datapack extents.

## Runtime status

Runtime is pending.  The candidate is expected to restore the original Japanese
fixed-message rendering for negotiation restart; that expectation is not a
runtime observation.  The fixed message is not translated by this patch.
