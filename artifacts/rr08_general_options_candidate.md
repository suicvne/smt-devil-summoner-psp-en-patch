# RR08 — General dialogue/menu option re-route candidate

Date: 2026-06-19  
Status: static-build-pass; general-option rendering runtime-pass

## Supplied runtime evidence

This work starts from the tester's observation of
`/tmp/test_rr08_replay_v4.iso` (SHA-256
`3384a65382bdafa5a81c360ab7e04c3f19d34f92a8b8d492e36d3049f3912c09`):

- RR05's shared-tail hook at ELF `0x73280` persistently renders
  `>What will you do?` from the type-8 atlas.
- The general menu items below it remain corrupt and visibly use the legacy
  glyph texture.
- RR06 offset neutralization and `s7` color forwarding are known working
  contracts and remain unchanged.

Those are supplied human runtime observations.  The candidate described below
was subsequently run; its separate result is recorded in the runtime section.

## Exact general-option path

The remaining renderer is ELF `0x75E98`–`0x7644B`.  It is an indirect state
handler referenced by the data entry at ELF `0x19F344`.

Its active EVE command has this layout:

1. `eve_stream_peek_u16_be(0)` returns the option count.
2. Each row contributes a pair: a text-record index and a result-command index.
3. The text-record index selects a big-endian offset through the table at BSS
   `0x5712A4`; the offset is added to the loaded EVE text base at BSS
   `0x5707D0`.
4. Printable words are byte-swapped and sent to `glyph_texture_decode` at ELF
   `0x9EEA8` by the call at ELF `0x76368`.

This is the exact normal printable call patched by the candidate.  The call at
ELF `0x7623C` belongs only to `0x8006`/`0x8007` player-name insertion and is
unchanged.

The living-room corpus contains the relevant type-8 records in location 0,
including entries 29–35 (`Your Room`, `Living Room`, `Change Settings`,
`Go outside`, `NET Access`, `Save Progress`, and `Leave room`).  The runtime
command's row pairs, rather than record adjacency, determine which subset is
active.

For the initial living-room prompt, the supplied expected content and layout
is:

```text
>What will you do?
Save Progress               NET Access
Go outside                  Change Settings
```

This is a runtime acceptance target, not an observation of this candidate.
The four option rows therefore correspond to left-top `Save Progress`,
right-top `NET Access`, left-bottom `Go outside`, and right-bottom
`Change Settings`.

## Why RR05 and RR06 do not receive it

- RR05 owns `dialogue_glyph_context_tick` and its cell request at ELF
  `0x736AC`.  General options never enter that context or tagged cell array.
- RR06 owns the separate demon-negotiation renderer at ELF `0xAB4B0` and its
  printable call at `0xAB780`.
- The general handler independently walks EVE option records and calls the
  legacy decoder at `0x76368` every frame.

## General-option contracts

Position is selected by option count:

| Count | Row coordinates `(x,y)` |
|---|---|
| 2 | `(0x60,0xCC)`, `(0x60,0xDC)` |
| 3 | `(0x60,0xCC)`, `(0x100,0xCC)`, `(0x60,0xDC)` |
| 4 | `(0x60,0xCC)`, `(0x100,0xCC)`, `(0x60,0xDC)`, `(0x100,0xDC)` |

The selected row index is BSS `0x570FD4`.  Selected text uses `0xFFFFFFFF`;
other rows use `0x88888888`.  The handler does not call a separate cursor-sprite
renderer; this path expresses selection through color.  Direction masks
`0x10/0x40/0x20/0x80` update the row/column selection, and unavailable cells
marked `0xFFFF` are skipped.

The handler redraws every active option each frame.  Before replacing a legacy
handle it frees any nonnegative entry in the 8-by-21 handle matrix at BSS
`0x570FDC`.  On confirm mask `0x2000`, it resolves the selected row's result
command through `eve_command_ptr_resolve`, writes the new current stream at BSS
`0x5707D8`, frees all option handles, and returns.  The new direct-draw path
stores `-1`, preserving that lifecycle without creating a legacy handle.

Control dispatch remains ahead of the patched normal call.  `0x8000` ends a
row, and `0x8006`/`0x8007` retain their existing player-name expansion and
legacy draw path.

## Patch

`tools/patch_general_options_reroute.py` composes the unchanged RR05 and RR06
patchers, then replaces only the normal call at ELF `0x76368`.

The cave at file `0x13F540` / ELF `0x13F4C0`:

- unpacks the RR07 word in high-byte/low-byte order;
- draws type-8 mode `5` through `glyph_draw_extended` at ELF `0xCA9C`;
- draws the second cell at `x+8` and skips null padding;
- forwards the row color from `t0` for both cells;
- neutralizes the same runtime X/Y offsets required by RR05/RR06;
- returns `-1` as the legacy handle sentinel.

The two outer X accumulators at ELF `0x7629C` and `0x762A0` advance by 16
pixels per packed word.  The 15-pixel increments inside the player-name loop
remain unchanged.  RR05's shared-tail replay, RR06's offset neutralization,
and RR06's `s7` forwarding are byte-identical to v4.

## Static verification

Generated files are outside the repository:

| File | SHA-256 |
|---|---|
| `/tmp/eboot_rr0506_general_options.bin` | `b2687e626f14b3a2bcfdad6d7ce01da8db8fa86ab05e87217bceea4edda62ecb` |
| `/tmp/test_rr08_general_options.iso` | `2d46f183728b9b378da4fac48b772e4a9a09eefe309838363548755b34e5bbb8` |

Reports:

- `/tmp/rr08_general_options_patch.json`
- `/tmp/rr08_general_options_iso_verification.json`

The patcher verified source instructions, the hook relocation, executable cave
containment, zero cave input, all branch/J/JAL targets and delay slots, and the
complete allowed change set.  Two independent ISO builds are byte-identical.
Compared with the preferred v4 ISO, all 130 differing bytes are inside the
EBOOT extent and belong only to the two advance instructions, the normal
printable hook, and the new cave.  EVE, datapack, and every other ISO region
are byte-identical to v4.

## Runtime status

### Supplied candidate observation — 2026-06-19 00:48 EDT

The tester reported success and supplied a frame from
`/tmp/test_rr08_general_options.iso`.  The frame directly establishes:

- `>What will you do?` remains correctly rendered.
- The four general options now render as readable type-8 text with the expected
  two-column content and order: `Save Progress`, `NET Access`, `Go outside`,
  and `Change Settings`.
- The old corrupt legacy-texture option rendering is absent from the frame.
- `Save Progress` is selected in white while the other three options are gray,
  confirming selected/unselected color forwarding for this state.
- All four items occupy their intended two-row/two-column menu positions.

This is supplied human runtime evidence, separate from the static reports.
The single frame does not establish directional navigation, confirmation/result
dispatch, teardown, or behavior of other general-option menus.
