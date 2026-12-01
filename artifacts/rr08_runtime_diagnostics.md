# RR08 — Runtime diagnostic fixture and trace points

Date: 2026-06-18  
Status: separate control profiles built and statically verified; no new runtime
tests performed

## Separate fixed-width profiles

`tools/build_rr08_diagnostic_iso.py` builds ten ISOs in
`/tmp/rr08_diagnostic_profiles`, one per profile, from the same verified
RR04–RR07 integration inputs as RR08. Every profile replaces all six exact
`>What will you do?<END>` entries: location 0 entries 25, 40, 192, 238, and
270, plus location 2 entry 182.

Every replacement is exactly 20 bytes. The tested sequence ends with `0x8000`;
repeated `0x8000` terminators fill the remaining span. Processing stops at the
first terminator, so the padding is unreachable. The `end` profile places a
null-padded `B` after its first terminator as a failure sentinel: `0x0D00` must
not reach the RR05 cave.

Static verification rebuilt every profile independently and matched SHA-256,
read back all six entries, confirmed the 20-byte width, and compared the full
ISO against the full-corpus source. Each ISO has 108 differing bytes, all
inside the six target spans. No PPSSPP test was performed.

```text
python3 JPtoEN_RealReRoute/tools/build_rr08_diagnostic_iso.py
```

| Profile | Tested words before padding | Expected RR05 fixture breakpoint words |
|---|---|---|
| `plain_ab` | `0C0D 8000` | `0x0C0D` |
| `odd_a` | `0C00 8000` | `0x0C00` |
| `newline` | `0C00 8001 0D00 8000` | `0x0C00`, `0x0D00` |
| `pause` | `0C00 8003 0D00 8000` | `0x0C00`, `0x0D00` |
| `clear` | `0C00 8002 0D00 8000` | `0x0C00`, `0x0D00` |
| `end` | `0C00 8000 0D00 8000` | `0x0C00` only; `0x0D00` is the failure sentinel |
| `last_name` | `0C00 8006 0D00 8000` | `0x0C00`, `0x0D00` |
| `first_name` | `0C00 8007 0D00 8000` | `0x0C00`, `0x0D00` |
| `demon_name` | `0C00 8019 0D00 8000` | `0x0C00`, `0x0D00` |
| `nickname` | `0C00 8023 0D00 8000` | `0x0C00`, `0x0D00` |

Name insertion may cause additional runtime-dependent printable words; the
matrix lists only fixture words whose cave hits are statically predictable.

Static machine-readable report:
[`static_verification.json`](tools/rr08_diagnostic_iso/static_verification.json)

## Preserved earlier runtime observations

The original combined-fixture record remains unchanged in
[`verification.json`](tools/rr08_diagnostic_iso/verification.json). An initial
test thought to be the fixture was disproved by the RR05 cave trace. The cave
received `0x5722` (`>W`) followed by `0x2D26` (`ha`), showing that the runtime
scene used a different identical prompt entry than the one patched by the
first build.

The non-fixture trace does establish that RR05 receives full-corpus packed
words in the intended high-byte/low-byte order. The first hit was
`a0=0x5A, a1=0xBC, a2=0x5722, t3=0, t4=0`; the second was
`a0=0x78, a1=0xBC, a2=0x2D26, t3=0, t4=2`. The tester observed the first two
characters render before the second break. This does not test control dispatch
or explain later corruption.

In the corrected six-target build, the first fixture breakpoint hit produced
visible `AB`. This confirms that packed word `0x0C0D` can pass through RR05
and the type-8 draw path correctly in this scene. The prompt disappeared as
the tester progressed with the debugger's `Next` action. After many such
actions, the separate option entries appeared with the same corruption as the
full-corpus test.

The breakpoint fires for every printable packed word, which accounts for the
repeated debugger stops while the options are processed. The options were not
part of the prompt fixture. Because odd `A`, newline, pause, clear, and name
controls follow `AB` in one combined prompt sequence, the prompt disappearance
does not isolate any one control or establish causality.

## Static findings relevant to the trace

- EVE words are stored big-endian. The JP helper at VMA `0x0887D1C0`
  byte-swaps its `uint16` argument. This confirms that the engine has an
  endian-conversion stage; it does not by itself prove which value reaches
  the RR05 cave.
- RR05 enters its cave at VMA `0x0894303C`. Its first extraction is
  `srl a3,a2,8` at `0x08943070`; its second extraction is
  `andi v0,v0,0xFF` at `0x08943084`.
- RR06 receives the return value of the byte-swap helper at its caller before
  reaching the cave. Runtime confirmation is still required for both paths.
- `glyph_draw_extended` converts integer `a0/a1` to floats, then adds the BSS
  floats at ELF `0xEC15C` and `0xEC160` at VMAs `0x08810B28` and
  `0x08810B40`. The values of those floats have not been captured.

## PPSSPP trace checklist

Use the interpreter if PPSSPP cannot break reliably in JIT code. At the first
living-room prompt:

1. Break at RR05 hook VMA `0x088776AC` and cave VMA `0x0894303C`.
2. For fixture word `0x0C0D`, record the raw EVE bytes, the pre-hook word,
   cave-entry `a2`, extracted first `a3`, and extracted second code. Expected
   values are deliberately not asserted until observed.
3. Load the separate `odd_a` profile and repeat for `0x0C00`; confirm whether the low zero takes the cave's
   null-padding branch at `0x08943088`.
4. Test only one profile per emulator run. Compare its cave hits with the table
   above. A hit for any `0x80xx` word would show that a control reached the
   printable cave; no hit is consistent with earlier dispatch but does not
   identify which handler ran.
5. At `glyph_draw_extended` VMA `0x08810A9C`, record `a0`, `a1`, `a2`, `a3`,
   and `t0` for both fixture glyphs.
6. At VMAs `0x08810B28` and `0x08810B40`, record the loaded X/Y offset floats
   and resulting `f12/f13`. The candidate relocated storage addresses are
   `0x088F015C` and `0x088F0160`; confirm them in PPSSPP rather than assuming
   the relocation.

If the first cave hit is `0x5722`, PPSSPP is still running the full-corpus ISO.
Fully stop emulation and load the selected ISO from
`/tmp/rr08_diagnostic_profiles`; its first fixture hit must match the table.

Do not change RR06's `s7` color forwarding while measuring choice advance.
The current selection-color behavior is a confirmed working path. Choice
advance remains unmeasured at runtime; 15 pixels is only the existing static
implementation.
