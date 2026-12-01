# Editable sprites

This folder is a **local-only, Git-ignored editing workspace**. Sprite sheets are
retail art, so the repository never stores them, edited or not. Each edit is
committed as a pixel patch in [`../sprite-patches/`](../sprite-patches/). A patch
holds only the changed pixels, a 1-bit mask, and hashes of the baseline and the
result. See `tools/patchers/sprite_patches.py`.

The builder applies sprite edits **after** dialogue, UI text and font patches. No
manual PNG-to-MIG conversion or archive repacking is required.

Baselines are extracted from a text/font-only build of the current tree, so they
include the measured font. Source archive and section hashes, dimensions and PNG
baselines are in the local `manifest.json`.

| Directory | ISO source | PNG sheets |
| --- | --- | ---: |
| `datatit/` | `/PSP_GAME/USRDIR/datatit.bin` | 9 |
| `datapack/` | `/PSP_GAME/USRDIR/datapack.bin` | 17 |
| `statusw/` | `/PSP_GAME/USRDIR/statusw.bin` | 22 |
| `eve_files/` | `/PSP_GAME/USRDIR/flwdat/eve_files.bin` | 6 |

This is all MIG imagery in those four archives, not a complete extraction of
all graphics in the game. Launcher `ICON0.PNG` and `PIC1.PNG` are also
exported to `launcher/` with a separate baseline manifest. Non-MIG sections are listed in the manifest and stay
untouched. The custom 4bpp `unit_pack.bin` font and other game archives need
separate format support. Legacy EVE section-5/6 font data is not a MIG sheet and
is not exported as an editable PNG here.

## Setting up the workspace

A release build doesn't need this folder: `tools/build/build_release.py` extracts
baselines into a temporary workspace and applies the patches there. To edit
sprites, install a persistent workspace once, with every current patch applied:

```sh
python3 tools/build/build_release.py --init-sprite-workspace
```

## Your editing flow

1. Open a PNG in the appropriate source directory. Keep its name, canvas size,
   transparency, and the positions of unrelated art. Save over that PNG.
   Keep alternate PNG versions outside this folder so the manifest inventory
   remains unambiguous.
2. Build. While this workspace exists, the builder uses it directly:

   ```sh
   python3 tools/build/build_release.py --output build-out/my-sprites.iso
   ```

   Existing output ISOs are never overwritten. Inspect
   `build-out/my-sprites-work/verification.json`: its `sprites.changed_assets`
   names each imported PNG, source section, changed byte/pixel count, and
   `palette_mapped_pixels`.
3. Open the new ISO in PPSSPP and check the edited screen, transparency, colors,
   selection states, and adjacent sprites. A build verifies binary structure;
   in-game placement still needs a visual check.
4. Export your edits as patches, then commit `translated/sprite-patches/`:

   ```sh
   python3 tools/build/build_release.py --export-sprite-patches
   ```

   This diffs every workspace PNG against freshly extracted baselines and
   rewrites the patch set. A sheet you reverted loses its patch.

Indexed sheets preserve the original palette. Direct RGBA8888 sheets preserve
their 32-bit format and import RGBA colors exactly, including transparency.
The converter preserves the original palette for indexed sheets. Edited colors map to the nearest
available source RGBA color; sampling existing colors is the most predictable
editing approach. Unedited pixels, palettes, padding, wrappers, archive sizes,
and bytes outside edited sections remain unchanged. Resaving an identical
image produces no binary changes, even if PNG compression or metadata changes.

## Source refresh and protected font metrics

Extraction never overwrites existing PNGs or resets their baselines. Running it
again adds missing title/launcher support to older exports, preserving all prior
artwork and baseline entries. Once upgraded it reports `already-extracted-edits-preserved`. To inspect
sprites from a newer candidate, export to a **separate** directory:

```sh
python3 tools/patchers/sprite_pipeline.py extract \
  --iso /tmp/test_rr_my_sprites.iso \
  --output /tmp/rr_new_sprite_reference
```

Do not edit `manifest.json` to suppress a stale-source error. It means the edited
sheet's source changed after extraction; compare/rebase the edit against a fresh
reference. Unedited PNGs are skipped, so they cannot undo newer font/text work.

`datapack/section_0009.png` contains the measured Latin font. The current builder
rejects edits to this atlas until the corresponding font metrics are updated.
Other sheets can be edited independently.

