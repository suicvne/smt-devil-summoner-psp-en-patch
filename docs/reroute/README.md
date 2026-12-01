# JPtoEN Real Re-Route

## Goal

Replace all pre-rendered Japanese dialogue text with live English text rendered
through the existing type=8 glyph font already present in `datapack.bin`
section_0008 (lower portion, V=220+). This font is the clean bitmap font seen
on COMP pop-over screens in battle, resembling the Soul Hackers aesthetic.

## Why This Approach

The JP EBOOT renders dialogue/negotiation text through a pre-rendered cell
pipeline: EVE stream codes index section-5 cells in `flwdat/eve_files.bin`,
which are decoded into a 256×256 CLUT8 texture and composited to screen. This
pipeline is opaque and requires baking 16×16 px CLUT4 cells for every
Japanese glyph.

The type=8 font (`glyph_draw_extended`, VMA `0x08810A9C`) is already loaded,
already rendering in-game, and already uses the same sprite batch and GPU
pipeline as the rest of the renderer. Re-routing dialogue through this path
means:

- No CLUT4 cell baking
- No section-5 replacement
- English text encoded as simple uint16_t codes 1–72 (big-endian) in the EVE stream
- Missing glyphs can be drawn into the open space in section_0008 and assigned
  new codes above 72

## Text Categories Covered

| Category | Current renderer | After patch |
| --- | --- | --- |
| Main NPC dialogue | `glyph_texture_decode` via `dialogue_glyph_cell_request` | `glyph_draw_extended` |
| Battle dialogue | same | same |
| Demon negotiation speech | same | same |
| Demon negotiation choices | `glyph_texture_decode` via ELF `0xAB4B0` | `glyph_draw_extended` |

## Architecture

```
[Before]
EVE stream (big-endian uint16 JP codes)
  → dialogue_glyph_context_tick (ELF 0x7316C)
  → dialogue_glyph_cell_request (ELF 0x735E8)
  → glyph_texture_decode (ELF 0x9EEA8)  ← decodes section-5 cell into CLUT8 texture
  → [COMPOSITOR] (unknown fn)             ← renders CLUT8 texture to screen

[After]
EVE stream (big-endian uint16 EN codes 1-72)
  → dialogue_glyph_context_tick (unchanged)
  → dialogue_glyph_cell_request (patched: JAL → cave)
  → [CAVE] argument fixup
  → glyph_draw_extended (ELF 0xCA9C)     ← draws directly to sprite batch
  → [COMPOSITOR] disabled for this path
```

## EVE Stream Encoding

Two English characters are packed into each uint16_t: `(code1 << 8) | code2`,
stored big-endian. Effective density = **1 byte per English character** — same
as the Spanish translation path, solving the buffer overflow problem.

- Odd-length strings: final uint16 = `(codeN << 8) | 0x00`. Null low byte
  causes `glyph_draw_extended` to skip the second draw slot (code 0 = no-op).
- Control codes (`0x8000` END, `0x8001` newline, `0x8006`/`0x8007`/`0x8019`
  name-inserts, etc.) are emitted as **standalone uint16 values**, never
  packed with adjacent characters. The `dialogue_glyph_context_tick` control
  dispatch fires before the cave is ever reached, so control codes are safe.
- Max packed value: `(72 << 8) | 72 = 0x4848 = 18504`, safely below the
  `0x8000` control threshold. No collision possible.

## Packet Sequence

| ID | Title | Depends on | Type |
| --- | --- | --- | --- |
| RR01 | Find dialogue texture compositor | — | PPSSPP runtime |
| RR02 | Confirm type=8 code→character mapping | — | Static / Ghidra |
| RR03 | Decode type=8 atlas and catalog glyphs | — | Tool |
| RR04 | Add missing English glyphs to section_0008 | RR02, RR03 | Tool + art |
| RR05 | EBOOT cave patch — dialogue re-route | RR01, RR02 | EBOOT patch |
| RR06 | EBOOT cave patch — negotiation choice re-route | RR01, RR02 | EBOOT patch |
| RR07 | EVE encoding tool for type=8 codes | RR02, RR04 | Tool |
| RR08 | Full test ISO build and verify | RR04–RR07 | Integration |

## Key Addresses

| Name | ELF | VMA | File offset | Notes |
| --- | ---: | ---: | ---: | --- |
| `dialogue_glyph_context_tick` | `0x7316C` | `0x0887716C` | `0x731EC` | outer per-frame loop |
| `dialogue_glyph_cell_request` | `0x735E8` | `0x088775E8` | `0x73668` | **primary patch target** |
| `glyph_texture_decode` | `0x9EEA8` | `0x088A2EA8` | `0x9EF28` | call being replaced |
| `glyph_draw_extended` | `0xCA9C` | `0x08810A9C` | `0xCB1C` | new render target |
| `glyph_draw_type2` | `0xCBB8` | `0x08810BB8` | `0xCC38` | companion (12px, right half) |
| negotiation choice renderer | `0xAB4B0` | `0x088AF4B0` | `0xAB530` | secondary patch target |
| negotiation choice call site | `0xAB780` | `0x088AF780` | `0xAB800` | JAL to replace |

## Open Space in section_0008 Atlas

The type=8 grid occupies V=220–255 of the 256×256 texture (3 rows × 32 cols =
96 possible slots). Only codes 1–72 are currently validated by `glyph_draw_extended`.
Empty slots in the existing rows can hold new glyphs if the guard at
`slti $v0, $a3, 0x49` (73) is patched upward. Alternatively, rows above V=220
that are not used by the JP glyph path (confirmed by RR03) are available for
expansion.

## Tool Dependencies

`inject_type11_glyphs.py` uses **Pillow** (`pip install Pillow`) to render
punctuation glyphs from a system font into section_0009. All other tools in
this directory use only the standard library plus `tools/lib/archive.py` and
`tools/lib/mig.py` from the repo root.

## Output Directory

```
./
├── README.md           (this file)
├── PACKETS.md          (all work packets)
├── STATUS.md           (packet completion board)
├── tools/              (scripts produced by this work)
└── artifacts/
    ├── watchpoints/    (PPSSPP session notes)
    ├── functions/      (function notes)
    └── tools/          (tool output files, images, etc.)
```

## Distribution guide

The player-facing [distribution README](distribution/README.md) contains the required English fusion chart abbreviation key and current test-build limitations.


## Editable candidate sprites

Candidate PNGs live alongside text under
[`translated/sprites/`](../translated/sprites/README.md), grouped into
`datapack`, `statusw`, and `eve_files` source archives. The normal candidate
builder imports edited PNGs **after** text/font patching. Palette-preserving
reinsertion and source hashes keep unedited artwork and fresh text intact.
See the linked workflow for editing, rebuilding, and refreshing references.
