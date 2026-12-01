# RR09 — Inserter Cursor Position Analysis

**Status:** COMPLETE — all six handler addresses found, x/y source identified.

---

## 1. Architecture Overview

Inserter codes (0x8006 LNAME, 0x8007 FNAME, etc.) are processed in **two separate phases**:

| Phase | When | Function | Purpose |
|-------|------|----------|---------|
| **SETUP** | When EVE stream is first parsed (ingest) | ELF 0x73DD0 dispatcher | Stores code/string-ptr in context |
| **RENDER** | Each frame (legacy renderer) | ELF 0x76000+ outer loop | Draws name with JP glyph_texture_decode |

The misalignment problem: the RENDER phase uses **fixed hardcoded coordinates** (x=96, y=204 for menu; from a fixed table for dialogue) rather than the current type-11 cursor position maintained by the RR05 replay cave.

**RR10 fix strategy:** Intercept at the SETUP phase (INGEST) and store the inserter characters **directly into the tagged-cells array** so the REPLAY CAVE draws them at the naturally accumulated inline position. This eliminates the legacy RENDER phase for these codes.

---

## 2. Setup-Phase Dispatcher

**Entry:** ELF `0x73DD0`  
**Calling convention:** PSP non-standard — uses `t7` as return address, `t5` as stack pointer.

```
ELF 73DD0:  addiu t5,t5,-16    ; push frame
            sw t8,0(t5)
            andi a1,a1,0xffff  ; a1 = code (16-bit)
            addu t8,a0,zero    ; t8 = a0 = CONTEXT POINTER (live throughout)
            sw t7,4(t5)
            lw v0,40(a0)       ; ctx+40 = control-code counter
            addiu a0,a1,-32768 ; a0 = code - 0x8000 (table index)
            sltiu v1,a0,36     ; range check (codes 0x8000..0x8023)
            addiu v0,v0,1      ; counter++
            beq v1,zero,73E24  ; out of range: fallback (increment ctx+32)
            sw v0,40(t8)       ; ctx+40++
            lui v1,0x0011
            sll v0,a0,2        ; index * 4
            addiu v1,v1,-15608 ; v1 = ELF 0x10C308 (jump table base, pre-reloc)
            addu v0,v0,v1      ; table entry address
            lw a0,0(v0)        ; handler ELF vaddr (PRX loader patches to VMA)
            jr a0              ; jump to handler
            nop
```

At each handler entry:
- `t8` = context struct pointer ← **THE KEY REGISTER**
- `a1` = control code (0x8006 / 0x8007 / etc.)
- Return via `jr t7` (not `$ra`)

---

## 3. Jump Table: ELF 0x10C308

36 entries (codes 0x8000–0x8023). Values are **pre-relocation ELF vaddrs**; at runtime the PRX loader adds `LOAD_BASE = 0x08804000`.

| Index | Code | Name | Handler ELF | Handler VMA (runtime) |
|-------|------|------|------------|----------------------|
| 0 | 0x8000 | END | 0x73E44 | 0x08877E44 |
| 1 | 0x8001 | LF | 0x73E18 | 0x08877E18 |
| 2 | 0x8002 | CLEAR | 0x73E34 | 0x08877E34 |
| 3 | 0x8003 | PAUSE | 0x73E44 | 0x08877E44 |
| 4 | 0x8004 | DPAUSE | 0x73E44 | 0x08877E44 |
| 6 | **0x8006** | **LNAME** | **0x73E4C** | **0x08877E4C** |
| 7 | **0x8007** | **FNAME** | **0x73E70** | **0x08877E70** |
| 25 | **0x8019** | **DNAME** | **0x73EB8** | **0x08877EB8** |
| 27 | **0x801B** | **DISTRICT** | **0x73EE0** | **0x08877EE0** |
| 28 | **0x801C** | **CITY** | **0x73EF4** | **0x08877EF4** |
| 35 | **0x8023** | **NNAME** | **0x73F38** | **0x08877F38** |

Unrecognized codes (index ≥ 36) increment `ctx+32` and fall through to the standard counter path at ELF `0x73E24`.

---

## 4. Handler Bodies

### LNAME (0x8006) — ELF 0x73E4C

