# Implementation plan: black Frame Type 4

Status: implemented with static/CPU verification; runtime acceptance remains pending.
See [implementation and verification](black-frame-type4-implementation.md).

## Goal and scope

Add `Type 4` to the existing in-game Frame setting. Its internal value is 3.
It draws solid black wherever the existing frame renderer draws its border.
Keep Type 1–3 unchanged, retain screen-mode behavior, and preserve the selected
value through the game's normal settings/save lifecycle.

Use a fourth texture in `frame.bin`. Do not replace an existing design, add a
new renderer, change the gameplay viewport, or modify the retail inputs.
Wide 1 currently skips the inspected frame drawing path; preserve that behavior.

This plan was authorized for implementation in a subsequent task. Do not claim
runtime completion based on static tests: runtime checks below remain an explicit
release gate.

## Read first and establish a baseline

Repository root: the original `devil-summoner-translation` working tree.

Read any applicable AGENTS.md instructions, then these files:

- `tools/patchers/patch_config_text.py`
- `tools/tests/test_config_text.py`
- `tools/tests/test_menu_ui.py` (especially PSP relocation and machine setup)
- `tools/build/build_iso.py`
- `tools/lib/base_files.py`, `tools/lib/iso9660.py`, `tools/lib/mig.py`
- `game_layout.json`
- `docs/reverse-engineering/address_convention.md`

Run `git status --short` and preserve unrelated changes. Preview-tool and
translation work was present at the end of exploration; do not reset it or
include it in this feature's changes. Inventory the current patcher allocations
and build order before choosing any executable space.

Verify the source hashes through the existing base-file helpers. All addresses
and bytes below apply to the known Japanese retail input only. If they differ,
stop applying these offsets and investigate the revision.

## Verified findings and address conventions

Numbers explicitly marked ELF below are original executable virtual offsets.
For the inspected code, file offset = ELF offset + `0x80`; runtime code address
= `0x08804000` + ELF offset. Data references require the proper target segment
relocation; do not treat a data-segment-relative number as a code offset.

Source executable:
`smtds-psp-base/ULJM05053_EBOOT.BIN`.

### Frame archive

ISO path: `/PSP_GAME/USRDIR/FRAME.BIN`.

| Property | Original | Proposed |
| --- | --- | --- |
| Archive size | `0x60990` / 395,664 bytes | `0x80CB0` / 527,536 bytes |
| Section count, including footer | 4 | 5 |
| Texture indices | 0, 1, 2 | 0, 1, 2, 3 |
| Footer index | 3 | 4 |
| Each texture section size | `0x20320` / 131,872 bytes | same |
| Footer bytes | `PSPCHECK\r\n` (10 bytes) | same |

The file contains a little-endian count and size table. Align the end of the
table and each following section to 16 bytes. Original section starts are
`0x20`, `0x20340`, `0x40660`, and `0x60980`. The proposed fourth texture begins
at `0x60980`, and the footer moves to `0x80CA0`. Both headers occupy 32 bytes
after alignment.

The existing generic `archive.py` packer does not explicitly implement this
alignment. Do not use its sequential section extraction/packing unmodified:
it can misattribute padding to the next section. Prefer a small dedicated
frame archive helper with explicit guards and round-trip tests.

Each texture is a 480×272 MIG, format 5, 8-bit indexed, with a 256-entry RGBA8888
palette. Pixel data begins at MIG offset `0x80`, occupies 130,560 bytes, and uses
the existing swizzle. Type 1's palette index 0 is `(0, 0, 0, 255)`.

An in-memory experiment cloned Type 1's section and zeroed only its indexed
pixel buffer. The result decoded to opaque black at every pixel. The other
three texture sections and footer remained byte-identical. This establishes
format feasibility, not GPU or game execution correctness.

### Executable sites

| ELF offset | Finding / intended change |
| --- | --- |
| `0x355FC` | Config rendering function prologue; native labels copied to stack. |
| `0x3592C` onward | Source for the three frame labels copied to stack `sp+0x130`; 36 bytes total. |
| `0x36148`–`0x36190` | Frame label rendering indexes six 16-bit cells using selected value. |
| `0x36178` | Glyph draw call already hooked by `patch_config_text.py`. Preserve this integration. |
| `0x36BB0` | `addiu v0, zero, 2`: maximum-value comparison for right-arrow visibility; change to 3. |
| `0x36C2C` | `sltiu v0, v0, 2`: right-button selection limit; change to 3. |
| `0x36C04`–`0x36C0C` | Stores updated selection, then invokes frame loader. |
| `0x37084` | Common frame loader. |
| `0x370B4` | Footer index argument is 3; change to 4. |
| `0x370B8`, `0x370C0` | Constructs expected size `0x60990`; replace with `0x80CB0`. |
| `0x37100`–`0x37108` | Passes selected archive index to decoder and uses texture slot 1. |
| `0x3710C` | Frees loaded archive after decoding. |

