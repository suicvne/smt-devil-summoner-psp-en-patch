# Negotiation Choice Renderer — Reverse-Engineering Map

This is the disassembly-grounded map of the negotiation choice/menu path in the
Spanish decrypted EBOOT (`iso/EBOOT_ES_DECRYPTED.bin`). It supersedes the
guesswork in earlier patch attempts (`patch_es_eboot_choice_low_v4..v8`), which
all hooked the wrong rows and one of which (`v8`) froze.

## Address conventions

- Load/runtime base used by the patch tools: `BASE_LOAD = 0x08804000`.
- File offset ↔ runtime VMA: `file = VMA - 0x08804000 + 0x80`.
- The docs' older "VMA 0xNNNNN" notation = `VMA_here - 0x08804000`
  (i.e. `0x35b64` in old notes = capstone VMA `0x08839b64`, file `0x35be4`).

Disassemble with:
```bash
python3 /tmp/disas_eboot.py iso/EBOOT_ES_DECRYPTED.bin 0x8839c10 0x883a000
```
(capstone, MIPS32 little-endian, base = VMA).

## The big draw function: `0x88395fc` (frame `-0x200`)

Prologue at `0x88395fc`. This single function:

1. **`0x88395fc`–`0x8839b64` — populates the stack frame** from rodata
   templates via `lwl/lwr` + `swl/swr` block copies:
   - Static menu-label rows are copied to `sp+0x00, 0x10, 0x20, 0x30, 0x40,
     0x50, 0x60, 0x68, 0x73` from rodata near `0xefb00`.
   - **The choice text buffer is copied to `sp+0x80` (96 bytes) from rodata
     `0xefb5c`** (loop at `0x88397e4`).
2. **`0x8839b64` — the hook point** all prior attempts used. The 3 replaced
   instructions are `li v1,1; lui v0,7; sw v1,0x6e28(v0)` (a state flag).
3. **`0x8839c10`–`0x8839e2c` — STATIC label draw loops.** Each reads a glyph
   with `lbu` at a **fixed `sp+off`** using **stride 2** (`sll s2,1`), i.e. it
   reads the low byte of 16-bit cells: offsets `0x21,0x00,0x0b,0x12,0x30,0x40,
   0x50,0x61`. These are the static command labels and already work in Spanish.
   **These are the rows v4–v8 normalized — the wrong target.**
4. **`0x8839e2c` onward — DYNAMIC choice draw loops.** This is the real player
   choice list. Each line reads:
   ```
   lbu v0, -0x53d0(s3)      ; line index (0..5) from global 0x3eac30[k]
   jal 0x8943894            ; index -> (v0 = line*9, t9 = x base)
   addu v0, v0, s2          ; STRIDE 1 (packed bytes)
   addu v0, v0, sp
   lbu a3, 0x82(v0)         ; glyph byte at sp+0x82 + line*9 + s2
   jal 0x8943854            ; proportional-width x cursor
   jal 0xc998               ; draw glyph
   ; count = 9 chars per line, 6 lines
   ```

## What the Spanish patch already changed (vs JP `ULJM05053_EBOOT.BIN`)

At the same VMAs, JP reads **`lhu`** (16-bit glyphs), fixed `s2*16` cell width,
and packs choice lines 16 bytes apart at `sp+0x80` (`(line*8+s2)*2`). The Spanish
patch rewrote the dynamic loop to:

- read **`lbu`** (single-byte glyph),
- pack lines **9 bytes apart** at **`sp+0x82`**,
- proportional width via helper `0x8943854` (width table at `0x8942a88+glyph`,
  running x cursor at `0x8943c10`) and x-base via `0x8943894`.

**Conclusion: the choice renderer already consumes packed spanish-low bytes.**
The renderer is NOT what needs patching.

## The actual choice text source

The `sp+0x82` buffer is initialized from the rodata template at **`0xefb5c`**
(file `0xefbdc`), laid out as 6 lines × 9 bytes (line bases 0,9,18,27,36,45),
each NUL-padded. In the Spanish EBOOT this template still contains **Japanese
glyph IDs** (values `0x0b–0x2e`, which are *not* in
`tables/smt_ds_spanish_low.tbl`): the standard negotiation command menu was left
untranslated.

