# RR02 — Type=8 Code→Character Map and Dialogue Register Map

Date: 2026-06-18  
Scope: static analysis of JP `ULJM05053_EBOOT.BIN` and the decoded JP
`datapack.bin` section 0008; no PPSSPP/runtime evidence was used.

## Result

The complete type=8 mapping is:

```text
 1       filled marker/pill
 2–11    0–9
12–37    A–Z
38–63    a–z
64       -
65       _
66       ↑
67       ↓
68       &
69       (
70       )
71       '
72       blank (usable as a width-consuming space)
```

This is not the previously hypothesized `1–10 = 0–9` arrangement. Code 1 is
a special filled marker, so every alphanumeric code is shifted by one from
that hypothesis.

The dialogue register premise in `PACKETS.md` is also incorrect. At the
`glyph_texture_decode` call, no saved register contains the unmodified context
pointer or row. The safe live-state formulas are:

```text
$t3 = row
$t4 = column
$s0 = context + row*4
$s1 = context + (row*30 + column)*4
context = $s0 - ($t3 << 2)
handle_slot = $s1 + 0xA4
```

Consequently, an RR05 cave must not treat `$s1` as the context pointer.

## Complete map

`atlas` evidence means direct inspection of the decoded JP section 0008 cell
at `U=(code % 32)*8`, `V=(code / 32)*12+220` (integer division). The decoded
PNG used for inspection has SHA-256
`dafa28af0223dd5495b962c3e730115c4f0a2bafd632a86f9b03a65fc94ab9d5`.

