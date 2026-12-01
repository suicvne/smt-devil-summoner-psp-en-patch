# Spell/item selection and Goumaden layout

Candidate: `/private/tmp/test_rr_selection_goumaden_v2_20260910.iso`

SHA256: `790bd2c64b7e690c074b5787db0ea3ac959f7b781eae8624a6fc084bfac96b3d`

## Spell and skill lists

`patch_selection_lists.py` connects eight complete name loops to the existing
Analyse two-level lookup and proportional English renderer. No new spell
translations or name records are introduced. The native 208-name catalog,
reserved-ID `??` fallback, HP/MP cost data and original Japanese records remain
unchanged.

| Native parent | Name loops (ELF, end exclusive) | Context |
| --- | --- | --- |
| `0x30420` | `0x30590..0x305C8`, `0x306DC..0x30710` | Human list, dimmed/usable |
| `0x314F0` | `0x3164C..0x316A8`, `0x31828..0x31884` | Demon list, MP/HP cost branches |
| `0x39E60` | `0x39FDC..0x3A02C`, `0x3A4AC..0x3A4F8` | Field list, dimmed/usable |
| `0x3E2D0` | `0x3E428..0x3E45C`, `0x3E528..0x3E560` | Field spell list, usable/dimmed |

The generated routines occupy only those displaced loops. Original-byte,
external-entry, executable-segment and allocation-overlap checks guard the
patch. Relocations on overwritten instructions are removed; generated addresses
are already relocated VMAs. List page reads use the relocated low half of the
native state address.

The old status note identifying `0x73CF4` and `0x73E8C` as spell-list renderers
was incorrect. Both belong to dialogue item-name insertion (section 4, control
`0x8018`). That separate feature remains open.

## Battle and field item lists

The existing hooks at `0x30BE8` and `0x39610` covered **dimmed** rows. Their
usable-row counterparts, `0x30D40` and `0x39A90`, were still native. Both now
call the same inventory stubs, preserving the native white color rather than
forcing the dimmed branch's alpha. On a translated match the stub renders the
catalog name once and terminates the native eight-cell loop. On a catalog miss
it keeps the original glyph arguments and loop behavior.

All 264 catalog entries are covered in both availability branches. Counts,
help pointers, scrolling and item IDs remain native. The nine unresolved item
names and legitimately reserved records have not been invented or replaced.

## Goumaden

The main and two child panel builders are `0x7CEDC`, `0x7D5F0` and `0x7DDAC`.
They enqueue top, middle and bottom strips through `0x79BC0`. Their native
80px background was narrower than English choices. Increasing its source width
would read beyond the strip ending at texture U=512.

The panel columns now begin at x=20, 168 and 316, with 144px width and 4px gaps.
Labels start four pixels inside each column. The widest translated choice's
complete glyph span is 129px, within the 136px interior. Native row counts and
16px heights remain unchanged.

A narrowly guarded adapter at the background queue replay call `0x79D7C`
uses native scaled drawing (`0x62F4`), including its alternate-rendering-mode
branch. It recognizes only menu groups 1–3 at the new column origins with the
original texture 0x45, U=432 and width 80. It scales X by 1.8 and compensates
for the native center anchor by +32px. All UVs, height, color and layer are
preserved. Other queued backgrounds keep their original renderer.

Guide's old split 64+40px child panel now uses the same complete child panel
path. Only that obsolete branch (`0x7D778..0x7D8F8`) stores the adapter. The
third column uses the same x=316 in both Guide and ordinary submenu modes.
Text IDs, selection-color updates and native input handling are unchanged.

## Verification

The dedicated tests execute complete native lists and compare the original
and patched costs, quantities, help pointers, selection outputs and sprites.
They cover all spell IDs through every adapter, all translated item IDs in
usable and dimmed battle/field rows, untranslated item fallback, empty lists,
scrolling, demon category filtering, MP/HP branches and selected-skill returns.
The field-menu tests supply prepared list records at the producer boundary;
input polling returns no buttons while the complete list renderer runs.

Goumaden tests execute all three panel builders, including Guide, then the
native sprite queue. Final vertex tests execute the actual scale helper and
sprite generator, replacing only the draw-record allocator: each 80px UV
strip produces exactly 144px of screen geometry. Unrelated backgrounds retain
their original draw path. Spell glyph vertex checks retain the established
font's left-bearing allowance and confirm the existing name-column budget.

All **126 offline regression tests pass** (247.318 seconds). A separate
**35-test run against the final ISO bytes passes**, covering the new consumers
and the existing Compendium/Analyse screens. The full-ISO comparison allows
only the exact changed code/relocation regions and the pre-existing source
edits described below. Regdata, datapack and statusw are byte-identical to the
previous candidate. All current dialogue and imported sprite hashes match;
the same 21 accepted text-width exceptions remain.

- [Full regression log](tools/selection_goumaden_20260910/full_suite.log)
- [Final ISO CPU log](tools/selection_goumaden_20260910/iso_cpu_tests.log)
- [Preservation audit](tools/selection_goumaden_20260910/preservation.json)
- [Build report](tools/selection_goumaden_20260910/verification.json)
- [Name coverage](tools/selection_goumaden_20260910/name_coverage.md)

Native dispatch into both standard and alternate scaled-sprite paths is
checked, including identical UV and scale arguments. Final vertices are tested
in the standard mode; the alternate path's PSP runtime imports are outside
this offline harness.

The candidate also retains seven pre-existing service wording edits relative to
the previous ISO: 2x Fuse, 3x Fuse, Guide, Search, 2x Chart, 3x Chart and JP Name.
Their exact fixed slots are listed separately in the preservation audit.
Existing dialogue edits in location 1 are also retained and confined to that
location's pointer/text blocks. No translated source file was edited by this
task.

These are offline CPU/build checks. PPSSPP visual confirmation remains pending
through ordinary play. No emulator session or save data was accessed.