```
73E4C: sw a1,44(t8)          ; ctx+44 = 0x8006
73E50: lui a2,0x003f
73E54: addu a0,t8,zero        ; a0 = context
73E58: addiu a2,a2,27902     ; a2 = ELF 0x3F6CFE  ← LNAME string table ptr (JP data)
73E5C: ori a1,zero,0x8006
73E60: jal 7352C              ; sub_7352C(ctx, 0x8006, 0x3F6CFE, 3)
73E64: addiu a3,zero,3        ; (delay slot) a3 = 3 (max JP char count)
73E68: j 73E28                ; return
73E6C: lw t7,4(t5)
```

### FNAME (0x8007) — ELF 0x73E70

```
73E70: lui a2,0x003f
73E74: addu a0,t8,zero
73E78: addiu a2,a2,27896     ; a2 = ELF 0x3F6CF8  ← FNAME string table ptr (JP data)
73E7C: j 73E5C                ; falls into LNAME body at ori a1,...
73E80: ori a1,zero,0x8007     ; (delay slot) a1 = 0x8007
```

### DNAME (0x8019) — ELF 0x73EB8

```
73EB8: lui v0,0x003f
73EBC: jal 74360              ; demon-name lookup sub_74360(halfword from 0x3F62DC)
73EC0: lhu a0,25308(v0)       ; (delay slot) a0 = *(ELF 0x3F62DC)
73EC4: addu a2,v0,zero        ; a2 = char_ptr returned
73EC8: addu a0,t8,zero        ; a0 = context
73ECC: ori a1,zero,0x8019
73ED0: jal 735A0              ; sub_735A0(ctx, 0x8019, demon_char_ptr, 8)
73ED4: addiu a3,zero,8
73ED8: j 73E28
```

### DISTRICT (0x801B) — ELF 0x73EE0

```
73EE0: lui a2,0x003f
73EE4: addu a0,t8,zero
73EE8: addiu a2,a2,27930     ; a2 = ELF 0x3F6D1A  ← district string ptr
73EEC: j 73E5C
73EF0: ori a1,zero,0x801b     ; (delay slot)
```

### CITY (0x801C) — ELF 0x73EF4

```
73EF4: lui a2,0x003f
73EF8: addu a0,t8,zero
73EFC: addiu a2,a2,27924     ; a2 = ELF 0x3F6D14  ← city string ptr
73F00: j 73E5C
73F04: ori a1,zero,0x801c     ; (delay slot)
```

### NNAME (0x8023) — ELF 0x73F38

```
73F38: lui a2,0x003f
73F3C: addu a0,t8,zero
73F40: addiu a2,a2,27908     ; a2 = ELF 0x3F6D04  ← nickname string ptr
73F44: ori a1,zero,0x8023
73F48: j 73E60                ; falls into sub_7352C call at addiu a3,...
73F4C: addiu a3,zero,8        ; (delay slot) a3 = 8
```

### sub_7352C (ELF 0x7352C) — Setup common path for LNAME/FNAME/DISTRICT/CITY/NNAME

Called as `sub_7352C(ctx, code, string_ptr, max_count)`. Stores in context:
- `ctx+136` (0x88) = code
- `ctx+140` (0x8C) = 0 (per-inserter column counter, initialized here)
- `ctx+144` (0x90) = string_ptr (or count from sub_734DC)

Does NOT draw anything. Sets up state for the legacy render-phase dispatcher.

---

## 5. Context Struct Layout (Confirmed from RR05 Replay Cave)

Base pointer `s0` in replay cave = context.

| Offset | Size | Contents | Source |
|--------|------|----------|--------|
| +0x08 | 4 | **x** — base x pixel for all rows (left edge of dialogue text block) | `lw s6,0x08(s0)` in replay cave |
| +0x0C | 4 | **y** — y pixel for the first row | `lw s3,0x0C(s0)` |
| +0x14 | 4 | **y_step** — pixels between rows | `lw s4,0x14(s0)` |
| +0x38 | 4×12 | **col_counts[12]** — per-row character count (32-bit each) | `addiu s7,s0,0x38` + `lw s5,0(s7)` |
| +0x40 | — | ctx+40: control-code counter (incremented by dispatcher) | |
| +0x44 | — | ctx+44: last control code dispatched | |
| +0x88 | 4 | Inserter control code (set by sub_7352C) | |
| +0x8C | 4 | Inserter column counter (0 at start) | |
| +0x90 | 4 | Inserter string ptr / count | |
| +0x94 | 4 | Encoding flag: 2 = type-8 re-encoded (set by RR05 ingest) | |
| +0x9C | 4 | Frame counter | |
| +0xA0 | 4 | Dialogue color | |
| +0xA4 | 1920 | Tagged cells: 12 rows × 40 cols × 4 bytes | `addiu s2,s0,0xA4` |

