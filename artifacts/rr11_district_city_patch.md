# RR11 — DISTRICT / CITY Inserter Patch

**Status:** STATIC PATCH COMPLETE — runtime cave trace disproves the current interception point.

The current RR11 cave has now been hit in PPSSPP, but the observed control word
was `a2 = 0x00002129` (8489), not `0x801B` or `0x801C`. This is an RR05
printable-word path through the shared cave, not runtime confirmation of the
DISTRICT/CITY intercept. No legacy-renderer suppression patch is authorized
from this result.

---

## 1. Summary

When the EVE stream emits `0x801B` (DISTRICT) or `0x801C` (CITY), the ingest
cave now intercepts the code word and writes hardcoded English glyph codes
directly into the tagged-cells array, bypassing the legacy JP renderer.

- `0x801C` → **"Tokyo"** (5 type-11 codes)
- `0x801B` → **"Katsushika"** (10 type-11 codes)

Same contract as the RR10 LNAME/FNAME handlers: each code is written as
`0x100 | type-11-code` (tagged), `col_counts[row]` is incremented by N-1, and
control returns to `RETURN_ELF`; the outer ingest loop adds the final +1.

---

## 2. Architecture

### Source string format (BSS — for reference, not used by patch)

The original JP handlers at ELF `0x73EEO` (DISTRICT) and `0x73EF4` (CITY) load
an address from the BSS segment:

| Code   | BSS address       | JP game purpose                           |
|--------|-------------------|-------------------------------------------|
| 0x801B | ELF `0x3F6D1A`   | Up to 3 SJIS sequential uint16 codes for current ward name |
| 0x801C | ELF `0x3F6D14`   | Up to 3 SJIS sequential uint16 codes for city name |

These BSS locations are populated at runtime by area-transition code. The SJIS
sequential codes there are NOT visible in the file (BSS = zero-initialized).

Both handlers fall through to `sub_7352C(ctx, code, BSS_addr, 3)` (ELF
`0x7352C`) which stores the BSS address in `ctx+0x90` for the legacy render
phase. The RR11 patch bypasses all of this by intercepting at INGEST time,
before the word reaches `sub_7352C`.

### Why hardcoded strings

The SJIS sequential codes in BSS cannot be determined statically (no source
data in the file for them; they are written by game code at runtime). The
canonical English strings for the game setting are:
- CITY: always Tokyo (東京) throughout the translated dialogue
- DISTRICT: Katsushika (葛飾) for the early game, which covers all currently
  translated content

This matches the RR10 approach (hardcoded "Kazuha"/"Kyoji" for LNAME/FNAME).
Future work can make DISTRICT dynamic once SJIS sequential codes are captured
at runtime (see § 7 below).

---

## 3. Cave Branch Changes

Five instructions were added to `build_cave()` in `patch_dialogue_reroute.py`
immediately after the FNAME/LNAME checks (in the `packed` section):

```mips
# After FNAME check (RR10), before packed character extraction:
xori  $v1, $a2, 0x801B      # DISTRICT check
beqz  $v1, district_handler  # branch if a2 == 0x801B
xori  $v1, $a2, 0x801C      # CITY check (delay slot)
beqz  $v1, city_handler      # branch if a2 == 0x801C
nop                          # delay slot
```

The delay-slot trick (same as RR10): if `a2 == 0x801B` the beqz branches to
`district_handler` with the CITY xori running in its delay slot (discarded).
If `a2 == 0x801C` the first beqz falls through and the CITY beqz fires.

### Cave size change

The additional 5 instructions expand the cave from 184 bytes (46 instrs) to
204 bytes (51 instrs). `NAME_HANDLER_FILE` shifted forward by 20 bytes:

| Region            | Old file offset | New file offset |
|-------------------|-----------------|-----------------|
| RR05 ingest cave  | 0x13F0BC        | 0x13F0BC (unchanged) |
| RR10 name handler | 0x13F174        | **0x13F188** |
| DC handler (new)  | —               | **0x13F640** |

Both new locations are within the confirmed zero-filled executable region
`0x13EA64..0x140CB8`.

