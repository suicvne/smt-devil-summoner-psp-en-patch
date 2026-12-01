# RR05 — JP EBOOT Dialogue Re-Route

Date: 2026-06-18  
Scope: RR05 only. No ISO, EVE archive, negotiation path, or repository source
EBOOT was modified.

## Result

`patch_dialogue_reroute.py` deterministically patches a copy of the original
JP EBOOT to unpack each dialogue `uint16` as two type-8 glyph codes, emit them
through `glyph_draw_extended`, maintain the dialogue column counter, and put
the RR01 `0xFFFFFFFF` sentinel in each consumed handle slot. It also raises
the type-8 range guard to accept codes 1–95.

Tool: [`patch_dialogue_reroute.py`](../tools/patch_dialogue_reroute.py)  
Machine-readable verification and complete byte diff:
[`verification.json`](tools/rr05_dialogue_patch/verification.json)

```text
python3 JPtoEN_RealReRoute/tools/patch_dialogue_reroute.py
```

The tool rejects any source whose size or SHA-256 differs from the known JP
image, refuses an in-place source/output path, verifies every original patch
site, and writes only `/tmp/eboot_rr05.bin` plus the JSON report.

| Item | Size | SHA-256 |
|---|---:|---|
| Original `iso/ULJM05053_EBOOT.BIN` | 2,404,944 | `740350f0dc9969662475633f6fceee148d98214256b762aaa7f8efd612f3ca60` |
| Patched `/tmp/eboot_rr05.bin` | 2,404,944 | `9e9981709744330c42fb51b0a6ae9ce1662ddf4f88c242c9e36dcdc2ce31e704` |
| RR04 `/tmp/datapack_patched.bin` (unchanged by RR05) | 914,544 | `7927c71240987ffbeb47721c1341301861a94eb37600c5ad9bdd177e75aa2918` |

## Patched locations

| Purpose | ELF | VMA | File | Original | Patched |
|---|---:|---:|---:|---|---|
| Decode-call hook | `0x736AC` | `0x088776AC` | `0x7372C` | `AA 7B 02 0C` (`jal 0x9EEA8`) | `0F FC 04 08` (`j`, relocation target ELF `0x13F03C`) |
| Hook delay slot | `0x736B0` | `0x088776B0` | `0x73730` | `21 20 83 00` | unchanged: `addu $a0,$a0,$v1` |
| Skipped handle store | `0x736B4` | `0x088776B4` | `0x73734` | `A4 00 22 AE` | unchanged but never executed by cave return |
| Resume instruction | `0x736B8` | `0x088776B8` | `0x73738` | `01 00 03 24` | unchanged: `addiu $v1,$zero,1` |
| Type-8 guard | `0xCAA0` | `0x08810AA0` | `0xCB20` | `49 00 E2 28` | `60 00 E2 28` (`slti $v0,$a3,0x60`) |
| Cave | `0x13F03C` | `0x0894303C` | `0x13F0BC` | 184 zero bytes | instruction listing below |

The cave occupies file `0x13F0BC..0x13F173`. Independent inspection of the JP
ELF found it inside the executable first `PT_LOAD` and inside the all-zero run
`0x13EA64..0x140CB7`; 6,980 zero bytes remain after RR05. Older Spanish tools
were consulted only as historical evidence that this area had been treated as
padding. No Spanish binary, renderer logic, hook, or patch byte is an RR05
input. The tool revalidates the location against the original JP hash and JP
zero bytes on every run.

The hook replaces an existing relocation-bearing JAL, so its on-disk J target
uses the ELF address and retains that relocation site. The newly injected cave
has no relocation records; both JALs and the return J therefore encode runtime
VMAs directly. Static verification decodes these at their runtime PCs:

- Cave JALs at VMA `0x08943078` and `0x089430DC` →
  `glyph_draw_extended` VMA `0x08810A9C`.
- Cave branch at VMA `0x08943088` → `done` VMA `0x089430E4`; its delay slot
  preserves code 2 on the private stack.
- Cave return J at VMA `0x089430EC` → original VMA `0x088776B8`; its delay
  slot is `nop`.

## Register, stack, and argument contract

