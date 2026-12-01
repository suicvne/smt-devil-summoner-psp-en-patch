# Black Frame Type 4 implementation

Implemented 2026-09-17. Asset, MIPS CPU and full ISO build verification are
separate from the **pending PPSSPP/real PSP acceptance gate**. No release was
published. The original retail inputs and existing translated ISO were preserved.

## Boot-loading correction

The first candidate hung at "Now Loading" immediately after launch, as reported
by the user. Its ISO directory was correct, but native file-open ELF `0x24C4`
substitutes a hard-coded `sce_lbn` path before calling `sceIoOpen`. The first
patch left that string pointing to the old archive. Footer index 4 and the new
size therefore failed validation and the loader retried indefinitely.

The correction replaces the guarded string at EBOOT file `0xD2EBC` from
`disc0:/sce_lbn0xc830_size0x60990` to `disc0:/sce_lbn0x0bbf_size0x80cb0` without
moving the string or changing pointers. Only seven bytes in the candidate ISO
change. The original loader test intercepted I/O before this substitution and
missed the bug. New tests execute the actual resolver/strcmp loop and actual
archive locator/footer comparison. The old archive fails the new footer check;
the corrected archive passes. The user subsequently confirmed that Type 4 is selectable, draws a black border,
and is restored after saving/loading. Full runtime matrix and explicit process
restart evidence remain pending.

The old `build-out/frame-type4-20260917/candidate.iso` is superseded; use the
`build-out/frame-type4-loading-fix/candidate.iso` linked below.

## Changes and allocation audit

`tools/patchers/patch_frame_type4.py` owns the archive transform, EBOOT transform,
ISO write planning and post-build re-index check. `build_iso.py` applies its
EBOOT transform last, after config and all other UI patchers, so guards detect
prior conflicting writes. Its two ISO writes participate in the normal overlap,
read-back, named-region and outside-region hash checks.

The frame source/destination metadata is in `game_layout.json` under
`frame_type4`. `iso9660.index_iso` now exposes each entry's directory-record byte
offset. The frame directory record is discovered from that index and checked
against its known source hash, including filename and XA bytes.

The existing code allocations include config `[0x140780,0x140A00)`, menu replay
`[0x140A00,0x140A80)`, inventory `[0x140A80,0x140C0C)`, and overworld metadata
using holes in earlier allocations. **No new cave is allocated.** The direct
four-label table would need additional pointer/storage ownership; the plan's
stack-copy alternative fits inside the original frame-copy instruction span.

### Label copy register contract

ELF `[0x35930,0x359A0)` (file `[0x359B0,0x35A20)`) is replaced with:

- Nine aligned `lw v0, offset(a2)` / `sw v0, 0x130+offset(sp)` pairs, copying
  exactly the existing 36 translated bytes for Types 1–3.
- Three `lui` / `ori` / `sw` groups, storing the encoded six-cell Type 4 label
  at `sp+0x154..0x15F`, followed by one NOP.

Incoming `a2` is the original relocated Type 1 source pointer. Only `v0` is
clobbered. `sp`, `ra`, `s2` and the incoming config argument in `t2` are preserved.
The next original instruction at ELF `0x359A0` resets `v0`; the next copy also
resets `a2` and `a3`. No stack expansion or jump trampoline is needed.

The original copy's aligned side path at `0x36F64` becomes unreachable. It is
left intact. A direct branch/jump scan found only the original copy's internal
branch at `0x35988` targeting the replaced span. The next stack source buffer
begins at `sp+0x160`. CPU tests compare the complete remaining native stack
against the config-only baseline and record all 12 stores to the new table.

The encoder reads Types 1–3 from their existing config catalog records. Type 4
is an explicit generated label, not a fabricated retail catalog record. The
native frame loop and its JAL at `0x36178` stay intact. Consequently the wrapper's
`t3 = v0 + 0x130` backward width scan reads the same contiguous stack table as
the native glyph loads. Tests execute all four labels with actual glyphs,
coordinates, spacing and white color; Types 1–3 also match the old loop.