At `0x370B8` / `0x370C0`, the proposed constant uses `lui v1, 8` plus
`ori v1, v1, 0x0CB0`. Verify original opcodes and relocation entries before
patching; preserve delay slots.

Important argument-order correction: inspection of function ELF `0x2844`
shows `a0 = archive pointer`, `a1 = destination texture slot`, and
`a2 = source archive section index`. Some older function documentation reverses
the last two arguments. Follow the instructions in the binary. The frame
loader uses `a1 = 1` and `a2 = selected type`.

The frame setting is byte 9 of the temporary config structure whose
data-segment-relative base is `0x3EAC30`. Config initialization reads the saved
value at `saved_settings + 0xCF`; accepting changes writes it back there.
The inspected saved-settings base is data-segment-relative `0x3F6CF8`.
No wider field is needed for value 3. Full serialization/validation behavior
has not yet been proven.

### Drawing and allocation

The frame path near ELF `0xC1D0` uses slot 1 and these sprite records:

| Source EBOOT file offset | Texture region / dimensions |
| --- | --- |
| `0x17D01C` | top: (0, 0), 480×24 |
| `0x17D034` | bottom: (0, 248), 480×24 |
| `0x17D064` | left: (0, 24), 72×224 |
| `0x17D07C` | right: (408, 24), 72×224 |

Calls go through ELF `0x63A8` to `0x2BE0`. Internal screen-mode value 2 (menu label Wide 1; mapping `[0, 2, 1]`) skips this
inspected frame path. Keep these records and drawing code unchanged.

The common loader allocates the complete archive using its file size.
Decoder ELF `0x2844` releases the old destination texture, allocates a descriptor,
and copies selected image/palette data (copy paths in `0xAF264`). Then the
archive is freed. Expected additional archive-buffer demand is 131,872 bytes
temporarily on every frame load, including Type 1–3. Resident texture payload
should remain the same size. Heap fragmentation and available headroom require
runtime measurement; this is not an established memory-safety result.

### ISO relocation candidate

- Original frame LBA: `0xC830`; original byte offset: `0x6418000`.
- Existing frame directory record starts at ISO byte `0xC9DC`, length 56.
- Candidate new start: byte `0x5DF800`, LBA `0xBBF`.
- Reserve 258 sectors for the new archive; exclusive end `0x660800`.
- The candidate lies in a 4,851,712-byte all-zero gap. Read-only checks found no
  overlap with indexed files, directories, or any of the four ISO path tables.
- The primary volume descriptor is followed by the terminator; no supplementary
  volume descriptor was present in the inspected input.
- ISO size is 409,468,928 bytes. No increase is needed.

Re-discover and verify the directory record from the known input rather than
blindly writing `0xC9DC`. ISO records store both byte orders: LBA at record
offsets +2 (LE), +6 (BE); length at +10 (LE), +14 (BE). Preserve all other fields,
including the name and XA system-use bytes. Leave the old archive intact.

## Step 1 — Implement and test the frame asset builder

Suggested module: `tools/patchers/patch_frame_type4.py`; a separate small library
module is acceptable if it makes ownership clearer. Keep asset construction,
EBOOT changes, and ISO write planning as separate functions with explicit inputs
and reports. No function should modify the retail inputs.

1. Read the source archive from the ISO index using the existing read helpers.
2. Validate count, sizes, aligned boundaries, MIG headers, dimensions, palette,
   footer, and exact total length. Calculate and report a source hash.
3. Repack the original sections with the alignment-aware implementation and
   require byte-identical round-trip before adding anything.
4. Clone section 0; assert its index-0 palette entry is opaque black; zero only
   its indexed pixel buffer. Preserve its dimensions, metadata, palette, and
   section length.