Live state at the replaced decode call is the corrected RR02 state:

```text
$t3 = row
$t4 = column
$s0 = context + row*4
$s1 = context + (row*30 + column)*4
context = $s0 - ($t3 << 2)
slot 1 = $s1 + 0xA4
slot 2 = $s1 + 0xA8
```

The call-site delay slot executes before entering the cave and completes
`x1 = base_x + column*x_step`. Entry arguments are `$a0=x1`, `$a1=y`, and
`$a2=packed_code`. The cave uses no spare `$s` register. It allocates a private
0x30-byte frame and consumes or saves every caller-saved value needed across a
draw call:

| Stack offset | Saved value |
|---:|---|
| `0x00` | x1 |
| `0x04` | y |
| `0x08` | packed code |
| `0x0C` | recovered raw context |
| `0x10` | row |
| `0x14` | slot-1 pointer |
| `0x18` | low-byte/code 2 when nonzero |
| `0x2C` | return address |

For each call, `$a2=5`, `$a3=glyph code`, and `$t0=-1` (white). Character 1
is `(packed_code >> 8)`. Character 2 is `packed_code & 0xFF`; zero is null
padding and skips the second draw, counter increment, and second sentinel.
For a real second character, `x2 = x1 + *(context+0x10)` and y is explicitly
reloaded because `$a1` is caller-saved.

The cave writes `0xFFFFFFFF` to slot 1 before the first draw and to slot 2
before the second draw. RR01 established that `slot_free` rejects this handle
as unsigned `>=256`, so no nonexistent dialogue sprite is freed or rendered.
The counter at `context+0x38+row*4` is a 32-bit value and is updated with
`lw/addiu/sw`, matching the original function. The cave adds one for a second
character; the original code at `0x736B8` adds the normal one, yielding +2 for
two characters and +1 for a null-padded word.

## Cave instruction listing

All bytes are little-endian.

