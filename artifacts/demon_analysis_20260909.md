# Demon analysis translation — 2026-09-09

Candidate: `/private/tmp/test_rr_demon_analysis_v2_20260909.iso`

SHA-256: `e7921e7975f28649fd80dd1ca0a5d9908e68f411da8162c521dd6fe2d86daa52`

Built with the required `tools/build_rr08_test_iso.py`, with the previous
map-confirmation candidate as the exact 21-exception pixel-width baseline.
No live debugger, emulator process, state, or settings were accessed.

## Actual sources and consumers

Addresses below are original ELF offsets unless explicitly labeled file offsets.
Source disassembly is saved in `tools/demon_analysis_20260909/native_consumers.txt`.
The executable load base is `0x08804000`; original ELF-to-file bias is `0x80`.

| Text | Source | Patched consumers |
| --- | --- | --- |
| Demon names | regdata section 6, `0x1D610`, 319 eight-byte names; resolver `0x74360` | Selection `0x33E44`; analysis headers `0x34DBC/0x35178`; party headers `0x2CE4C/0x2D3D0`; popup `0x33450` |
| Races | EBOOT file `0x190CAC`, 42 eight-byte native records; race threshold resolver `0x2CB48` uses file `0x190E0C` | Selection `0x33E98`; analysis headers `0x34E0C/0x351C8`; party headers `0x2CEA8/0x2D42C`; popup `0x334AC` |
| Affinities | EBOOT file `0x19117C`, 96 records of 34 bytes, native two rows of eight glyphs | Paired loops `0x2D4AC/0x2D4F4`, `0x3523C/0x35284`, popup `0x33660/0x336B4`, shop preview `0x86948/0x86990` |
| Skills | regdata section 5 at `0x16E70`, 255 records of 104 bytes, name at +4; demon section 25 supplies seven skill IDs at +35 | Cost-page loops `0x2E844/0x2E958`, popup `0x33788/0x33804`; complete cost reader begins `0x2E734` |

The native loops drew individual fixed cells. The replacement routes use the
existing proportional type-11 Latin renderer and full glyph textures. All 24
replaced blocks are bounded in `patch_demon_analysis.BLOCKS`; generated code
occupies those displaced loops, not unidentified zero-filled map/sprite memory.
The patch removes 28 displaced native JAL relocations and preserves other
relocations. Relocation-table compaction accounts for most changed EBOOT bytes.

Names reuse RR12's English catalog. All 42 race labels reuse
`translated/service_help_EN.json`. Full demon names remain in detail headers;
12 long selection-list names have compact display variants recorded in
`translated/demon_analysis_EN.json`. Dynamic custom-name buffers retain native
rendering. Selection race/name quads fit x=86–157 and x=159–274 inside the
native highlight, before the numeric column; native panels, highlight sprites,
row spacing, numbers and colors are retained.

## Spell audit and text storage

**208 is the number of non-reserved spell/skill records, not a previously
verified untranslated backlog.** Offline matching found 199 existing entries in
`translated/regdata_names.txt` at compact catalog index = skill ID + 47.
Nine gaps were filled: IDs 74–77, 125, 129, 141, 222 and 225. ID 223 uses
“Escape” for existing “Run Away”; unsupported control tokens are removed from
IDs 142/143. Zio (9), Dia (46), and Escape (223) are explicitly covered.
Eleven long skills have separate compact display strings; canonical catalog
names remain recorded. Coverage now distinguishes the implemented analysis
consumers from other unverified battle/item consumers.

Spell display strings are stored only in source-zero padding after both the
original and translated help terminators. All 255 native help readers produce
identical calls before and after this storage change. The original spell-name
records, stats, section-8 HP/MP cost data and demon definitions remain intact.
Two-level indices and compact demon variants use RR12 post-NUL padding while
excluding all earlier shop allocations. The small root table uses verified
padding after the PSPCHECK footer. Allocation overlap/source/load bounds and
incoming direct branches are checked before writing.

Affinity records use two bounded English lines, including “Repels Force” /
“Weak to Death.” Complex records use abbreviations to retain the original panel:
Rpl=Repels, Res=Resists, Wk=Weak, Abs=Absorbs, Mn=Mind, Mg=Magic,
Lt=Light, Ps=Physical; elemental shorthand is recorded per row in the catalog.
The source Japanese and exact bytes accompany every record for review.

## Verification and preservation

**92 full regression tests and 66 final-ISO functional CPU tests pass.**

See persistent build, test and preservation reports in
`tools/demon_analysis_20260909/`. Tests execute the native selection resolver,
all static name/race/affinity routes, all 208 skills in all four loops,
HP/MP calculations at HP 1/99/999, blank skill slots, and actual final glyph
vertices. Native numeric/color calls compare identically to the prior image.
CPU validation is not gameplay or visual acceptance.

Full ISO comparison against the map-confirmation candidate: 122,905 EBOOT bytes,
1,881 regdata bytes and 52,972 EVE bytes changed, confined to recorded patch
ranges and existing dialogue changes in locations 0/1. All other bytes are
identical, including statusw, datapack and fonts. All eight edited statusw
sheets (2/4/6/7/8/9/14/19) decode to current source PNG pixels exactly.
The same 21 width exceptions match exactly; no new exception was accepted.

Location 0 was edited again after the build. Its current source is preserved;
this ISO contains the build-time snapshot with source SHA-256
`e09a1e4d0f3f4f31232c320f89c3067a74d4ee440d42040233092f2d3f3f1553`.
The audit explicitly reports this mismatch rather than claiming the candidate
contains later edits. No dialogue, sprite, unrelated file, staging or commit
was changed by this task.

## Remaining ordinary-play checks

- Fresh boot and load a normal save; browse analysis selection pages, including
  long race/demon names, selected rows and HP/MP/level columns.
- Open detail pages and popup previews: full names, both affinity lines,
  colors, navigation and panel clipping. Check complex abbreviated affinities.
- Check Zio, Dia, Escape and longer skill names; compare displayed HP/MP costs,
  blank slots, and shop-preview affinities.
- Prior pending checks still apply: overhead-map confirm/cancel outcomes and
  None/nonempty ITEM-drop spacing during ordinary play.

Do not use the live PPSSPP debugger. Other skill screens or dynamic battle text
are not established as translated by this analysis-screen change.