```
line0 sp+0x82+ 0: 17 0b 11 13 0b 00 00 00 00
line1 sp+0x82+ 9: 0f 1d 1e 0b 0e 19 00 00 00
line2 sp+0x82+18: 17 0b 1a 0b 00 00 00 00 00
line3 sp+0x82+27: 19 0c 14 0f 1e 19 00 00 00
line4 sp+0x82+36: 0b 18 0b 16 13 24 0b 1c 00
line5 sp+0x82+45: 1c 0f 0d 1f 1a 0f 1c 0b 1c
```

If these lines are the visible choices, **translating them is a rodata data
edit at `0xefb5c`** (replace the Japanese glyph IDs with spanish-low Latin glyph
bytes, NUL-padded to 9 per line) — no code hook required, so it cannot freeze.
If a script path overwrites `sp+0x82` per-frame (text id = `choice_index + 45`,
set by `0x3d5b8` / loaded by the `0x3d610` walker), then the fix is to make that
populate path write packed spanish-low into `sp+0x82` instead.

## Why v8 froze

`build_normalize` in `v8` rewrites any row whose first two bytes are both
nonzero ("packed"). Applied to the static rows at `sp+0x21,0x00,...`, which hold
16-bit-cell label data and arbitrary numeric/stack values, it clears and
re-packs non-text data, corrupting state the subsequent menu/help path depends
on → freeze. `v7` only touched rows starting with `01 2C` (none of these do), so
it ran but did nothing.

## Diagnostic results (diag_choice_buffer.py)

The diagnostic (fill `sp+0x82` with AAAAAA…) showed those letters at the **TOP
of screen** (y≈51–195), NOT in the dialogue box. Conclusion: `sp+0x82` / the
big draw function `0x88395fc` draws the **top-screen command menu**, not the
dialogue-box response rows.

## Ruled-out renderers (in-emulator tests)

The following were force-patched to a constant glyph and had no effect on the
dialogue-box "garbage rows under the demon's line":

| Address | Description |
|---------|-------------|
| `0x88395fc` sp buffers `sp+0x00..0x74`, `sp+0x82` | Top-screen command menu |
| `0x8835c34`, `0x88377ac`, `0x8837828` | `-0x64(v0)` 0x68-stride choice-table readers (other menus) |
| `0x88417d4` | lhu in choice sub-renderer `0x8841788` (0x8004 handler) |
| `0x88417e8` | Context of lhu→lbu trial (no effect) |

## The actual dialogue-box path (s0==0 negotiation mode)

The text walker at VMA `0x8841610` (file `0x3D690`) dispatches on mode `s0` =
`*(0x214F2)`. For **s0==0** (negotiation, set by `jal 0x3d5b8` with a1=0):

```
; walker 0x8841610, s0==0 branch:
addiu $v0, $zero, 0x54    ; entry size = 0x54 bytes
mult  $s1, $v0             ; s1 = text_id (choice_index + 45)
lw    $v1, 0x38($s2)       ; v1 = table_base from global 0x2F853C+0x38
mflo  $v0
addu  $v1, $v1, $v0        ; v1 = table_base + text_id * 0x54
move  $s2, $v1             ; s2 = entry pointer
addiu $s3, $zero, 8        ; x = 8
j     0x8942DD8            ; → Spanish renderer
nop
```

The walker NEVER reaches the glyph loop at `0x88416B0` or the choice
sub-renderer at `0x8841788` (0x8004 handler) for s0==0. Both are for other
modes (s0==1, s0==2) and are not on the negotiation dialogue-box path.

## The Spanish renderer at 0x08942DD8 (file 0x13EE58)

Added by the Spanish patch team (JP had zeros). Reads bytes from `s2` with
**`lbu`** (correct for Spanish-low). Control-byte handling:
- `0x80`: resets x cursor, continues
- `0x81`: y += 16 (next line), continues  
- `0x82`, `0x84`: other controls
- `0x00`: NUL → terminates via `jal 0xc5c8` returning 0 → glyph loop exits
- Printable: `sll a0, glyph, 8; j 0x88416B0` → glyph loop draws it