| ELF | File | Bytes | Instruction |
|---:|---:|---|---|
| `0x13F03C` | `0x13F0BC` | `D0 FF BD 27` | `addiu $sp,$sp,-0x30` |
| `0x13F040` | `0x13F0C0` | `2C 00 BF AF` | `sw $ra,0x2C($sp)` |
| `0x13F044` | `0x13F0C4` | `00 00 A4 AF` | `sw $a0,0x00($sp)` |
| `0x13F048` | `0x13F0C8` | `04 00 A5 AF` | `sw $a1,0x04($sp)` |
| `0x13F04C` | `0x13F0CC` | `08 00 A6 AF` | `sw $a2,0x08($sp)` |
| `0x13F050` | `0x13F0D0` | `10 00 AB AF` | `sw $t3,0x10($sp)` |
| `0x13F054` | `0x13F0D4` | `80 10 0B 00` | `sll $v0,$t3,2` |
| `0x13F058` | `0x13F0D8` | `23 10 02 02` | `subu $v0,$s0,$v0` |
| `0x13F05C` | `0x13F0DC` | `0C 00 A2 AF` | `sw $v0,0x0C($sp)` |
| `0x13F060` | `0x13F0E0` | `A4 00 23 26` | `addiu $v1,$s1,0xA4` |
| `0x13F064` | `0x13F0E4` | `14 00 A3 AF` | `sw $v1,0x14($sp)` |
| `0x13F068` | `0x13F0E8` | `FF FF 08 24` | `addiu $t0,$zero,-1` |
| `0x13F06C` | `0x13F0EC` | `00 00 68 AC` | `sw $t0,0($v1)` |
| `0x13F070` | `0x13F0F0` | `02 3A 06 00` | `srl $a3,$a2,8` |
| `0x13F074` | `0x13F0F4` | `05 00 06 24` | `addiu $a2,$zero,5` |
| `0x13F078` | `0x13F0F8` | `A7 42 20 0E` | `jal 0x08810A9C` |
| `0x13F07C` | `0x13F0FC` | `00 00 00 00` | `nop` (delay) |
| `0x13F080` | `0x13F100` | `08 00 A2 8F` | `lw $v0,0x08($sp)` |
| `0x13F084` | `0x13F104` | `FF 00 42 30` | `andi $v0,$v0,0xFF` |
| `0x13F088` | `0x13F108` | `16 00 40 10` | `beqz $v0,0x13F0E4` |
| `0x13F08C` | `0x13F10C` | `18 00 A2 AF` | `sw $v0,0x18($sp)` (delay) |
| `0x13F090` | `0x13F110` | `10 00 A3 8F` | `lw $v1,0x10($sp)` |
| `0x13F094` | `0x13F114` | `80 18 03 00` | `sll $v1,$v1,2` |
| `0x13F098` | `0x13F118` | `0C 00 A2 8F` | `lw $v0,0x0C($sp)` |
| `0x13F09C` | `0x13F11C` | `21 18 62 00` | `addu $v1,$v1,$v0` |
| `0x13F0A0` | `0x13F120` | `38 00 62 8C` | `lw $v0,0x38($v1)` |
| `0x13F0A4` | `0x13F124` | `01 00 42 24` | `addiu $v0,$v0,1` |
| `0x13F0A8` | `0x13F128` | `38 00 62 AC` | `sw $v0,0x38($v1)` |
| `0x13F0AC` | `0x13F12C` | `14 00 A3 8F` | `lw $v1,0x14($sp)` |
| `0x13F0B0` | `0x13F130` | `04 00 63 24` | `addiu $v1,$v1,4` |
| `0x13F0B4` | `0x13F134` | `FF FF 08 24` | `addiu $t0,$zero,-1` |
| `0x13F0B8` | `0x13F138` | `00 00 68 AC` | `sw $t0,0($v1)` |
| `0x13F0BC` | `0x13F13C` | `00 00 A4 8F` | `lw $a0,0x00($sp)` |
| `0x13F0C0` | `0x13F140` | `0C 00 A3 8F` | `lw $v1,0x0C($sp)` |
| `0x13F0C4` | `0x13F144` | `10 00 63 8C` | `lw $v1,0x10($v1)` |
| `0x13F0C8` | `0x13F148` | `21 20 83 00` | `addu $a0,$a0,$v1` |
| `0x13F0CC` | `0x13F14C` | `04 00 A5 8F` | `lw $a1,0x04($sp)` |
| `0x13F0D0` | `0x13F150` | `05 00 06 24` | `addiu $a2,$zero,5` |
| `0x13F0D4` | `0x13F154` | `18 00 A7 8F` | `lw $a3,0x18($sp)` |
| `0x13F0D8` | `0x13F158` | `FF FF 08 24` | `addiu $t0,$zero,-1` |
| `0x13F0DC` | `0x13F15C` | `A7 42 20 0E` | `jal 0x08810A9C` |
| `0x13F0E0` | `0x13F160` | `00 00 00 00` | `nop` (delay) |
| `0x13F0E4` | `0x13F164` | `2C 00 BF 8F` | `lw $ra,0x2C($sp)` |
| `0x13F0E8` | `0x13F168` | `30 00 BD 27` | `addiu $sp,$sp,0x30` |
| `0x13F0EC` | `0x13F16C` | `AE DD 21 0A` | `j 0x088776B8` |
| `0x13F0F0` | `0x13F170` | `00 00 00 00` | `nop` (delay) |

## Verification

The patch tool and an independent Capstone pass verified:

- source identity, source size, output size, and deterministic repeat output;
- cave containment in an executable `PT_LOAD` and all-zero source cave bytes;
- exact JP original bytes at the hook, delay slot, skipped store, resume point,
  and range guard;
- both cave JAL targets, the branch target, return target, and every associated
  delay slot at runtime addresses;
- stack balance and return-address restoration on one- and two-character paths;
- all changes are confined to the three declared patch regions;
- all bytes outside those regions are byte-identical;
- actual diff is 138 changed bytes, enumerated individually with decimal file
  offset, old byte, and new byte in `verification.json` under `changed_bytes`.

Runtime PPSSPP rendering was not claimed or performed: booting this standalone
EBOOT with its game resources would require constructing or modifying a game
image/directory, while RR05 explicitly forbids building or patching an ISO.
The output is ready for the later RR08 integration/runtime test. RR06 and RR07
were not started.