5. Assemble sections `[original0, original1, original2, black, footer]`.
6. Require the exact proposed lengths and offsets above. Decode the new texture
   with `mig.py` and verify all 130,560 pixels are opaque black.
7. Return bytes and a serializable report. Generated game-derived binary assets
   belong in ignored build output, not source control.

Gate: round-trip identity, original-texture identity, black decoding, alignment,
footer location, and rejection of malformed input all pass.

## Step 2 — Implement the menu label safely

Do not append a fake retail-source entry to `translated/eboot/config.json`.
That catalog describes fixed source cells and is guarded against original
bytes. `Type 4` needs explicit new storage, not an invented source offset.

Recommended first design: provide a contiguous four-label table, generated
using the existing config encoder, and make the frame rendering loop obtain
its six cells from that table. Preserve native positioning, colors, cell count,
and the existing packed-English glyph wrapper. Investigate this design before
editing; document the selected hook and exact register contract.

1. Trace the existing render loop and config wrapper together, including `t3`
   source-address calculation for call `0x36178`.
2. Audit space and relocation constraints for the new table and any trampoline.
   Existing config code owns file range `[0x140780, 0x140A00)`; do not assume
   unused bytes inside or adjacent to that range are free for this feature.
3. Keep all four labels in one source of truth where practical. Reuse Type 1–3
   translations; encode Type 4 as six native cells with the existing padding.
4. Either preserve the wrapper's expected source-address relationship or update
   that specific wrapper path and its tests. Do not let rendered glyphs and the
   wrapper's backward width scan refer to different tables.
5. Patch maximum selection and arrow comparison from 2 to 3 at the audited sites.
6. Guard every original instruction; list all modified ranges in the report.

Alternative if a direct table proves unnecessarily complex: copy a relocated
48-byte label table to `sp+0x130`. There appears to be a 12-byte gap after the
current 36-byte table, before the next buffer at `sp+0x160`. Audit every stack
access before relying on this. The original copy is 32 bytes plus a final
4-byte copy: increasing its loop limit alone can accidentally copy 52 bytes.
Do not expand the stack or overwrite the adjacent buffer casually.

Gate: CPU tests render all four labels through the actual native loop; Type 1–3
output is unchanged; Type 4 has correct glyphs, spacing, coordinates and color;
left/right limits and arrow visibility work at both ends.

## Step 3 — Patch the common loader and audit persistence

1. Change only the footer-index and expected-size constants listed above.
2. Preserve section selection, destination slot 1, allocation, decoding, retry,
   and archive-free behavior.
3. Audit PSP relocation records covering all modified instructions. Use existing
   relocation-aware conventions for any new pointers or jumps. Do not copy a
   relocated instruction into a cave without handling its relocation semantics.
4. Trace callers that supply the saved frame byte, including ELF `0xFBAC`,
   `0x100A0`, `0x1049C`, `0x140CC`, `0x1432C`, `0x36DDC`, and `0x9ECD4`.
5. Trace initialization, accepted settings, cancellation/reload, and save/load
   validation for `saved_settings+0xCF`. If a 0–2 clamp exists elsewhere, patch
   only the demonstrated frame-specific check. Do not change a nearby screen
   mode limit: screen modes still have three values.
6. Establish behavior for old valid saves. Do not promise that a new Type 4 save
   works in an unpatched executable; that program can treat index 3 as its footer.

Gate: guarded patches apply to the expected build stage; existing valid values
remain unchanged; selected value 3 reaches the decoder as section index 3;
save/reload and cancel behavior have either CPU evidence or explicit pending
runtime checks.

## Step 4 — Integrate ISO relocation into the existing builder

1. Add source-frame and destination-layout metadata in the project's existing
   layout conventions. Distinguish original file extent from destination space.
2. Discover the original directory record; validate its current LBA, length,
   record bytes and filename against the known input.
3. Revalidate that the entire reserved destination is zero, sector-aligned,
   within the volume, and disjoint from files, directories, path tables and
   every other planned build write.
4. Produce two planned writes: the relocated archive (with deterministic sector
   padding if included) and the directory-record update. Preserve the original
   archive bytes and all unrelated directory fields.
5. Integrate with `build_iso.py`'s `extra_writes`, overlap checks, outside-region
   hashes, named changed regions, and read-back verification. Do not disable or
   broadly weaken those checks. Use specific names such as `frame_type4` and
   `frame_directory_record`, not the existing artwork-only description.