| Code | Hex | Character | U | V | Evidence | Confidence |
|---:|---:|:---:|---:|---:|---|---|
| 1 | 01 | filled marker/pill (`●`) | 8 | 220 | atlas; special code-1 handling in `glyph_list_renderer` | confirmed pixels; semantic label hypothesis |
| 2 | 02 | `0` | 16 | 220 | atlas | confirmed-jp |
| 3 | 03 | `1` | 24 | 220 | atlas | confirmed-jp |
| 4 | 04 | `2` | 32 | 220 | atlas | confirmed-jp |
| 5 | 05 | `3` | 40 | 220 | atlas | confirmed-jp |
| 6 | 06 | `4` | 48 | 220 | atlas | confirmed-jp |
| 7 | 07 | `5` | 56 | 220 | atlas | confirmed-jp |
| 8 | 08 | `6` | 64 | 220 | atlas | confirmed-jp |
| 9 | 09 | `7` | 72 | 220 | atlas | confirmed-jp |
| 10 | 0A | `8` | 80 | 220 | atlas | confirmed-jp |
| 11 | 0B | `9` | 88 | 220 | atlas | confirmed-jp |
| 12 | 0C | `A` | 96 | 220 | atlas | confirmed-jp |
| 13 | 0D | `B` | 104 | 220 | atlas | confirmed-jp |
| 14 | 0E | `C` | 112 | 220 | atlas | confirmed-jp |
| 15 | 0F | `D` | 120 | 220 | atlas | confirmed-jp |
| 16 | 10 | `E` | 128 | 220 | atlas | confirmed-jp |
| 17 | 11 | `F` | 136 | 220 | atlas | confirmed-jp |
| 18 | 12 | `G` | 144 | 220 | atlas | confirmed-jp |
| 19 | 13 | `H` | 152 | 220 | atlas | confirmed-jp |
| 20 | 14 | `I` | 160 | 220 | atlas | confirmed-jp |
| 21 | 15 | `J` | 168 | 220 | atlas | confirmed-jp |
| 22 | 16 | `K` | 176 | 220 | atlas | confirmed-jp |
| 23 | 17 | `L` | 184 | 220 | atlas | confirmed-jp |
| 24 | 18 | `M` | 192 | 220 | atlas | confirmed-jp |
| 25 | 19 | `N` | 200 | 220 | atlas | confirmed-jp |
| 26 | 1A | `O` | 208 | 220 | atlas | confirmed-jp |
| 27 | 1B | `P` | 216 | 220 | atlas | confirmed-jp |
| 28 | 1C | `Q` | 224 | 220 | atlas | confirmed-jp |
| 29 | 1D | `R` | 232 | 220 | atlas | confirmed-jp |
| 30 | 1E | `S` | 240 | 220 | atlas | confirmed-jp |
| 31 | 1F | `T` | 248 | 220 | atlas | confirmed-jp |
| 32 | 20 | `U` | 0 | 232 | atlas | confirmed-jp |
| 33 | 21 | `V` | 8 | 232 | atlas | confirmed-jp |
| 34 | 22 | `W` | 16 | 232 | atlas | confirmed-jp |
| 35 | 23 | `X` | 24 | 232 | atlas | confirmed-jp |
| 36 | 24 | `Y` | 32 | 232 | atlas | confirmed-jp |
| 37 | 25 | `Z` | 40 | 232 | atlas | confirmed-jp |
| 38 | 26 | `a` | 48 | 232 | atlas | confirmed-jp |
| 39 | 27 | `b` | 56 | 232 | atlas | confirmed-jp |
| 40 | 28 | `c` | 64 | 232 | atlas | confirmed-jp |
| 41 | 29 | `d` | 72 | 232 | atlas | confirmed-jp |
| 42 | 2A | `e` | 80 | 232 | atlas | confirmed-jp |
| 43 | 2B | `f` | 88 | 232 | atlas | confirmed-jp |
| 44 | 2C | `g` | 96 | 232 | atlas | confirmed-jp |
| 45 | 2D | `h` | 104 | 232 | atlas | confirmed-jp |
| 46 | 2E | `i` | 112 | 232 | atlas | confirmed-jp |
| 47 | 2F | `j` | 120 | 232 | atlas | confirmed-jp |
| 48 | 30 | `k` | 128 | 232 | atlas | confirmed-jp |
| 49 | 31 | `l` | 136 | 232 | atlas | confirmed-jp |
| 50 | 32 | `m` | 144 | 232 | atlas | confirmed-jp |
| 51 | 33 | `n` | 152 | 232 | atlas | confirmed-jp |
| 52 | 34 | `o` | 160 | 232 | atlas | confirmed-jp |
| 53 | 35 | `p` | 168 | 232 | atlas | confirmed-jp |
| 54 | 36 | `q` | 176 | 232 | atlas | confirmed-jp |
| 55 | 37 | `r` | 184 | 232 | atlas | confirmed-jp |
| 56 | 38 | `s` | 192 | 232 | atlas | confirmed-jp |
| 57 | 39 | `t` | 200 | 232 | atlas | confirmed-jp |
| 58 | 3A | `u` | 208 | 232 | atlas | confirmed-jp |
| 59 | 3B | `v` | 216 | 232 | atlas | confirmed-jp |
| 60 | 3C | `w` | 224 | 232 | atlas | confirmed-jp |
| 61 | 3D | `x` | 232 | 232 | atlas | confirmed-jp |
| 62 | 3E | `y` | 240 | 232 | atlas | confirmed-jp |
| 63 | 3F | `z` | 248 | 232 | atlas | confirmed-jp |
| 64 | 40 | `-` | 0 | 244 | atlas; every immediate-code direct caller passes `0x40` | confirmed-jp |
| 65 | 41 | `_` | 8 | 244 | atlas | confirmed-jp |
| 66 | 42 | `↑` | 16 | 244 | atlas | confirmed-jp |
| 67 | 43 | `↓` | 24 | 244 | atlas | confirmed-jp |
| 68 | 44 | `&` | 32 | 244 | atlas | confirmed-jp |
| 69 | 45 | `(` | 40 | 244 | atlas | confirmed-jp |
| 70 | 46 | `)` | 48 | 244 | atlas | confirmed-jp |
| 71 | 47 | `'` | 56 | 244 | atlas | confirmed-jp |
| 72 | 48 | blank / space | 64 | 244 | atlas cell is entirely blank | confirmed pixels; space role inferred |

There are no visually unidentified codes. Codes 1 and 72 are not ordinary
printing glyphs, but their pixels are unambiguous. Code 72 is preferable to
code 0 for literal spaces because it is accepted by the renderer and consumes
a normal glyph position; code 0 exits without drawing.

## Static call-site findings and packet corrections

The JAL byte pattern `A7 32 00 0C` occurs 39 times. All 38 calls with an
immediate `$a3` load pass code `0x40` (`-`). The remaining call at ELF
`0x6B4EC` loads the code from an entry, rather than using an immediate.

The address ranges in the earlier function note mix file offsets and ELF
addresses. For example:

