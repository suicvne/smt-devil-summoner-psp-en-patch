# Goumaden viewport/layout correction — 2026-09-10

The user’s screenshots of the previous candidate showed the main menu clipped
on the left, submenu text touching the border, and Valid Fusions extending off
the right. The prior patch assumed all 480 PSP pixels were available. Its
x=20/168/316 columns did not fit the central x=72–408 game viewport. Previous
tests checked those intended coordinates but failed to test the actual viewport
or the full text/background rendering combination.

## Corrected layout

- Main panel: x=76, width=120 (native left origin restored).
- First child: x=200, width=140.
- Valid Fusions child: x=244, width=140, top=84+16×parent row count.
  This leaves a four-pixel vertical gap below the parent. For three/five-row
  Guide menus, its two-row panel spans y=132–172 / y=164–204.
- All text origins are inset eight pixels. Actual glyph bearings are included
  in containment checks. Labels are unchanged and unabridged.
- Original UVs, row heights, queue identity, recoloring and close paths remain
  native. Source width 80 is scaled to 120/140 with exact factors 1.5/1.75.

The reclaimed obsolete Guide branch holds a 272-byte background adapter and
third-panel text trampoline. The background adapter remains guarded by native
menu group, texture, source UV and column origin. The text trampoline shifts
only the third Goumaden builder’s enqueue call. Normal and alternate compositor
dispatch remain native; integrated final-vertex execution tests use normal mode.

## Validation and delivery

`tools/test_goumaden_layout.py` executes native menu builders, background queue
replay, persistent English text replay, geometry wrappers and final sprite
vertices. Only the draw-record allocator is replaced. It checks the nine-row
main menu, Sword/Zoma/Compendium submenus, three/five-row Guide variants, Valid
Fusions, remaining child labels, selection colors, persistent queue preservation,
closing the third panel and unrelated-background fallback. Full glyph quads and
backgrounds fit the cropped viewport without overlapping panels.

`tools/goumaden_compact_20260910/verify_iso.py` reads the final ISO back, rejects
the previous candidate with the new viewport regression, runs adjacent renderer
CPU suites, and audits every changed byte against old/new Goumaden code regions.
All 36 final-ISO CPU checks pass. Exactly 226 bytes differ from
the previous candidate, all inside the Goumaden code regions; every other ISO
byte is unchanged. The 21 existing width exceptions are unchanged. See
`verification_summary.json` and `iso_cpu_tests.log` for final results.

Candidate: `/private/tmp/test_rr_goumaden_compact_20260910.iso`

SHA-256: `0b62de724b50fe4d87cff300f51b455da5a49357750588b84d430dd93f9666a7`

PPSSPP visual acceptance is still pending; CPU rendering is not a substitute
for checking the actual game display.