All replacement spans are checked against the SHA-verified retail executable
and against the incoming build stage. No PSP relocation intersects them. The
native source HI16/LO16 at `0x35928/0x3592C` and glyph-call relocation are retained.
The five additional modified words are ELF `0x36BB0`, `0x36C2C`, `0x370B4`,
`0x370B8`, and `0x370C0`; delay slots and native loader control flow remain intact.

### Asset and ISO evidence

The dedicated archive parser uses explicit 16-byte alignment and requires an
identical source round trip. It checks section sizes, MIG layout, padding and
footer. The fourth texture clones Type 1 and zeros only its 130,560 indexed
pixels. Decoding maps every pixel to `(0,0,0,255)`; the original textures,
metadata, palettes and footer remain byte-identical.

| Property | Result |
| --- | --- |
| Source archive size | 395,664 bytes |
| New archive size | 527,536 bytes |
| Source archive SHA-256 | `92380e8efa6a6bce4b4cf186a3433d4bd50656eac6ccbf1e83a43b1c3eb393fb` |
| New archive SHA-256 | `44048803fcebea6b3aa5510311b7ff7ad2f691cfc3bd77d787112b5a70b2258f` |
| Destination | LBA `0xBBF`, byte `0x5DF800` |
| Reserved extent | 258 sectors; exclusive end `0x660800` |
| Rediscovered directory record | byte `0xC9DC`, 56 bytes |
| Fourth texture / footer starts | `0x60980` / `0x80CA0` |
| ISO size | 409,468,928 bytes, unchanged |

The reserved destination is checked for zero bytes and against indexed files,
directories, the root directory, volume descriptors, all four path tables and
all other planned writes. Both endian copies of directory LBA/length are updated.
The old archive is retained. Re-indexing verifies the exact new frame entry and
all other index entries. The existing launcher-icon relocation is compared to
its exact separately declared source and destination; it is not exempted from
integrity checks.

## Screen-mode follow-up

The user reported successful Type 4 rendering and save restoration, but asked
whether a Wide mode had disappeared. Two additional CPU tests render the real
Screen loop and exercise left/right boundaries and arrows for all three values,
before and after the frame patch: both pass. Labels are still Normal, Wide 1,
and Wide 2. The built candidate's screen-selection and mode-setting code is
byte-identical to retail.

Correction to the original plan: the native mapping table is `[0, 2, 1]`.
Thus **Wide 1**, not Wide 2, maps to internal mode 2 and skips the frame draw
path at ELF `0xC1F4..0xC1FC`. This existing behavior was not modified. The user's
specific apparent loss of a mode has not been reproduced visually.

## Settings/persistence audit

The saved byte remains at data-segment-relative `0x3F6CF8+0xCF`. The temporary
byte remains at `0x3EAC30+9`. No field, rendering path, sprite record or screen-mode
limit changes.

- Initialization `0x3552C` reads the saved frame byte at `0x35574` and stores it
  unchanged at `0x355B0`. CPU tests cover values 0–3.
- Accept `0x36CE4..0x36D60` loads the temporary frame byte at `0x36D20` and writes
  it to saved settings at `0x36D50`, without masking/clamping it. CPU tests verify
  value 3 and neighboring settings.
- Cancel `0x36DCC..0x36DE8` reloads saved screen/frame values into the respective
  loaders. CPU tests verify the saved frame value wins over a temporary edit.
- Callers at `0xFBAC`, `0x100A0`, `0x1049C`, `0x140CC`, `0x1432C`, `0x36DDC`, and
  `0x9ECD4` pass the saved byte directly in the loader JAL delay slot, using `s0`
  or `s3` as the saved-settings base. Inspection found no frame clamp there.
- New-game initialization at `0x122D8` stores zero to the frame byte, unchanged.
- Another settings-preservation path reads the byte at `0x745CC` into `s4` and
  restores it at `0x74654`, unchanged.

These observations do **not** establish complete disk-save serialization or
validation. Actual save/load plus process restart is still a required runtime
check. A save containing value 3 is not claimed compatible with the unpatched
executable, whose index 3 is the footer.