The glyph loop at `0x88416B0` uses `jal 0xc5c8` to extract the glyph (byte-
swap of `glyph<<8` → returns glyph), draws via `jal 0xc998`, increments s2, 
and loops back to `0x88416A8 → j 0x8942DD8` (the Spanish renderer).

**The renderer is correct; it already reads Spanish-low bytes.**

## The choice table

Two separate table structures in the global at module `0x2F853C`:
- `*(+0x10)` = 0x68-stride JP table (used by old `0x8841788` for s0≠0 modes)
- `*(+0x38)` = 0x54-stride table (used by Spanish renderer for s0==0)

The `*(+0x38)` table is populated at runtime (in BSS, starts at zero). If it
points to JP-format data or remains NULL, the Spanish renderer draws garbage or
crashes.

`text_id = choice_index + 45` where `choice_index = *(0x76B15)`.

## Bug B1: y-position uninitialized (confirmed from code)

The JP walker at module 0x3D6A8 had:
```
addiu $s7, $zero, 8    ; y = 8
move  $s6, $zero       ; char counter = 0
jal   0xc5c8           ; glyph reader
lhu   $a0, ($s2)       ; DELAY: read 16-bit JP glyph
```

The ES patch replaced `addiu $s7, $zero, 8` with `j 0x8942DD8` and left the
delay slot as `nop`. So $s7 (y-position) is **uninitialized** when the Spanish
renderer first runs — text may draw at y=0 (off screen) or garbage y.

**Fix** (`tools/patch_es_eboot_choice_yinit.py`): change delay slot at file
`0x3D72C` (module `0x3D6AC`) from `nop` to `ori $t0, $zero, 0x20`. This
triggers the Spanish renderer's initialization branch (`beq $t0, 0x20`) which
sets s7=8 and s3=8 before reading the first byte. Safe, 4-byte in-place edit.

## Bug B2: choice table content is JP format, not Spanish-low

`*(global_0x2F853C + 0x38)` (module `0x2F8574`) is a runtime pointer to the
0x54-stride choice-text table. This pointer lives in BSS (zero at load time) and
is populated when a negotiation event loads — likely from the EVE script.

The table has **JP 16-bit LE** data. The Spanish renderer reads `lbu` (single
byte): the **low byte** of each JP glyph (e.g. `0x17` for JP glyph `0x0017`)
is drawn, then `0x00` (high byte) terminates the string. Net effect: **one JP
glyph drawn per choice line** = garbled row.

If the EVE data uses Spanish-low with `01 2C` wrapper, the renderer sees `0x01`
(glyph 1 = garbage) then `0x2C` (`!`-adjacent glyph), then actual text.

## Bug B2 fix: dialogue choice text patch v1

`tools/patch_es_eboot_choice_dialogue_v1.py` — 4 in-place edits:

| File offset | Change | Purpose |
|-------------|--------|---------|
| 0x3D720 (0x088416A0) | `move $s2,$v1` → `addiu $s2,$v1,2` | Skip `01 2C` wrapper at start of entry |
| 0x3D72C (0x088416AC) | `nop` → `ori $t0,$zero,0x20` | Enable y=8 init in Spanish renderer |
| 0x3D740 (0x088416C0) | `ori $v1,0x8001` → `ori $v1,0x0001` | Repurpose dead check to catch 0x01 |
| 0x3D744 (0x088416C4) | `beq→0x8841804` → `beq→0x8841704` | 0x01 byte exits string cleanly |

**Safety**: `s0==1` path (which used 0x8001 line-break) is confirmed dead — `*(0x214F2)` is never set to 1 at runtime. The `beq $v0,0x8001` check was unreachable dead code; repurposed safely.

**Assumption**: Each choice table entry begins with `01 2C` (Spanish-low wrapper). If the runtime table has JP 16-bit data instead, dialogue box choices will be blank or show wrong characters. Use the YINIT ISO to confirm the format.

## Top-screen command menu labels