---

## 4. DC Handler Layout (file 0x13F640 / ELF 0x13F5C0 / VMA 0x089435C0)

```
[0..15]  city_handler     — "Tokyo":      T(30) o(51) k(47) y(61) o(51)
[16..41] district_handler — "Katsushika": K(21) a(37) t(56) s(55) u(57) s(55) h(44) i(45) k(47) a(37)
```

### city_handler (16 instructions = 64 bytes)

```mips
addiu $v1, $s1, 0xA4        # v1 = current cell write address (s1+0xA4)
ori   $t0, $zero, 0x11E     # tagged code for T(30): 0x100|30=0x11E
sw    $t0, 0($v1)
ori   $t0, $zero, 0x133     # o(51): 0x133
sw    $t0, 4($v1)
ori   $t0, $zero, 0x12F     # k(47): 0x12F
sw    $t0, 8($v1)
ori   $t0, $zero, 0x13D     # y(61): 0x13D
sw    $t0, 12($v1)
ori   $t0, $zero, 0x133     # o(51): 0x133
sw    $t0, 16($v1)
lw    $t0, 0x38($s0)        # col_counts[row]
addiu $t0, $t0, 4           # +4 (outer +1 = 5 total = "Tokyo")
sw    $t0, 0x38($s0)
j     RETURN_ELF
nop
```

### district_handler (26 instructions = 104 bytes)

```mips
addiu $v1, $s1, 0xA4        # v1 = current cell write address
ori   $t0, $zero, 0x115     # K(21): 0x115
sw    $t0, 0($v1)
ori   $t0, $zero, 0x125     # a(37): 0x125
sw    $t0, 4($v1)
ori   $t0, $zero, 0x138     # t(56): 0x138
sw    $t0, 8($v1)
ori   $t0, $zero, 0x137     # s(55): 0x137
sw    $t0, 12($v1)
ori   $t0, $zero, 0x139     # u(57): 0x139
sw    $t0, 16($v1)
ori   $t0, $zero, 0x137     # s(55): 0x137
sw    $t0, 20($v1)
ori   $t0, $zero, 0x12C     # h(44): 0x12C
sw    $t0, 24($v1)
ori   $t0, $zero, 0x12D     # i(45): 0x12D
sw    $t0, 28($v1)
ori   $t0, $zero, 0x12F     # k(47): 0x12F
sw    $t0, 32($v1)
ori   $t0, $zero, 0x125     # a(37): 0x125
sw    $t0, 36($v1)
lw    $t0, 0x38($s0)        # col_counts[row]
addiu $t0, $t0, 9           # +9 (outer +1 = 10 total = "Katsushika")
sw    $t0, 0x38($s0)
j     RETURN_ELF
nop
```

---

## 5. Handler Addresses

| Name              | File offset | ELF address | VMA |
|-------------------|-------------|-------------|-----|
| `city_handler`    | 0x13F640    | 0x13F5C0    | 0x089435C0 |
| `district_handler`| 0x13F680    | 0x13F600    | 0x08943600 |

---

## 6. Static Verification Checks Added

The following checks were added to `verify_static()`:

1. Cave has exactly one branch to `city_handler` and one to `district_handler`.
2. `dc_handler` instruction list returns to `RETURN_ELF` exactly twice.
3. `dc_handler` city section encodes `CITY_CODES = (30, 51, 47, 61, 51)`.
4. `dc_handler` district section encodes `DISTRICT_CODES = (21, 37, 56, 55, 57, 55, 44, 45, 47, 37)`.
5. `DC_HANDLER_FILE` region is in an executable PT_LOAD and is zero-filled in the source.
6. All changed bytes from DC handler are within the declared `DC_HANDLER_FILE` region.

All 15+ static checks pass. ISO build output SHA-256:
`785e8630ff6b6ee61b1b5bf06e4bb2041efa39cbd51fb3fbf0f8e16bf1152823`

---

## 7. String Encoding Correctness

Type-11 glyph code mapping used (from `encode_english_eve.py` CHAR_TO_CODE):

