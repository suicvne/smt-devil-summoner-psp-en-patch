# RR06 — Negotiation-choice re-route

Date: 2026-06-18  
Scope: RR06 only, applied deterministically together with RR05 to the original
JP EBOOT. No RR07 work, ISO construction, or binary asset was added to the
repository.

## Result

`tools/patch_negotiation_reroute.py` reroutes the negotiation-choice decode
call through `glyph_draw_extended`, interpreting each source `uint16` as a
high-byte code followed by a low-byte code. A zero low byte is null padding:
it is not drawn and consumes no extra width.

```text
source SHA-256  740350f0dc9969662475633f6fceee148d98214256b762aaa7f8efd612f3ca60
output SHA-256  c815d1cf6c5474434567ed78b43d85a0ac4d9993d524ff88882a64ac9dce1a0e
output          /tmp/eboot_rr0506.bin
size            0x24B250 (unchanged)
changed bytes   227 (RR05+RR06 versus original; byte-complete manifest in JSON)
```

Machine-readable verification and the complete per-byte diff are in
`artifacts/tools/rr06_negotiation_patch/verification.json`.

## JP caller evidence and live contract

The original JP EBOOT, not a Spanish build, was disassembled. Relevant code:

```mips
AB748  jal   0x791C0
AB74C  lhu   a0,0(s2)          # delay
AB750  beq   v0,s6,AB79C
AB754  addiu s1,s1,1           # one source word / handle entry
AB758  lhu   a0,0(s2)
AB75C  jal   0x791C0
AB760  addiu s2,s2,2           # source pointer already advanced
AB764  lhu   a0,0x50(s4)       # row base x
AB768  lhu   a1,0x60(s4)       # y
AB76C  move  a2,v0             # packed uint16
AB770  addu  a0,a0,s3          # x = base x + cursor
AB774  addiu a3,zero,6
AB778  move  t0,s7             # selected/dimmed color
AB77C  addiu t1,zero,1
AB780  jal   0x9EEA8           # patched
AB784  move  t2,zero           # preserved delay slot
AB788  slti  v1,s1,0x15
AB78C  sw    v0,0(s0)          # skipped by cave return
AB790  addiu s3,s3,15          # normal one-character advance
AB794  bnez  v1,AB734
AB798  addiu s0,s0,4           # one handle entry per source word
```

Thus, at the hook:

| Register | Confirmed meaning | RR06 treatment |
|---|---|---|
| `a0` | `lhu(s4+0x50) + s3` | saved as first-character x |
| `a1` | `lhu(s4+0x60)` | saved and reloaded after the first call |
| `a2` | packed high-byte/low-byte codes | saved before the first call |
| `s0` | handle-array entry for this source word | receives `0xFFFFFFFF` |
| `s1` | source-word/handle count, already incremented | read to reproduce `slti` |
| `s2` | source pointer, already advanced by 2 | never modified |
| `s3` | row x cursor | cave adds 15 only for a nonzero low byte; original adds 15 |
| `s7` | selected/dimmed color | copied to `t0` before each draw |

All caller-saved values needed after the first `glyph_draw_extended` call are
saved or reconstructed. The original post-call code needs only `v1`, which the
cave recomputes as `slti v1,s1,0x15`. `s0`, `s1`, `s2`, `s4`, and `s7` are not
modified. `s3` is intentionally changed for the optional second character.

One input word still owns one handle-array entry. Both glyphs are direct
type-8 draws and allocate no global slot, so `0xFFFFFFFF` is stored only in
`0(s0)`. Writing a second sentinel at `4(s0)` would alias the next input word
and would write past the 21-entry row on the last word.

## Hook and relocation handling

| Region | ELF | VMA | File | Original | Patched |
|---|---:|---:|---:|---|---|
| negotiation hook | `0xAB780` | `0x088AF780` | `0xAB800` | `AA 7B 02 0C` | `3D FC 04 08` |
| hook delay | `0xAB784` | `0x088AF784` | `0xAB804` | `21 50 00 00` | unchanged |

The hook has an existing `.rel.text` `R_MIPS_26` relocation (type 4), just as
the RR05 hook does. Its replacement therefore encodes the ELF target
`0x13F0F4`; the loader supplies the runtime base. The injected cave has no
relocation records. Its two `jal` instructions and final `j` encode runtime
VMAs directly: `0x08810A9C` and `0x088AF790`.

## Cave bounds and layout