`tools/patch_es_eboot_choice_menu_labels.py` — patches the 6 choice label rows
in `sp+0x82` (rodata at `file 0xEFBDC+2`, 6 × 9 bytes) with Spanish-low text.
Default PLACEHOLDER labels: PLEAD / CAJOLE / TALK / FLEE / REQUEST / FAREWELL.
JP original labels unknown without the JP glyph table; run with `--labels` to override.

## Test ISOs ready

| ISO | What it tests |
|-----|---------------|
| `DS-Choice-Low-Test-LOCALIZED-EBOOT-CHOICETEXT-DIAG.iso` | Forces s2 → "ABCDEF\0" AND sets y=8. If "ABCDEF" appears in dialogue box → Spanish renderer confirmed. |
| `DS-Choice-Low-Test-LOCALIZED-EBOOT-YINIT.iso` | y-init fix only. Shows actual JP choice content at y=8. |
| `DS-Choice-Low-Test-LOCALIZED-EBOOT-FULL-V1.iso` | All 5 fixes: dialogue v1 (4 edits) + placeholder top-menu labels. |

Scripts: `tools/patch_es_eboot_choice_dialogue_v1.py`, `tools/patch_es_eboot_choice_menu_labels.py`, `tools/diag_choice_text.py`, `tools/patch_es_eboot_choice_yinit.py`.

## Test sequence

1. Test **CHOICETEXT-DIAG**: If "ABCDEF" appears in dialogue box → Spanish renderer confirmed.
2. Test **YINIT**: See JP characters at y=8. If they look like kanji/kana → JP 16-bit format (addiu+2 skip will need adjustment). If they look garbled with some Latin letters → table has `01 2C` wrapped Spanish-low (addiu+2 is correct).
3. Test **FULL-V1**: If dialogue choices show translated English text → DONE for that part. Fix top-menu labels with correct JP-decoded strings.

## Remaining unknown (pre-2026-06-14)

The correct English/Spanish translations of the 6 top-screen negotiation command labels. The JP glyph IDs (0x0B–0x24) at `file 0xEFBDC+2` need the JP glyph table to decode. The user (project lead) should be able to identify these from JP gameplay or reference.

---

## Session 2026-06-14: renderer dependency + data source investigation

### Fix C is required for ALL Spanish renderer paths

`0x08942E7C: nop → ori $t0,$zero,0` (v3 fix C) was originally understood as a
choice-text-only fix. Testing confirmed it is a **hard dependency for every code
path that calls the Spanish renderer at 0x08942DD8**, including the negotiation
dialogue text ("Mister, who are you?").

**Root cause:** The Spanish renderer initialises x/y on the first call when
`t0 == 0x20`. After init, without fix C, `t0` remains `0x20`. On the next
per-character call from the external loop (`j 0x8942DD8` at 0x088416A8), the
renderer sees `t0 == 0x20` again and re-initialises — resetting x=8, y=8 every
character. Every glyph lands at the same position and stacks into a garbled
block.

The base ES EBOOT has this bug for both negotiation dialogue text and choice
text. v3 fix C patches the delay slot of the `j 0x08942DE4` (return-to-read-loop
jump) inside the init branch: `nop → ori $t0,$zero,0`. This clears the init
flag after the first character so subsequent iterations skip it.

**Observed:** building `DS-diag-ABCDEF.iso` from the base EBOOT with only the
diag hook (no fix C) caused both the dialogue text and the choices to garble.
The overworld comp menu (different renderer path, no Spanish renderer) was
unaffected.

**Implication for future patching:** fix C must be included in any EBOOT build
that touches the negotiation screen. The diag hook alone is insufficient.

### diag_choice_text.py docstring bug (fixed)

The comment at line 25 said `Cave address: 0x08942F3C` but the actual code
variable `CAVE_VMA = 0x0894303C` was already correct (matches `CAVE_FILE =
0x13F0BC`). The comment has been corrected; the tool itself was never broken.

### Choice table data source: static analysis results

**Goal:** identify what populates `*(0x2F8574)` (the 0x54-stride choice table
base pointer) and from which file.

**Walker pointer setup (confirmed from disassembly):**

