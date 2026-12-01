# Compass layout repair — 2026-09-09

Final ISO: `/tmp/test_rr_compass_layout_fix_icons_20260909.iso`.
SHA-256: `743911532308776c02b3708babad1eee2a541b9c762a90696acad7cef00143d5`.

The user's 15:05 screenshot establishes a failure of the preceding location
layout: English overruns the green panel and is cut off. The old CPU test
intercepted `0x6208` before it read the sprite descriptor and constructed the
quad. Its reported “vertices” were only draw origins. It missed both unchanged
72px background strips and the renderer's additional 72px horizontal offset.
This supersedes the earlier layout acceptance inference.

The repair keeps the native screen right edge at x=406. All three compass
position records (file `0x1905F0/4/8`) move left by eight 8px units. Existing
moon, label and floor positioning follows that table together. The background
now spans x=262–406, rather than extending its right side toward the clipped
area. No global scissor setting, glyph bitmap, advance, bearing or font helper
was changed.

Four background JALs (`0x16548`, `0x165B0`, `0x16644`, `0x166AC`) call a guarded
helper that first draws the original strip and then an extra 64px center tile.
The extra tile samples existing U=8..72 at 1:1 scale, retaining the original V,
height, layer and color. This fills the enlarged background without stretching
borders, changing artwork, or sampling beyond the strip. The moon area's native
opening is retained. There are now 27 backdrop draws: 18 native plus nine tiles.
The helper occupies file `0x13FE00..0x13FE94`; total location code is 484 bytes,
below the unchanged `0x13FF30` cave limit. Original-zero, executable containment,
source-byte and relocation guards remain active.

Validation now executes `0x6208 -> 0x2BE0` through final vertex writes, replacing
only the draw-record allocator. It verifies actual destination quads, UVs,
color/layer, contiguous background coverage under the full name band, and all
24 names in all three compass positions. Yarai Ginza's complete final glyph
quads span x=268..356. The old layout is reconstructed in a regression fixture;
it reproduces out-of-bounds glyphs and a background hole that these tests catch.
Nine location tests and 37 composed-ISO UI tests pass. This is native CPU/geometry
evidence, not a new PPSSPP screenshot acceptance claim; ordinary play remains
the final visual audit.

The first repaired ISO was `/tmp/test_rr_compass_layout_fix_20260909.iso`.
Further user icon edits appeared during the build, so the final ISO above was
rebuilt with them through `build_rr08_test_iso.py`. Its EBOOT and regdata are
byte-identical to the 37-test candidate. Final decoded statusw sections
4/6/7/8/9/14/19 exactly match current PNG pixels, with no palette approximation.
Compared with the prior icon-refresh ISO, 1,928 bytes change: 120 executable
bytes in the compass repair and 1,808 sprite bytes from user edits. All other
ISO bytes—including existing English, fonts, EVE and regdata—are identical.
All 21 baseline overflow exceptions match exactly; no new exception was added.

Build report: `/tmp/rr_compass_layout_fix_icons_20260909/verification.json`.
Tests and reproducible byte/pixel audit: `tools/compass_layout_fix_20260909/`.
No commits, publishing, staging, or artwork edits were made. Existing staged
STATUS changes and concurrent user files were preserved. Other documented
location/banner/destination gaps remain unchanged.