- file `0x33954` is ELF `0x338D4`, the first cluster-2 JAL;
- ELF `0x33954` is the setup for another code-64 call at ELF `0x33964`;
- file `0x2DDD8` is ELF `0x2DD58`, while ELF `0x2DDD8` is the sixth
  cluster-1 JAL.

Both interpretations still show only immediate code 64.

ELF `0x72854` contains no call to `glyph_draw_extended`. It is a debug input
handler which calls `talk_eve_session_init` at ELF `0x728F0`. The visible
literal `TALK TESET` belongs to a separate UI draw path, so it cannot provide
type=8 code evidence. No mappings in this artifact are attributed to it.

## Missing printable ASCII and available cells

All existing codes have an assignment. The printable ASCII characters not
present in the current type=8 map are:

```text
! " # $ % * + , . / : ; < = > ? @ [ \ ] ^ ` { | } ~
```

That is 26 missing characters. Code 72 should be retained as the dedicated
space, not reclaimed. With the existing 256-pixel-high atlas and 12-pixel row
at V=244, only codes 73–95 (23 cells) remain geometrically available. Code 96
would start at V=256 and is out of bounds. Therefore RR04 cannot add all 26
missing printable ASCII characters merely by raising the guard; it must omit
at least three unused punctuation characters, reclaim existing symbols, or
change the atlas/layout.

## Range guard

At ELF `0xCAA0`, file `0xCB20`:

```text
49 00 E2 28    slti $v0, $a3, 0x49
```

Together with the later `bnez $a3`, this accepts codes 1–72. The immediate can
be raised. With the current atlas geometry, 95 is the largest safe code unless
the texture/layout changes.

## `dialogue_glyph_cell_request` register map

Function: ELF `0x735E8`, file `0x73668`.

| Point/register | Value | Evidence |
|---|---|---|
| entry `$a0` | context pointer | function interface |
| `$t0` after ELF `0x735F4` | context pointer | `move $t0,$a0` |
| `$t3` | row | `lw $t3,0x20($t0)` at ELF `0x73618` |
| `$s0` | `context + row*4` | `sll $v1,$t3,2`; `addu $s0,$v1,$t0` |
| `$t4` | column | `lw $t4,0x38($s0)` |
| `$s1` | `context + (row*30+column)*4` | arithmetic at ELF `0x73640–0x73664` |
| `$t0` at decode call | `*(context+0xA0)` | overwritten by `lw $t0,0xA0($t0)` |

The function saves only `$s0` and `$s1`. Neither is the raw context pointer,
and neither is the row. The row stays in caller-saved `$t3` through the decode
call site. Static dataflow therefore contradicts the prior RR01 statement
that `$s1` is the context pointer.

At the replacement point, RR05 can recover and use the required values as:

```mips
sll   scratch, $t3, 2
subu  context, $s0, scratch       # context = s0 - row*4
lw    x_step, 0x10(context)
addiu handle_slot, $s1, 0xA4     # exact cell's handle entry
```

The existing `$s1` expression also means the RR01 free-loop sentinel is simply
`sw -1,0xA4($s1)` for this cell; no separate cell-index recomputation is
needed. For a packed second character in the following column, its sentinel
slot is `0xA8($s1)`. Also, `$t3` and the other `$t` registers are caller-saved
and `glyph_draw_extended` uses them internally. RR05 must derive and preserve
the context (and any other live values it still needs) before its first JAL.

## Decode JAL verification

The call is at ELF `0x736AC`, file `0x7372C`:

```text
AA 7B 02 0C    jal 0x9EEA8
21 20 83 00    addu $a0,$a0,$v1       # delay slot
```

This matches the expected target `glyph_texture_decode` at ELF `0x9EEA8`.
The return instruction stores the returned handle with
`sw $v0,0xA4($s1)`.

## Downstream implications

- Existing examples that assume `A=11` or `H=8` are invalid. The correct
  values are `A=12`, `H=19`, `a=38`, etc.
- RR05 must use the live-state recovery above, not `$s1` as context.
- RR05 must not return through the original `sw $v0,0xA4($s1)` at ELF
  `0x736B4` after writing the sentinel: that store would overwrite the first
  `0xFFFFFFFF`. It should resume at ELF `0x736B8`, or deliberately restore
  `$v0=-1` before executing ELF `0x736B4`.
- RR07 should encode literal space as code 72. Code 0 remains useful only as
  an odd-length packed-word null pad.