```
0x0884161C: lui   $v1, 0x0030       ; v1 = 0x00300000
0x08841624: addiu $s2, $v1, -0x7AC4 ; s2 = 0x002F853C  (struct base)
...
0x08841690: mult  $s1, $v0           ; s1 = text_id, v0 = 0x54
0x08841694: lw    $v1, 0x38($s2)     ; v1 = *(0x2F8574)  ← choice table base
0x08841698: mflo  $v0
0x0884169C: addu  $v1, $v1, $v0     ; v1 = base + text_id * 0x54
```

The raw `s2 = 0x002F853C` value above was interpreted before applying PSP
relocations. It does not establish a runtime BSS address or a choice-table owner.
An unsuccessful direct-store search cannot establish that EVE initializes it.
The choice table's actual producer still needs runtime/relocation evidence.

**Correction: `0x088BB71C` sets GU sprite extents, not an EVE pointer.**
The relocated candidate loads the current GU context from `0x089F61F0`:

```
0x088BB71C: lui   $v1, 0x089f
0x088BB720: lw    $t0, 0x61f0($v1)   ; current GU context
0x088BB724: sw    $a3, 0x44($t0)     ; screen Y span
0x088BB728: sw    $a0, 0x38($t0)     ; texture U span
0x088BB72C: sw    $a1, 0x3c($t0)     ; texture V span
0x088BB730: jr    $ra
0x088BB734: sw    $a2, 0x40($t0)     ; screen X span; delay slot
```

The reader at `0x088BB738` passes these four fields to the textured-sprite
emitter at `0x088BC7F0`, which adds them to starting U/V/X/Y coordinates and
stores the second vertex. The readable setter and its ABI passed 80 original
MIPS cases at O0/O2, including a pointer-cell alias; see
`re/port/orchestrator/VERIFICATION.md`. A missing direct `jal` does not prove an
indirect caller exists. This setter is not evidence for the choice table.

### EVE file structure (partial)

`flwdat/eve_files.bin` — 2,830,640 bytes — loaded at `disc0:/sce_lbn0x5b50`
(sector 23376, matching `ISO_EVE_OFFSET = 47874048`).

**Header (bytes 0–0x7F):** 30-entry table.
- `[0x00]` uint32 = 30 (section count)
- `[0x04..0x7B]` 30 × uint32 = section buffer sizes (RAM allocation per section):
  - Sections 0–4, 7–22 (21 total): `0x00012000` = 73,728 bytes each
  - Section 5: `0x000F4000` = 999,424 bytes
  - Section 6: `0x00000040` = 64 bytes
  - Section 23: `0x000404D0` = 263,376 bytes
  - Section 24–25: `0x000003D0` = 976 bytes each
  - Section 26–27: `0x00000550` = 1,360 bytes each
  - Section 28: `0x00003950` = 14,672 bytes
  - Section 29: `0x0000000A` = 10 bytes

**Binary block `0xA0–0x487F` (18,400 bytes, before loc 1):** A sorted table
of 16-bit game codes (`0x0000, 0x001F, 0x002E, 0x0031, ...`). Likely the
character-width or glyph-mapping table used by the Spanish renderer
(`0x8942a88+glyph` in the RE doc).

**Text/loc sections:** 21 loc regions (as defined in `dumpme.txt`), interleaved
with binary data. All accounted for by the pipeline.

**File tail (`0x26139A–0x2B312F`):** Mostly zero padding. Final bytes are a
repeating `00 FF 00 FF` pattern (palette/colour table) followed by the string
`PSPCHECK\r\n` at `0x2B3119` — standard PSP integrity marker.

**The 0x54-stride choice table was not found in any binary section of the EVE
file by static scan.** The choices may be in a section that requires the EVE
engine's internal offset/relocation scheme to locate — i.e., the engine knows
which section holds the choice data and adds the section's runtime load address
as the base pointer.

### Next step to unblock

**PPSSPP write watchpoint** on RAM address `0x002F8574` during a negotiation
encounter. When the watchpoint fires it reveals:
1. The instruction that writes the pointer (and which function/file it's in)
2. The pointer value itself — subtracting the EVE file's runtime load base gives
   the file offset of the choice table

Once the file offset is known, a patch tool can overwrite those 0x54-byte
entries with Spanish-low encoded choice text, completing the fix.