6. Integrate the EBOOT patch at a documented point compatible with
   `patch_config_text.py`. Confirm the complete pipeline detects cave/patch
   conflicts rather than silently overwriting earlier changes.
7. Re-index the finished candidate ISO. Resolving `/PSP_GAME/USRDIR/FRAME.BIN`
   must return the new LBA and size, and reading that extent must exactly match
   the generated archive.
8. Report hashes, original/new archive sizes, section hashes, directory location,
   destination extent, EBOOT modified ranges, and runtime-validation status.

Gate: ISO size unchanged; all writes read back correctly; only explicitly
declared regions differ; original frame extent is unchanged; unrelated indexed
files retain their locations and sizes.

## Step 5 — Focused automated verification

Suggested test file: `tools/tests/test_frame_type4.py`, plus targeted additions
to `test_config_text.py`. Test behavior and failure guards, not just constants.

- Archive tests from Step 1, including truncated/bad-footer input rejection.
- ISO-directory round-trip, both endian copies, filename/XA preservation, and
  rejection of occupied or overlapping destination space.
- CPU execution of menu selection boundaries, labels and arrow paths for values
  0–3. Assert no reads beyond the four-label table and no neighboring-stack
  corruption if using the stack-copy design.
- Loader tests intercept file I/O and GPU-facing routines while exercising
  native control flow: validate footer index 4, exact-size acceptance/rejection,
  selected section 3, destination slot 1, and archive cleanup.
- Existing config tests and affected build/integrity tests.

Start with `.venv-rr/bin/python -m pytest tools/tests/test_config_text.py
tools/tests/test_frame_type4.py` as a single command after the new test exists.
Then run the repository's appropriate integration checks. Keep results separate
from GPU/runtime evidence.

Exploration hit a host-process crash (exit 132) while attempting Unicorn
execution. Pure Python format checks worked. Determine whether the existing
baseline Unicorn tests run before debugging new code. If they also crash,
record an environment blocker and use a supported test runtime if available;
do not report those tests as passed or replace execution evidence with a
reimplementation of the same logic.

## Step 6 — Disposable runtime candidate and acceptance matrix

Build to a separate candidate filename/work directory/report. Inspect the CLI
arguments first; do not overwrite the user's current translated ISO. Use the
normal full patch pipeline rather than a hand-edited release image.

Use a separate PPSSPP profile or backup/copy of save data for testing. Do not
change the user's active emulator session or overwrite their saves merely to
collect evidence. If no suitable test session is available, leave this gate
pending and hand off the candidate and exact test instructions.

| Scenario | Required observation |
| --- | --- |
| Config selection | Type 1 → 2 → 3 → 4, then back; correct labels and arrows; no value outside 0–3. |
| Normal screen | Black borders with gameplay and UI unobscured. |
| Wide 1 | Existing suppression of frame drawing retained. |
| Wide 2 | Existing scaling behavior retained; visible frame areas black. |
| Existing types | Same artwork and viewport behavior before/after visiting Type 4. |
| Accept/cancel | Matches the game's existing setting semantics. |
| Save and restart | Type 4 survives actual save/load and process restart; do not use only savestates. |
| Old saves/defaults | Existing Type 1–3 values and new-game defaults still work. |
| Transitions | Dungeon, menus, battles, area changes, fades and load screens do not restore artwork unexpectedly. |
| Repeated changes | No texture corruption, missing frame, hang or accumulating memory growth. |
| Memory | Measure loading headroom and repeated load/free behavior in representative heavy scenes. |

Record candidate hashes and screenshots/logs. Distinguish PPSSPP evidence from
real PSP hardware evidence. If hardware is not tested, say so explicitly.

## Definition of done and stop conditions

Implementation is ready for review when guarded asset/EBOOT/ISO changes are
complete, focused tests pass, and a candidate plus verification report exists.
It is runtime-validated only after the matrix has been exercised and results
recorded. Do not publish a release automatically.

Stop and report a specific blocker if the source revision differs, no safe
executable allocation exists, the destination gap is occupied, runtime loading
lacks memory, or persistence rejects value 3 in an untraced path. Preserve the
completed work and evidence. Do not silently substitute a different design,
replace an existing frame type, relax integrity guards, or claim visual success
from static analysis.

Expected handoff: implementation summary, changed-file list, exact test results,
candidate/report paths and hashes, runtime evidence, and any remaining limits.