RR05 occupies file `0x13F0BC..0x13F173`. RR06 begins exactly at file
`0x13F174` (ELF `0x13F0F4`, VMA `0x089430F4`) and occupies 120 bytes through
file `0x13F1EB`. Both are inside the first executable RWE `PT_LOAD`, and the
original JP bytes across the full RR06 range are zero. The confirmed zero run
continues through file `0x140CB7`, leaving `0x1ACC` bytes after RR06.

### Full RR06 instruction listing

| ELF | Word | Instruction |
|---:|---:|---|
| `13F0F4` | `27BDFFE0` | `addiu sp,sp,-0x20` |
| `13F0F8` | `AFBF001C` | `sw ra,0x1C(sp)` |
| `13F0FC` | `AFA40000` | `sw a0,0(sp)` |
| `13F100` | `AFA50004` | `sw a1,4(sp)` |
| `13F104` | `AFA60008` | `sw a2,8(sp)` |
| `13F108` | `2408FFFF` | `addiu t0,zero,-1` |
| `13F10C` | `AE080000` | `sw t0,0(s0)` |
| `13F110` | `00063A02` | `srl a3,a2,8` |
| `13F114` | `24060005` | `addiu a2,zero,5` |
| `13F118` | `02E04021` | `move t0,s7` |
| `13F11C` | `0E2042A7` | `jal 0x08810A9C` |
| `13F120` | `00000000` | `nop` (delay) |
| `13F124` | `8FA20008` | `lw v0,8(sp)` |
| `13F128` | `304200FF` | `andi v0,v0,0xFF` |
| `13F12C` | `1040000A` | `beqz v0,0x13F158` |
| `13F130` | `AFA2000C` | `sw v0,0xC(sp)` (delay) |
| `13F134` | `8FA40000` | `lw a0,0(sp)` |
| `13F138` | `2484000F` | `addiu a0,a0,15` |
| `13F13C` | `8FA50004` | `lw a1,4(sp)` |
| `13F140` | `24060005` | `addiu a2,zero,5` |
| `13F144` | `8FA7000C` | `lw a3,0xC(sp)` |
| `13F148` | `02E04021` | `move t0,s7` |
| `13F14C` | `0E2042A7` | `jal 0x08810A9C` |
| `13F150` | `00000000` | `nop` (delay) |
| `13F154` | `2673000F` | `addiu s3,s3,15` |
| `13F158` | `2A230015` | `slti v1,s1,0x15` |
| `13F15C` | `8FBF001C` | `lw ra,0x1C(sp)` |
| `13F160` | `27BD0020` | `addiu sp,sp,0x20` |
| `13F164` | `0A22BDE4` | `j 0x088AF790` |
| `13F168` | `00000000` | `nop` (delay) |

For a nonzero low byte, total cursor advance is 30: 15 in the cave plus the
original 15 at `AB790`. For null padding, the branch skips the second draw and
the cave increment, so total advance is 15. The source pointer remains exactly
the JP caller's single `s2 += 2` per packed word.

## Verification performed

- Rebuilt RR05 and reproduced its documented SHA-256 exactly before adding RR06.
- Asserted the original JP SHA-256 and size.
- Asserted exact original bytes for both hooks, their delay slots, both skipped
  handle stores/return neighborhoods, the range guard, and both cave ranges.
- Parsed ELF section headers and relocation entries; confirmed both hooks are
  `R_MIPS_26` and the injected RR06 cave has no relocations.
- Decoded every generated J/JAL and branch target and required a marked delay
  slot after each control-transfer instruction.
- Independently disassembled the emitted hook and cave with Capstone.
- Required the RR06 cave to be zero-filled, non-overlapping with RR05, and
  wholly contained in one executable segment.
- Compared the complete source and output and asserted every changed byte lies
  in a declared hook, guard, or cave. The JSON records every changed byte and
  every contiguous changed run.
- Python bytecode compilation succeeded for both patchers.

No PPSSPP runtime test was performed in this packet. Runtime negotiation and
packed-data testing remains an RR08 integration activity after RR07 supplies
the encoded choice data; it is not claimed here.

## Reproduction

```bash
python3 JPtoEN_RealReRoute/tools/patch_negotiation_reroute.py
```

The script reads the original JP EBOOT, reapplies and verifies RR05 in memory,
then applies RR06. It never uses or edits `/tmp/eboot_rr05.bin`.
