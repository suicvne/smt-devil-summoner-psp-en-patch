# Menu/UI integration candidate — 2026-09-08

The combined build adds 157 English strings to the native menu rendering path:
fusion and transformation prompts, Compendium registration, equipment labels
and resistances, status names, 16 bar drinks and their descriptions, shop/MAG
help, recovery services, and party-selection prompts. It retains all 113 fixed
messages and the existing 21 translated event locations.

ISO: `/private/tmp/test_rr_menu_ui.iso`

SHA-256: `7b9308fe870091d464dde28f897f1977420237915a87c1fb9f458ad39f6b0c14`

Implementation and CPU execution checks pass. PPSSPP visuals are pending.

## Source recovery and renderer evidence

The old Section 1 in `translated/eboot_menu_region_EN.txt` contains 132 scanner
candidates, including fragments and binary tables. It is historical reference,
not a patchable manifest. The new source is `translated/eboot_menu_ui_EN.json`.
Each record includes its exact original bytes, boundaries, Japanese, English,
and line-width budget. It recovers short labels omitted by the old scanner.

Native wrapper ELF `0x9F7B0` calls `0x9F67C` with a 15-pixel line step. Examples:

| Caller ELF | Source file offset / layout | Use |
| --- | --- | --- |
| `0x7EAEC` | `0x1C13D8` | First fusion demon |
| `0x836B8` | selected prompt pointer | Summoning failure |
| `0x874E4` | `0x1C1978` | Equipment type label |
| `0x939B0` | `0x1C3D3C + selection*32` | Bar menu help |
| `0x9431C` | `0x1C3DBC` | Whose status to view |
| `0x988EC` | `0x1C2BFC + drink*28` | Drink names; price at record+20 |
| `0x98990` | `0x1C2EFC + drink*128` | Drink descriptions |

The renderer establishes the controls directly:

- `FFF2` and `8000`: end the current prompt.
- `FFF3` and `8001`: reset X and advance Y by the caller's line step.
- `FFD5`: native MAG formatter at `0x9F508`.
- `FFD2`: native demon-name inserter at `0x9F5CC`.

Thus the old claim that FFF2 only separates subrecords within a NUL-terminated
string was wrong. For example, `0x1C1400` is the final question mark of the
second-demon prompt; the third-demon prompt starts at `0x1C1404`.

The original menu calls `0x9EEA8` to allocate persistent 36-byte glyph queue
records; `0x9F300` replays them. Calling an immediate draw routine only during
setup would lose that lifecycle.

## Patch design

`tools/patch_eboot_menu_region.py` intercepts `0x9F67C`. It maps only known
starting pointers to a separate compact Latin string pool. Unknown pointers,
including NULL, execute the displaced native prologue and original renderer.
Original menu strings and all their references remain byte-identical, so
other consumers retain their original inputs.

English letters enter the same bounded native queue with mode `0x5252`.
This skips the legacy glyph-cache upload. The `0x9F358` replay hook recognizes
that mode, uses the existing Latin geometry wrapper, and preserves each
record's position, layer, and color. Native modes 0/1 retain their original
branches. Spaces advance without allocating glyphs. Clearing and queue-full
behavior remain native.

English names reuse RR12's 320-row table, reading the menu's own demon ID at
`0x08D85640`. Invalid/reserved/dynamic IDs retain the existing `??` fallback.
MAG still executes the original formatter, including its 15-pixel spacing.
Layout checks reserve eight digits and the longest current English name.
Native line counts and dynamic-token counts are preserved.

| Allocation | File offset | Size |
| --- | --- | --- |
| Original-to-English pointer map | `0x13EA80` | 1,256 |
| Deduplicated English string pool | `0x171C00` | 3,065 |
| Lookup and English setup | `0x140200` | 484 |
| Queue replay dispatch | `0x140A00` | 116 |
| Setup hook | `0x09F6FC` | 8 |
| Replay hook | `0x09F3D8` | 8 |

All allocations occupy verified original zero bytes within the executable
PT_LOAD. The patch rejects occupied regions, dependency mismatches, unexpected
hook bytes, loader writes into its regions, and relocated native data pointers
into its allocations. Newly written pointers use the project's established
module load base, `0x08804000`.

## RR12 relocation correction

This work uncovered an error in the earlier RR12 candidate. Its original
DNAME load at ELF `0x73EB8/0x73EC0` has relocation types `0x10005/0x10006`:
the target is PT_LOAD **1**, whose ELF base is `0x17A5C0`.

The actual ID address is:

```
0x08804000 + 0x17A5C0 + 0x3F62DC = 0x08D7489C
```

RR12 formerly read `0x08BFA2DC`, omitting that segment base. Three bytes in
its address-loading instructions are corrected. Its earlier raw-address
Unicorn test could not catch this because it bypassed PSP relocations. Tests
now execute relocated native code and independently check both name-ID loads.
The original regdata section-6 pointer global is `0x08C76B14`.

## Verification

- Six menu tests: all 157 strings; 322 demon-ID cases; ten MAG boundary cases;
  original behavior for unknown/interior/NULL pointers; queue clearing and
  full capacity; actual queue traversal with intercepted GPU calls; native
  modes 0/1; relocated ID loads; invalid-catalog and occupied-region rejection.
- Four RR12 tests pass, now using relocated original accessor/resolver code.
- Five fixed-message tests pass for all 113 records.
- The final ISO differs from the preceding fixed-message ISO by **4,592 bytes**,
  confined to the six menu regions plus the three RR12 address bytes. Every
  byte outside EBOOT is identical to that preceding build.
- Build verification also checks all three patched ISO extents against their
  generated outputs, all 21 event locations, and full fixed-message coverage.

Reports: `artifacts/tools/menu_ui/verification.json` and
`artifacts/tools/menu_ui/validation_summary.json`.

Build:

```sh
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py \
  --output /tmp/test_rr_menu_ui.iso --work-dir /tmp/rr_menu_ui_build \
  --report JPtoEN_RealReRoute/artifacts/tools/menu_ui/verification.json
```

Tests require a Python environment with Unicorn:

```sh
python3 JPtoEN_RealReRoute/tools/test_menu_ui.py
python3 JPtoEN_RealReRoute/tools/test_rr12_dname.py
python3 JPtoEN_RealReRoute/tools/test_fixed_messages.py
```

## Gameplay handoff and next work

Per the user's preference, visual checks belong in ordinary combined gameplay.
Use a fresh boot and an in-game save; a save-state can retain older patched
code. When naturally visiting fusion, equipment, shops, recovery services, or
a bar, check text fit, selection colors, names/MAG insertion, and clearing on
exit. Check DNAME opportunistically during ordinary negotiations. No separate
negotiation-grinding session is required.

This does not translate every menu in the game. Sprite-based menu labels,
name-entry UI, and consumers outside `0x9F67C` remain separate work. The next
offline batch is FW-03: extract and catalog readable text baked into sprite
sheets so the remaining visible Japanese can be targeted precisely.
