# RR08 — Type-8 frame replay candidate

Date: 2026-06-19  
Status: first candidate runtime-failed; corrected candidate static-build-pass

## Runtime evidence motivating the change

This candidate is based only on the previously captured RR08 evidence:

- A packed `0x0C0D` word briefly rendered as `AB` through RR05.
- Main dialogue later showed legacy-slot-shaped corruption instead of stable
  type-8 text.
- Battle dialogue reached the type-8 atlas but rendered at the wrong screen
  origin.
- Negotiation choices contained readable type-8 English with visibly excessive
  spacing while selection color remained correct.

### 2026-06-19 first-candidate runtime result

The first replay ISO was tested directly:

- `>What will you do?` did not appear.
- Its menu options remained incorrect.
- Negotiation initially showed an empty text box.
- Negotiation options appeared but remained incorrectly positioned/rendered.
- The supplied screenshot shows the first English choice at the bottom edge of
  the box while the legacy Japanese heading remains visible.

The tester subsequently clarified that the first visible menu item in that
screenshot uses a different glyph texture and is not the RR06/type-8 path.
Other menu options did render from the intended type-8 atlas. Thus the
screenshot establishes an additional unreplaced renderer but cannot, by
itself, determine RR06's coordinate transform.

A direct A/B comparison resolved the coordinate question: with RR06 offset
neutralization enabled, the type-8 choices appeared in the intended area;
without it, they moved down/right and clipped against the box edge. RR06
therefore requires offset neutralization independently of the unreplaced first
item.

### 2026-06-19 corrected-hook runtime result

Runtime of the shared-tail hook at ELF `0x73280` showed
`>What will you do?` persistently rendered from the type-8 atlas in the main
dialogue box. This confirms the per-frame RR05 replay path is active. Corrupt
legacy-texture menu items remained visible below it, independently confirming
that at least one menu-item renderer has not yet been rerouted.

The screenshot supports only the main-dialogue replay result and the continued
presence of the separate legacy renderer. Other runtime categories remain
pending additional tester observations.

This result disproved the first replay hook placement. ELF `0x7327C` is skipped
when an active context branches into the shared tail at `0x73280`.

## Implementation

`tools/patch_dialogue_reroute.py` no longer calls `glyph_draw_extended` only at
the legacy glyph-cache miss. Instead it stores each unpacked type-8 code in the
existing dialogue cell array as a tagged value `0x100 | code`.

A new hook in `dialogue_glyph_context_tick` at the shared tail, ELF `0x73280`, calls a replay
cave once per active context per frame. The replay cave:

- reproduces the displaced context frame-counter update;
- visits only the active column count recorded for each of the 17 rows;
- ignores legacy handles, empty cells, and invalid type-8 codes;
- derives positions from the context's base coordinates and row step;
- uses an 8-pixel type-8 horizontal advance;
- subtracts `glyph_draw_extended`'s runtime X/Y offsets before calling it, so
  the dialogue context coordinates remain final screen coordinates;
- forwards the dialogue context color from `context+0xA0`;
- preserves all used callee-saved registers.

Scanning only active row counts is required because the original clear path
zeros those counts but does not erase every old handle-array entry.

RR06 still forwards `s7` unchanged. Its first-to-second glyph advance and its
outer per-word advance are changed from the legacy 15-pixel width to the
type-8 atlas width of 8 pixels. Both RR06 glyph calls neutralize the runtime
X/Y offsets added internally by `glyph_draw_extended`.

## Static verification

Generated files remain outside the repository:

| File | SHA-256 |
|---|---|
| `/tmp/eboot_rr0506_replay_v4.bin` | `50eb06f7176e9aa81c5b1043418a1cd87be7182de8b9c10251e22328b681e603` |
| `/tmp/test_rr08_replay_v4.iso` | `3384a65382bdafa5a81c360ab7e04c3f19d34f92a8b8d492e36d3049f3912c09` |

Static reports:

- `/tmp/rr0506_replay_v4.json`
- `/tmp/rr08_replay_v4_iso_verification.json`

The patchers verified original instruction bytes, executable cave containment,
zero-filled cave inputs, J/JAL/branch targets, delay slots, declared change
regions, and deterministic full-ISO extent replacement. The ISO report confirms
that all regions outside EBOOT, EVE, and datapack extents remain byte-identical.

## Runtime status

V4 is byte-identical to the already runtime-tested v2 EBOOT and ISO. The A/B
comparison confirms main-dialogue replay and RR06 offset neutralization; the
separate first-item renderer remains unreplaced.