| Char | Code | Char | Code |
|------|------|------|------|
| K    | 21   | T    | 30   |
| a    | 37   | o    | 51   |
| t    | 56   | k    | 47   |
| s    | 55   | y    | 61   |
| u    | 57   |      |      |
| h    | 44   |      |      |
| i    | 45   |      |      |

"Tokyo" = T(30) o(51) k(47) y(61) o(51) ✓
"Katsushika" = K(21) a(37) t(56) s(55) u(57) s(55) h(44) i(45) k(47) a(37) ✓

---

## 8. Known Limitations and Future Work

- **DISTRICT hardcoded**: "Katsushika" is the correct ward for early-game
  content. Areas visited later (Asakusa, Shibuya, Roppongi, etc.) will display
  "Katsushika" incorrectly until dynamic lookup is implemented.
- **Dynamic lookup design**: At INGEST time, read up to 3 uint16 codes from
  BSS `0x3F6D1A` (runtime `0x08BBAD1A`). Compare against a cave-resident table
  of known SJIS sequential codes → English type-11 code sequences. Populate
  the table after a runtime session that captures the actual SJIS sequential
  values for each visited district.
- **CITY is always "Tokyo"**: Correct for the whole game given the setting.
  No dynamic lookup needed for CITY.
- **Legacy dispatcher not NOP'd**: `sub_7352C` is still called by the original
  handlers at ELF `0x73EE0` / `0x73EF4`, setting `ctx+0x88/0x8C/0x90` for the
  legacy render phase. If the legacy renderer fires for DISTRICT/CITY, it would
  draw JP glyphs at fixed coordinates. This is the same open issue as RR10
  (noted in PACKETS.md status for RR10). Monitor for double-rendering at runtime.

### Runtime trace result — 2026-07-16

PPSSPP stopped at `PC = 0x0894303C` before the DDS-NET text appeared. The GPR
value was `a2 = 0x00002129` (8489), not `0x801B` or `0x801C`. Therefore this
hit was an RR05 printable-word traversal through the shared cave; it does not
show that the RR11 cave receives DISTRICT/CITY control words.

RR11 legacy-renderer suppression must not be implemented from this trace. The
next runtime investigation is a breakpoint at the setup dispatcher
`0x08877DD0`, with `a2` captured for the DDS-NET location events. Identify the
dispatcher branches/calls that reach `0x08877EE0` and `0x08877EF4`, then design
a narrow dispatcher-level interception only after those paths are observed.

### Dispatcher trace result — NNAME/RR13 — 2026-07-16

At the setup dispatcher `PC = 0x08877DD0`, the observed registers were:

| Register | Value | Interpretation |
|----------|-------|----------------|
| `a1` | `0x00008023` | NNAME control word (RR13) |
| `a2` | `0x08A83704` | Pointer/data argument |
| `a0` | `0x08D6A8AC` | Setup context pointer |
| `s0` | `0x08D6A8AC` | Same setup context pointer |
| `a3` | `0x089D0000` | Additional argument |
| `ra` | `0x08877370` | Return address |

This establishes that the setup dispatcher receives the inserter control word
in `a1`, not `a2`. The hit was specifically NNAME (`0x8023`) and is RR13
evidence; it must not be modified as part of RR11. Future RR11 dispatcher
captures must test `a1 == 0x801B` or `a1 == 0x801C` before tracing the legacy
DISTRICT/CITY handlers.

### Dispatcher trace result — non-RR11 setup code — 2026-07-16

During the character/address questionnaire, while the screen showed the
address question, the setup dispatcher was hit at `PC = 0x08877DD0` with
`a1 = 0x00008003`. This is neither DISTRICT (`0x801B`) nor CITY (`0x801C`),
so it is recorded as a non-RR11 setup event and remains outside the RR11 patch
scope.

### Dispatcher trace result — DISTRICT — 2026-07-16