The additional 131,872 bytes are a temporary archive-load allocation for every
frame choice, including Types 1–3. GPU behavior, heap headroom and fragmentation
still require measurement in the game.

## Candidate and reproduction

Candidate: `build-out/frame-type4-loading-fix/candidate.iso`

SHA-256: `9fe000948184572d696ca7b6e4d36cb4285afbd6869dcc40f35e2789524c7f05`

Full build report: `build-out/frame-type4-loading-fix/verification.json`

Generated archive: `build-out/frame-type4-loading-fix/work/frame_type4.bin`

Build command (choose a fresh output filename when repeating):

```sh
.venv-rr/bin/python tools/build/build_iso.py \
  --output build-out/frame-type4-loading-fix/candidate.iso \
  --work-dir build-out/frame-type4-loading-fix/work \
  --report build-out/frame-type4-loading-fix/verification.json \
  --pixel-overflow-baseline artifacts/tools/fresh-20260917/verification.json \
  --no-xdelta
```

The candidate permits only the same 21 existing, documented pixel-overflow
exceptions as the baseline. No new width or integrity guard is relaxed. No
xdelta was generated. Use **candidate.iso**, whose complete verification passed.

## Automated verification

- Focused command: `.venv-rr/bin/python -m pytest tools/tests/test_config_text.py tools/tests/test_frame_type4.py -q` — **23 passed, 24 subtests passed**, 20.87 seconds after the loading fix.
- Pre-fix full-suite command: `.venv-rr/bin/python -m pytest -q` — **176 passed, 1 skipped, 8,858 subtests passed**, 532 warnings, 206.89 seconds. The skipped module requires Tk, absent from `.venv-rr`.
- The original four config tests passed before implementation. Unicorn crashed
  in `mem_map` inside the sandbox, before executing game code; the same runtime
  and tests pass outside it. No interpreter or dependency changes were needed.
- The full candidate build passed all read-back, overlap, outside-region hash,
  archive, re-index and source-preservation checks. Both retail hashes were
  checked again after the build and still match the known inputs.
- `git diff --check` passed.

The concise machine-readable handoff is
`artifacts/tools/frame_type4_20260917/loading-fix-verification.json`; the original
`verification.json` is retained and marked superseded. The reports include changed
files, source/archive/section hashes, exact EBOOT ranges, candidate paths and
runtime status. Detailed build results remain in the ignored build directory.

## Runtime handoff — pending

The user reported the initial PPSSPP boot hang, then confirmed Type 4 black
borders and save restoration in the corrected candidate. Process restart was
not explicitly specified. No real PSP hardware testing or memory-headroom
measurement has been performed. Use a separate PPSSPP profile with copies of saves; retain
the active profile and original saves. Load the verified `candidate.iso` and
record emulator version, game/save location, screenshots, logs and memory readings.

1. Open Config and cycle Type 1 → 2 → 3 → 4 and back. Check each label, both
   arrow boundaries and that neither direction escapes values 0–3.
2. Select Type 4 in Normal and Wide 2; check black visible borders and unobscured
   gameplay/UI. Select Wide 1 and confirm the native frame suppression remains.
3. Visit Type 4 and return to each original type. Compare artwork and viewport
   behavior with the baseline. Exercise both accept and cancel.
4. Accept Type 4, save through the game's normal save UI, terminate PPSSPP, and
   restart/load that disk save. Confirm Type 4 persists. Repeat with existing
   Type 1–3 saves and a new-game default; a savestate alone does not count.
5. Check dungeon, menus, battles, area changes, fades and loading screens. Cycle
   the setting repeatedly in representative heavy scenes, recording available
   memory before/during/after loads and after repeated cycles. Verify no missing
   texture, corruption, hangs, restored artwork or accumulating allocation.
6. Record PPSSPP and hardware results separately. Real PSP testing remains
   pending even after an emulator pass. Do not publish until the runtime matrix
   in the implementation plan has passed.