**Key conclusion:** `ctx+0x08` is the **fixed base x** for the text block — it does NOT move as characters are drawn. The running x during replay accumulates in register `s6` only (not stored back to context). Therefore, to draw an inserter at the correct inline position, the inserter characters must be stored in the tagged-cells array so the replay cave can render them at the naturally accumulated `s6` value.

---

## 6. Legacy Render Phase (for reference — to be bypassed by RR10)

The render dispatcher is embedded in the outer name-render function at ELF ~0x76000.

**LNAME dispatch:** ELF `0x761BC`  
**FNAME dispatch:** ELF `0x761C8`  
**Both converge at render loop:** ELF `0x761D0`  
**Per-char glyph call:** ELF `0x7623C` — `jal 9EEA8` (glyph_texture_decode, the JP compositor)

At the glyph call site (`0x7623C`):
- `a0` = `lhu(t5+32) + t9` — x passed to renderer (t9 is running pixel offset, +15 per char)
- `a1` = `lhu(t5+48)` — y passed to renderer
- t5+32 = hardcoded 96 (menu path), or context-derived (dialogue path)
- t5+48 = hardcoded 204 (menu path), or context-derived (dialogue path)

**These coordinates are wrong for inline English rendering** because they use the JP fixed-position system, not the type-11 cursor.

---

## 7. Calling Convention Summary

All six inserter setup handlers share the same non-standard PSP convention:

| Register | Role at handler entry |
|----------|----------------------|
| `t5` | Stack pointer (grows down, frame size 16) |
| `t7` | Return address |
| `t8` | **Context struct pointer** (the key arg) |
| `a1` | Control code (0x8006 / 0x8007 / etc.) |
| `a2` | Source string pointer (JP data) |
| `a3` | Max character count (3 or 8) |

---

## 8. Approach for RR10–RR13

**Do NOT patch the setup handlers** (ELF 0x73E4C etc.) directly — they run at INGEST time when the type-11 cursor state is being built, but the accumulated inline x is only known during REPLAY.

**Correct approach — patch the INGEST CAVE** to detect inserter codes in the EVE stream and store the English name characters directly into the tagged-cells array, just like normal characters. The replay cave will then draw them at the naturally accumulated `s6` position, seamlessly inline with surrounding type-11 dialogue text.

**Per-code strategy:**

| Code | Name | EN source | RR packet |
|------|------|-----------|-----------|
| 0x8006 | LNAME | Hardcoded "Kazuha" (type-11 codes) | RR10 |
| 0x8007 | FNAME | Hardcoded "Kyoji" (type-11 codes) | RR10 |
| 0x8019 | DNAME | sub_74360 demon lookup table | RR12 |
| 0x801B | DISTRICT | Fixed string (from ELF 0x3F6D1A JP data) | RR11 |
| 0x801C | CITY | Fixed string (from ELF 0x3F6D14 JP data) | RR11 |
| 0x8023 | NNAME | Fixed string or live string (TBD) | RR13 |

**Ingest cave patch point:** Find the branch in the RR05 ingest cave where it dispatches control codes vs. character codes. When the ingest cave receives a word with value 0x8006, instead of passing it to the legacy dispatcher, decode the English name into N glyph codes and store them into `ctx+0xA4 + row*160 + col*4`, advancing `col_counts[row]` by N.

**ALSO:** The legacy dispatcher (ELF `0x73DD0`) should be **NOP'd** for codes 0x8006/0x8007 once the ingest cave handles them, to prevent ctx+88/8C/90 from being set and triggering the legacy render phase.

---

## 9. Sub-function Reference

| ELF | VMA | Role |
|-----|-----|------|
| 0x7352C | 0x08877352C? | `sub_7352C(ctx, code, str_ptr, count)` — stores inserter state in context |
| 0x735A0 | — | `sub_735A0` — like sub_7352C but uses sub_73574 for length calc |
| 0x735E8 | — | `dialogue_glyph_cell_request(ctx, char_code, column)` — per-char ingest |
| 0x734DC | — | `sub_734DC(str_ptr, count)` — returns actual string length/pointer |
| 0x73574 | — | `sub_73574(str_ptr, count)` — similar to sub_734DC |
| 0x74360 | — | `sub_74360(demon_idx)` — demon name lookup; returns char ptr |
| 0x9EEA8 | — | `glyph_texture_decode` — JP legacy compositor (to be bypassed) |