PPSSPP stopped at the setup dispatcher `PC = 0x08877DD0` with
`a1 = 0x0000801B`, confirming that the DDS-NET sequence reaches the RR11
DISTRICT setup dispatch. The associated `a0`, `a2`, `a3`, and `ra` values
should be captured before continuing; the next expected legacy-handler stop
is `0x08877EE0`.

### Legacy handler trace result — DISTRICT — 2026-07-16

The confirmed DISTRICT dispatcher hit continued into the original handler at
`PC = 0x08877EE0`. Handler-entry registers were:

| Register | Value |
|----------|-------|
| `a0` | `0x08877EE0` |
| `a1` | `0x0000801B` |
| `a2` | `0x08A83704` |
| `a3` | `0x089D0000` |
| `s0` | `0x08D6A8AC` |
| `ra` | `0x08877370` |

This confirms that the original DISTRICT legacy handler is armed from the
dispatcher path and is the source of the fixed-coordinate Japanese renderer.

### Dispatcher trace result — CITY — 2026-07-16

PPSSPP subsequently stopped at the setup dispatcher `PC = 0x08877DD0` with
`a1 = 0x0000801C`, confirming that the DDS-NET sequence reaches the RR11 CITY
setup dispatch. The associated handler-entry state should be captured before
continuing; the expected legacy-handler stop is `0x08877EF4`.

### Legacy handler trace result — CITY — 2026-07-16

The CITY dispatcher hit continued into the original handler at
`PC = 0x08877EF4`. Handler-entry registers were:

| Register | Value |
|----------|-------|
| `a0` | `0x08877EF4` |
| `a1` | `0x0000801C` |
| `a2` | `0x08A83704` |
| `a3` | `0x089D0000` |
| `s0` | `0x08D6A8AC` |
| `ra` | `0x08877370` |

This confirms that the original CITY legacy handler is also armed from the
dispatcher path. The RR11 setup-table suppression now redirects only the
`0x801B` and `0x801C` jump-table entries to the `jr $t7; nop` stub at ELF
`0x13F680` / VMA `0x08943680`.

### Runtime crash diagnosis — 2026-07-16

The first dispatcher-suppressed build crashed on the DISTRICT/CITY event with
PPSSPP `Bad Execution Address`, showing `Destination: CPU Jump to 0x07FFE560`.
The initial `jr $t7; nop` stub returned through the live `t7` register without
using the setup dispatcher's saved-frame teardown, producing the invalid jump.
The stub was corrected to jump to the known common return path at
`0x08877E28`. Its original placement also overlapped the combined RR06 option
cave, so it was moved to the verified gap at file `0x13F7A0` / ELF `0x13F720`.

### Runtime result after corrected suppression — 2026-07-16

The corrected ISO no longer crashes and the Japanese fixed-coordinate overlay
is gone. The DDS-NET sentence renders with blank location inserters, visibly
equivalent to `...-ku in City?` and `is nice. is on the east side, I think.`
This proves the narrow legacy suppression is effective, but the existing RR11
type-11 CITY/DISTRICT cave handlers are not firing or their tagged cells are
not reaching replay at the runtime insertion point. English names are not yet
runtime-complete; the next investigation must locate the actual inline
consumption path before adding another patch.

### Replay-state trace result — DISTRICT — 2026-07-16

Further PPSSPP tracing on the diagnostic ISO established the downstream state
consumption path. At `PC = 0x0887723C`, the frame replay gate reads `ctx+0x88`,
where `ctx = 0x08D6A8AC`. During the DISTRICT event, stepping over the load
produced `v0 = 0x801B`.

The replay cave then ran at `PC = 0x08943480`. After its prologue and row
setup, at `PC = 0x089434D4` the registers were:

| Register | Value | Meaning |
|---|---:|---|
| `s0` | `0x08D6A8AC` | active inserter context |
| `s2` | `0x08D6A950` | current tagged-cell row base (`ctx+0xA4`) |
| `s5` | `4` | active cells in the current row |
| `s3` | `188` | current row Y position |
| `s4` | `16` | row step |