Previously identified manual-text targets are statusw sections 0004, 0006,
0007, 0008, 0009, 0014, and 0019; optional 0018. Datapack 0002 still needs a
screen/usage map. The compass's `矢来銀座` label was found as native EBOOT text;
its renderer still needs tracing, so it is not assigned to a sprite sheet.

## Tool validation

```sh
python3 -m unittest discover -s ./tests -p 'test_sprite_pipeline.py' -v
```

Requires Pillow. Tests cover both source palette formats, every exported sheet's
exact no-edit roundtrip, visible edits at stride/padding boundaries, untouched
pixel preservation, refresh/edit protection, stale sources, and full ISO builds
with edits in all four source archives and both launcher PNGs.
Launcher validation tests: `python3 -m unittest discover -s ./tests -p 'test_launcher_images.py' -v`.

## Blue radar stat icons

`statusw/section_0002.png` is a 96×16 direct RGBA8888 strip, with six 16×16
icons in this order: STR, INT, MAG, END, AGI, LUC. It is separate from the gold
stat labels. Keep the canvas and icon positions unchanged and rebuild normally.
No palette mapping is needed for this sheet.

Older exports incorrectly decoded this sheet as indexed color. The original
archive slice also began 12 bytes before the MIG header and omitted the last
12 texture bytes. Direct-color extraction now uses the full declared MIG
extent and the frame's actual pixel offset, preventing seams and truncation.
Existing indexed exports retain their previous section bounds for compatibility
with saved edits and manifest hashes.

To repair an old, **unedited** radar export and its baseline metadata:

```sh
python3 tools/patchers/sprite_pipeline.py repair-direct \
  --iso "iso/Shin Megami Tensei - Devil Summoner (Japan, Asia).iso" \
  --backup /tmp/rr_original_direct_sprite_backup
```

This validates the original source, backs up the affected PNG and manifest,
and updates only the direct-color baseline. It refuses to replace modified
artwork and leaves all indexed PNGs and their manifest entries unchanged.
Repeated repair of a corrected baseline is a no-op, even after you edit it.
Choose a new backup directory if that path already exists.

## Launcher artwork and title logo

Both are part of the normal extraction and build commands above. Existing
exports can be upgraded by running `extract` again with a candidate ISO; only
missing title/launcher assets are added. No existing PNG is overwritten.

| Editable PNG under `translated/sprites/` | Contents | Canvas |
| --- | --- | --- |
| `launcher/ICON0.PNG` | Static game-list / PSP launcher icon | 144×80 |
| `launcher/PIC1.PNG` | PSP launcher background | 480×272 |
| `datatit/section_0000.png` | Five diamond symbols below the logo | 288×36 |
| `datatit/section_0002.png` | Main purple Devil Summoner lettering | 288×53 |
| `datatit/section_0004.png` | Red Shin Megami Tensei subtitle | 114×25 |
| `datatit/section_0005.png` | Combined logo, symbols, and emblem | 352×240 |

The title archive also exports the copyright (0001), menu lettering (0003),
configuration background (0006), Atlus splash (0007), and another title/menu
sheet (0008). The labels above come from inspecting the source images;
check the title sequence in PPSSPP to confirm which layers appear together.
For a consistent replacement, edit the separate logo layers and combined image.
Keep the existing canvas sizes, sprite positions, and transparency.

Title sheets retain their original indexed palettes; edited colors map to the
nearest available source color, as with other indexed sprites.
Launcher PNGs preserve colors and alpha exactly. The builder first tries the
original file space (ICON0: 10,522 bytes; PIC1: 215,466 bytes), padding smaller
PNGs with a valid ancillary chunk. Larger PNGs use verified zero-filled,
unallocated ISO sectors; only their ISO9660 file location/length entries change.
The ISO size and all other file locations stay unchanged. The build rejects an
image if no safe space is available; colors are never silently reduced.
Relocations are recorded in `launcher_images.relocated_assets`.
`ICON1.PMF`, the separate animated launcher icon, is not changed by editing ICON0.

Save the PNGs, then run the normal candidate builder. Title edits appear in
`sprites.changed_assets`; launcher edits appear in
`launcher_images.changed_assets` in the verification report. Re-saving identical
pixels is a no-op. Stale baselines, changed dimensions, and missing inputs fail
validation. Use PPSSPP to check the launcher and title animation after rebuilding.