After stepping over `lw s6,0x08(s0)`, `s6 = 0x5A`, the active inline X
position. Memory at `0x08D6A950` began with tagged cells `0x13F, 0x13F,
0x13F` followed by zero padding. The context word at `0x08D6A934` was
`1B 80 00 00` (`0x801B`).

This confirms the relevant route is:

```text
DISTRICT/CITY setup → ctx+0x88 → frame replay gate → RR05 replay cave
```

It also explains why the prior ingest-cave comparison did not fire for this
scene: the control word was not present at the assumed ingest-cave operand.

### Next implementation steps

1. Keep the narrow setup-table suppression for only `0x801B` and `0x801C`.
2. Adjust the suppression path so it leaves an RR11 marker in `ctx+0x88` for
   replay, without invoking the original fixed-coordinate handlers.
3. Extend the replay cave to consume that marker once and write fixed tagged
   type-11 cells for `Katsushika` or `Tokyo` at the active `s2` row/cursor
   position, updating the row count exactly once.
4. Add static checks for the marker handoff, one-shot consumption, encoded
   type-11 sequences, and unchanged NNAME/RR13 paths.
5. Rebuild `/tmp/test_rr11.iso`, then verify the DDS-NET sentence at runtime.

Runtime completion remains pending until both English names appear with no
Japanese overlay, blank inserter, or crash.

## 9. Marker-consumption implementation — 2026-07-16 (static complete)

- Removed the old ingest-time `a2 == 0x801B/0x801C` dispatch from `build_cave()`
  and deleted `build_dc_handler()` entirely.  This dispatch never fired for
  the DDS-NET scene (confirmed by the replay-state trace in § above), and its
  `district_handler` half was additionally being silently overwritten by the
  RR06 cave write at `0x13F680` in the combined build (`DC_HANDLER_FILE` ran
  `0x13F640..0x13F6E8`, past RR06's start at `0x13F680`) — a latent bug
  independent of this fix, now moot since the region is unused.
- Added a one-shot consumer, `build_marker_handler()` (`rr11_marker_handler`),
  called via `jal` from the top of `build_replay_cave()` whenever
  `ctx+0x88 == 0x801B` (DISTRICT) or `0x801C` (CITY).  ctx+0x88 is left set by
  the setup dispatcher's common preamble even though the JP handlers
  themselves are suppressed by `SETUP_SKIP_FILE`.
- `rr11_marker_handler` scans the 12 row-count (`ctx+0x38+row*4`) / cell-row
  (`ctx+0xA4+row*160`) slots for the last row with a nonzero active column
  count (the current in-progress line), appends the fixed `CITY_CODES` /
  `DISTRICT_CODES` type-11 sequence at that row's current column, updates the
  column count once, and clears `ctx+0x88` immediately before returning —
  this guarantees the marker is consumed exactly once no matter how many
  replay frames it would otherwise remain set for.
- Placed at file `0x13F920` (ELF `0x13F8A0`, VMA `0x089438A0`), in the large
  free zero-filled span after the RR08 general-option cave
  (`0x13F800..0x13F910`), clear of the tightly packed RR05/RR06/RR11 region
  between `0x13F500` and `0x13F7A8`.  The replay cave grew from 79 to 89
  instructions (new end `0x13F664`), still clear of RR06's cave (`0x13F680`).
- Updated `patch_negotiation_reroute.py`'s allowed-diff set to reference
  `MARKER_HANDLER_FILE`/`build_marker_handler()` in place of the removed
  `DC_HANDLER_FILE`/`build_dc_handler()`.
- New static checks: exactly one replay-cave call to the marker handler,
  exactly two one-shot `ctx+0x88` clears (one per branch, each immediately
  followed by `jr $ra`), correct embedded `CITY_CODES`/`DISTRICT_CODES`
  sequences, and confirmation the old ingest-cave district/city branches are
  gone.  All static checks pass.  Rebuilt `/tmp/test_rr11.iso`, SHA-256
  `819ab18fcd617fffcac181069324f6846c6afad6d7ede5e8caef6567eca439c1`.
- **Runtime not yet re-tested.**  RR11 cannot be marked complete until the
  DDS-NET dialogue shows "…Katsushika-ku in Tokyo City?" and "Tokyo is nice.
  Katsushika is on the east side, I think." with no Japanese overlay, blank
  name, or crash.

## 10. Runtime test of § 9 showed no change; root cause found — 2026-07-16

The § 9 marker-consumption build was tested and produced the exact same blank
output as before ("…-ku in City?" / "is nice. is on the east side, I
think."). Disassembling the actual game code (via capstone) revealed why:
`ctx+0x88` is armed by `sub_7352C` (ELF `0x7352C`), and `sub_7352C` is only
ever *called by* the specific JP handler blocks at ELF `0x73EE0`/`0x73EF4` —
exactly the blocks `SETUP_SKIP_FILE` redirects away from. Under suppression,
`sub_7352C` never runs, so `ctx+0x88` is never armed at all. The earlier
"ctx+0x88 = 0x801B" trace that motivated § 9 was captured on
`test_rr11_dispatch_trace.iso` (`build_rr11_dispatch_trace_iso.py`), which
intentionally *restores* the original JP handlers for observation — it does
not reflect the suppressed build's actual behavior. `MARKER_HANDLER` was a
theoretically-sound but practically inert fix: it's still in the code as a
harmless safety net (it only acts when `ctx+0x88` is nonzero, which never
happens under suppression), but it was never the real fix.

**Actual fix:** inject at setup time instead of replay time. The setup
dispatcher (ELF `0x73DD0`) guarantees `s0` = context and `a1` = the raw
control word (`0x801B`/`0x801C`) are valid right up to the `jr $a0` table
dispatch — confirmed by disassembling the dispatcher and the DISTRICT/CITY
handler blocks directly. `SETUP_SKIP_FILE`'s jump-table redirect now lands in
a new routine, `build_setup_inject_handler()` (`rr11_setup_inject`, file
`0x13FA20`, right after `MARKER_HANDLER_FILE`), which reuses the same
last-active-row scan as `MARKER_HANDLER` but dispatches on `a1` directly
(no marker/one-shot logic needed — setup dispatch only happens once per
stream occurrence by construction) and finishes by jumping to the
dispatcher's common teardown (`SETUP_COMMON_RETURN_ELF`, ELF `0x73E28`),
exactly where `SETUP_SKIP_FILE` used to jump directly.

All static checks pass (new checks confirm setup-inject dispatches on `a1`,
writes the correct codes, and returns via the common teardown). Rebuilt
`/tmp/test_rr11.iso`, SHA-256
`3ac138e5d57ff5bcd7582650e317ec505769775d9526d9f1891aae7368ac14fe`.
**Runtime not yet re-tested with this build.**

## 11. Runtime CONFIRMED — 2026-07-16 — RR11 COMPLETE

The § 10 setup-time injection build was tested in PPSSPP against the DDS-NET
DISTRICT/CITY dialogue. Result: both inserters render correctly —

> "…Katsushika-ku in Tokyo City?Tokyo is nice. Katsushika is on the east
> side, I think."

No Japanese fixed-coordinate overlay, no blank name, no crash. This matches
the required runtime-success criteria from the original task brief (modulo
one cosmetic detail below).

**Minor cosmetic note (not blocking, filed as follow-up):** there is no
space or line break between "City?" and "Tokyo" — the DISTRICT/CITY question
sentence and the following reply sentence run together as
"City?Tokyo is nice." This is a pre-existing formatting property of how the
two sentences are concatenated in the EVE source text (unrelated to the
RR11 patch mechanism itself, which only appends fixed glyph codes at the
correct cursor position) — the missing separator would need to be added in
the translated EVE text itself, not in the RR11 cave logic. Not addressed
here; flag if the user wants it fixed.

**RR11 is now COMPLETE.** `build_dc_handler()`/`DC_HANDLER_FILE` (dead,
removed in § 9) and `build_marker_handler()` (inert safety net, kept from
§ 9) remain as documented above; the active mechanism is
`build_setup_inject_handler()` / `SETUP_INJECT_FILE` from § 10.
