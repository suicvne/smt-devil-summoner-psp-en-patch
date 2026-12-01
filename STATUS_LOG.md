# Re-Route Status Log (historical archive)

This file is the chronological, packet-by-packet history of the JPtoEN
Re-Route translation effort. **It is an archive, not a live status** — do
not read it at the start of a task. For the current, audited state of the
translation effort, read `STATUS.md`'s "Current State" section instead.

Read this file only when you need archaeology on a specific past decision
(why an address/offset was chosen, what a prior candidate ISO covered, what
a screenshot showed on a specific date). Use grep/search for the topic or
date you need rather than reading the whole file — it is long by design,
since detail belongs here and brevity belongs in STATUS.md.

Each entry may link to a more detailed writeup in `artifacts/*.md`.

---

## Completed Work

### 2026-06-18 — RR08 static integration build

- Built and byte-verified `/tmp/test_rr08.iso` with RR04–RR07 outputs.
- Output SHA-256: `277f75e66795981f5855c7c2110317efa19d854466f414068090b4f5699c25a2`.
- All 21 EVE locations and 10,204 entries were integrated from the base ISO's
  own EVE extent; no unrelated RR07-fixture changes were imported.
- Runtime is not claimed. Main dialogue, battle dialogue, negotiation speech,
  and negotiation choices all require a human PPSSPP test.
- Handoff: `artifacts/rr08_test_results.md` and
  `artifacts/tools/rr08_iso_build/verification.json`.

### 2026-06-18 — RR08 PPSSPP runtime validation

- Confirmed `/tmp/test_rr08.iso` boots in PPSSPP despite the documented
  `~PSP`-to-ELF executable replacement risk.
- Main NPC dialogue is heavily garbled; battle dialogue renders in the
  upper-left corner; demon negotiation speech does not appear; negotiation
  choices render with incorrect spacing.
- Negotiation selection color works for the choice items that appear.
- Control-code handling is a suspected cause of complete text suppression,
  but no individual control code or causal mechanism has been isolated.
- At the initial living-room prompt, `What will you do` renders far right and
  low, is cleared before the choices appear, and is followed by garbled choice
  text. Whether the clear itself is incorrect still requires a JP-baseline
  comparison.
- RR08 remains open. Screenshots and detailed evidence are recorded in
  `artifacts/rr08_test_results.md` and the machine-readable verification file.

### 2026-06-18 — RR08 minimal diagnostic fixture

- Built and byte-verified `/tmp/test_rr08_diagnostic.iso`; output SHA-256:
  `25f3cec8554e99132495790c1f2237c0cc7d5a2a1dacc9b0d9a4c85671bc6dc6`.
- The first build replaced one incorrectly assumed prompt entry. After the
  runtime trace disproved that mapping, the builder was corrected to replace
  all six exact `>What will you do?` entries with the same 20-byte fixture.
- Recorded exact RR05 cave, extraction, draw, and coordinate-offset trace
  points in `artifacts/rr08_runtime_diagnostics.md`.
- A later cave trace showed the attempted fixture test reached a different
  identical prompt than the single patched entry: `a2=0x5722` (`>W`) then
  `0x2D26` (`ha`), not fixture `0x0C0D` (`AB`).
- This confirms RR05 receives those packed words in intended high-byte/low-byte
  order.
- The corrected fixture visibly rendered its first packed word as `AB`.
  During further debugger progression the prompt disappeared; after many
  `Next` actions, the separate unmodified options appeared with their prior
  corruption. Combined controls prevent attributing the disappearance to any
  individual control.

### 2026-06-18 — RR08 isolated diagnostic profiles

- Built ten separate 20-byte profiles under `/tmp/rr08_diagnostic_profiles`
  for plain `AB`, odd `A`, newline, pause, clear, end, and all four name
  insertion controls.
- Applied every profile to all six identical prompt targets. Repeated `0x8000`
  terminators provide unreachable fixed-width padding without moving pointers.
- Static verification passed fixture readback, SHA-256, deterministic rebuild,
  fixed width, and full-ISO difference scope for every profile; all differences
  are confined to the six target entries.
- No PPSSPP runtime test was performed. Earlier combined-fixture runtime
  observations remain preserved separately.

### 2026-06-19 — RR08 type-8 frame replay candidate

- Reworked RR05 so packed type-8 codes are stored as tagged dialogue cells and
  replayed through `glyph_draw_extended` once per active context per frame.
- Replay uses active row counts, so the existing clear path suppresses stale
  cells without requiring the legacy handle array to be erased.
- Neutralized `glyph_draw_extended` runtime coordinate offsets and changed
  dialogue and RR06 horizontal advance to the 8-pixel type-8 cell width.
- RR06 `s7` color forwarding is unchanged.
- Built and statically verified `/tmp/test_rr08_replay.iso`, SHA-256
  `32b787fd3055174caf031d6218ad926ed278ad3a7ccc26a59f57d71cb124e6ce`.
- No runtime test was performed and no runtime result is claimed. Details are
  in `artifacts/rr08_frame_replay_candidate.md`.

### 2026-06-19 — RR08 frame replay runtime failure and v2 correction

- Runtime of the first replay candidate showed no living-room prompt, an empty
  negotiation text box, and still-incorrect options.
- Static control flow showed active contexts enter the common tail at ELF
  `0x73280`, skipping the first candidate's hook at `0x7327C`.
- Moved the replay hook to `0x73280`.
- An A/B runtime comparison showed RR06 type-8 choices move down/right and clip
  without offset neutralization, so neutralization is retained independently
  of the separate unreplaced first-item renderer.
- Built `/tmp/test_rr08_replay_v4.iso`, SHA-256
  `3384a65382bdafa5a81c360ab7e04c3f19d34f92a8b8d492e36d3049f3912c09`.
- V4 is byte-identical to the tested v2 ISO and passes static verification.

### 2026-06-19 — RR08 shared-tail replay runtime confirmation

- With the replay hook moved to ELF `0x73280`, the main dialogue prompt
  `>What will you do?` persistently rendered from the type-8 atlas.
- Corrupt menu items from a separate legacy glyph texture remained below the
  prompt, confirming an additional menu-item renderer is still unreplaced.
- This observation confirms RR05 per-frame replay only; remaining categories
  are not yet claimed fixed.

### 2026-06-19 — RR08 general dialogue/menu option candidate

- Identified the separate general-option state handler at ELF `0x75E98` and
  its normal printable legacy decode call at ELF `0x76368`.
- Confirmed it reads EVE option-record/result-command pairs directly, so it
  bypasses both RR05's dialogue context and RR06's negotiation renderer.
- Preserved the distinct player-name insertion call at ELF `0x7623C`, all
  control dispatch, RR05 shared-tail replay, RR06 offset neutralization, and
  RR06 `s7` forwarding.
- Added a type-8 direct-draw cave with 8-pixel cell advance, selected/unselected
  color forwarding, runtime-offset neutralization, and a `-1` legacy-handle
  sentinel.
- Built and statically verified `/tmp/test_rr08_general_options.iso`, SHA-256
  `2d46f183728b9b378da4fac48b772e4a9a09eefe309838363548755b34e5bbb8`.
- No runtime test was performed.  Supplied v4 observations and candidate static
  verification are recorded separately in
  `artifacts/rr08_general_options_candidate.md`.
- Runtime acceptance for the initial living-room menu is a two-column layout:
  `Save Progress` / `NET Access` on the first row and `Go outside` /
  `Change Settings` on the second row beneath `>What will you do?`.

### 2026-06-19 — RR08 general dialogue/menu option runtime confirmation

- The tester ran `/tmp/test_rr08_general_options.iso` and reported success.
- The supplied frame shows the expected four readable type-8 options in the
  correct two-column order and placement beneath the still-correct prompt.
- `Save Progress` is white and the other options are gray, confirming color
  forwarding for the selected and unselected rows in this state.
- The corrupt legacy-texture option text is absent from the captured frame.
- The frame does not establish navigation, confirmation/result dispatch,
  teardown, or other general-option menus; those behaviors are not claimed.

### 2026-06-19 — Separate negotiation-restart runtime observation

- After attempting to restart negotiation, the tester reached a dialogue-box
  frame containing only type-8-looking arrow/punctuation fragments rather than
  readable text.
- This is separate from the confirmed general dialogue-option pass and does not
  invalidate it.
- The frame alone does not identify whether the failing negotiation state is
  speech, choices, a special insertion, or control dispatch.  No specific
  renderer or cause is claimed without a trace.

### 2026-06-19 — Negotiation-restart RR05 source trace

- The corrupt restart frame continuously hit RR05's replay draw at runtime
  `0x08943438`, identifying it as dialogue-context replay rather than RR06.
- RR05 cave entry `0x0894303C` received successive `a2` values `0x43`, `0xD3`,
  `0x49`, `0x6C`, `0xB3`, `0x00`, `0xFA`, and `0x7D` in context
  `0x08D6B14C`.  These are individual legacy glyph IDs, not packed RR07 words.
- RR05 interprets each value as `[high-byte, low-byte]`.  The zero high byte is
  suppressed, while low bytes `0x43` and `0x49` are valid type-8 codes for
  `↓` and `!`; values above `0x5F` are rejected by the type-8 range guard.
  This directly explains the observed arrow/punctuation fragments.
- The general-option fix remains independently confirmed.  Negotiation speech
  requires format-aware dispatch between legacy single-cell input and packed
  RR07 input; no negotiation change is included in the current candidate.

### 2026-06-19 — Fixed-message encoding corrected; future work planned

#### Byte-order correction
- Runtime of the first fixed-message ISO showed character pairs reversed:
  "iMtsre !oPuki..." instead of "Mister! Poku is mad at you!"
- Root cause: the RR05 replay draws `s1+0xA8` (code2, low byte) before
  `s1+0xA4` (code1, high byte) for this call path.  The encoder was packing
  `(c1<<8)|c2` but the correct EBOOT pack is `(c2<<8)|c1` so that c1 lands
  in the low byte and is drawn first.
- Fixed in `patch_eboot_fixed_messages.py`.  Rebuilt ISO SHA-256
  `01d4b3c3d9546897c714e6bfbdbda614c8a72df8eec4143cf40838f9bbbf003a`.
- No runtime test of corrected build performed yet.

#### Runtime observations requiring follow-up (filed as future work below)
- Pixie negotiation dialogue "You need something from me, right?" renders as
  "You need something from me, ri" and then locks.  Cause: 32-char dialogue
  box width; text needs a line-break or the box needs widening.
- Poku record 0x48 (and others) show garbled/Japanese text because those
  records are not yet translated and go through the legacy decoder.  The
  display of multiple untranslated lines following record 0x47 also causes
  lock-up when the legacy path does not produce a valid PAUSE/END sequence.

---

## Future work (planned 2026-06-19)

### FW-01 — Translate remaining fixed-message records and fix lock-ups

**Translation and static integration complete as of 2026-09-08; gameplay pending.**
The actual table contains 113 records (`0x00..0x70`), not 128. All are now
translated, replacing 85 old placeholders and covering 25 previously omitted
records. Seven records are native diagnostics and one is a COMP status line.
The build requires full coverage and emits zero stubs. Native PAUSE/END
controls are preserved; all English lines fit within 39 of 40 visible cells.

- Source decoded using regdata section 29's fixed three-byte UTF-8 slots.
- Corrected the earlier "Poku" misreading: ボク means "I".
- Five content/binary tests pass. Combined ISO retains RR12; all differences
  from the preceding RR12 ISO are confined to the fixed-message table.
- Handoff: `artifacts/fixed_messages_complete.md`.
- Runtime validation is bundled with future menu/UI work and ordinary
  gameplay, per the user's preference; no separate negotiation grind.

### FW-02 — Dialogue box line length and wrapping

**Widened as of 2026-06-19.**  Replay cave now iterates 12 rows × 40 cells
(stride 160 bytes) instead of 17 × 30 (stride 120).  Cell array occupies
context+0xA4 to context+0x824, within the 0x8A0-byte context stride.
The Pixie line "You need something from me, right?" (34 chars) now fits on one
line.  Narrower font (FW-06) remains planned for further capacity.

**40-cell translation audit complete as of 2026-06-19.** All 21
`loc_*_EN.txt` files, 10,204 entries, and 24,865 resulting logical lines pass;
the final maximum is 40 cells with zero violations. The 851 inserted breaks
and full verification are recorded in
`artifacts/rr08_40_cell_translation_audit.md`. Two independent ISO builds were
byte-identical. Final ISO SHA-256:
`25b1802cdeed0b195022a3a2c965b71de3805d0ed5f7bd38199c2ad843c35192`.

Remaining action items:
- Runtime-verify that 40-char lines render correctly and that PAUSE/END still
  works after the wider stride.

### FW-03 — Sprite and embedded-text extraction

Some game text is embedded in sprite sheets (MIG format) rather than in the
EVE or EBOOT streams.  To hand-translate those, we need an extraction pipeline.

**Target paths:**
- `JPtoEN_RealReRoute/extracted/sprites/` — raw sprite images (PNG), one per
  MIG section, named by section index and type.
- `JPtoEN_RealReRoute/extracted/text/` — decoded text strings alongside their
  source coordinates/offsets for any text baked into sprite data.

**Action items:**
- Write `JPtoEN_RealReRoute/tools/extract_sprites.py` that reads the datapack
  MIG sections, decodes each sprite layer to a PNG, and records layout metadata
  in a JSON sidecar.
- Document which MIG sections contain embedded readable text (title screens,
  status windows, item names) so they can be targeted for retranslation.
- Extraction is read-only; reinsertion is a separate step (FW-04).

### FW-04 — EBOOT menu-region text reinsertion

**157 strings integrated; static and relocated MIPS tests pass (2026-09-08).
PPSSPP visuals pending.** Fusion, Compendium registration, equipment/status
text, bar drinks/descriptions, and shop/recovery help now use a pointer map
and the native glyph queue. Source: `translated/eboot_menu_ui_EN.json`.
The old Section 1 contains 132 scanner candidates, not 132 safe string records.

- Native renderer: ELF `0x9F67C`; replay: `0x9F300`.
- FFF2 ends a prompt; FFF3 is a line break. Original Japanese data is preserved.
- Corrected RR12's demon ID to `0x08D7489C`; its prior address omitted the
  data segment's relocation base. Native code is now tested after relocation.
- Combined ISO: `/private/tmp/test_rr_menu_ui.iso`, SHA-256
  `7b9308fe870091d464dde28f897f1977420237915a87c1fb9f458ad39f6b0c14`.
- Handoff: `artifacts/menu_ui_integration.md`. Gameplay testing stays bundled.
- Next offline work: FW-03 sprite-text extraction/cataloging. Sprite labels,
  name entry, and other renderers are not covered by this menu batch.

### FW-05 — Top-level `patch_jp_iso.sh` script

The user wants a single command that produces a fully patched ISO from the
source JP ISO, the translated files, and the EBOOT patches.

**Target:** `patch_jp_iso.sh [--iso PATH] [--out PATH]`

**Steps it should perform:**
1. Run `extract_sprites.py` → `JPtoEN_RealReRoute/extracted/sprites/`
2. Run `extract_eboot_text.py` → existing extracted text files (for reference)
3. Apply all EBOOT patches:  
   a. `inject_type8_glyphs.py` (RR04 — glyph atlas)  
   b. `patch_general_options_reroute.py` (RR05+RR06+general options)  
   c. `patch_eboot_fixed_messages.py` (fixed-message records)
4. Encode and patch all EVE translation files (`encode_english_eve.py`)
5. Build and verify final ISO with `build_rr08_test_iso.py`
6. Print SHA-256 of output ISO

**Note:** `build_rr08_test_iso.py` already does steps 3b–5; the shell wrapper
adds steps 1–2 and EBOOT menu-region patch (FW-04) when ready.

### FW-06 — Narrower type-8 font with tighter spacing

The current type-8 glyphs are 8 px wide with no kerning.  A narrower font
(6–7 px) would allow ~40 chars per line instead of 30, significantly reducing
line-break burden for English text.

**Action items:**
- Design new pixel-art glyphs at 6 or 7 px width (monospace) for A–Z, a–z,
  0–9, and the punctuation set currently in section_0008.
- Update `inject_type8_glyphs.py` (RR04) to write the new bitmaps into the
  datapack type-8 atlas.
- Change the 8-pixel x-advance constant in the RR05 replay cave, RR06 cave,
  and general-options cave to the new width (6 or 7).
- Re-test all four dialogue categories after the atlas change.
- Candidate new width: **6 px** (allows 40 chars in a 240 px box).

---

### 2026-06-19 — Fixed-message type-8 re-encoding and translation

- Identified the fixed-message table at EBOOT file `0x1CB09C` (46-byte records,
  ELF `0x1CB01C + override * 0x2E`).  The table uses raw legacy glyph IDs, not
  SJIS sequential codes, so it cannot be decoded by `extract_eboot_text.py`.
- Partial glyph atlas derived from runtime trace of record `0x47` (confirmed
  from screenshot "おじさん！　ポク　おこってるんだからね！"):
  `0x43=お 0x44=か 0x48=こ 0x49=さ 0x51=て 0x56=ね 0x65=ら 0x67=る
   0x6C=ん 0x72=っ 0x7D=ク 0xB3=！ 0xD3=じ 0xD7=だ 0xFA=ポ`.
- Created `translated/eboot_menu_region_EN.txt` combining English translations
  for the 132 menu-region SJIS entries (routing TBD) and `#FIXEDMSG` entries
  for fixed-message records.  Record `0x47` translated as
  "Mister! Poku is mad at you!" with `<PAUSE>`.
- Added `JPtoEN_RealReRoute/tools/patch_eboot_fixed_messages.py`: reads
  `#FIXEDMSG(N)` entries, encodes text as type-8 little-endian words, prepends
  sentinel `0x00FE`, and writes in-place into the EBOOT fixed-message table.
- Modified RR05 cave in `patch_dialogue_reroute.py`:
  - When `context+0x98` is set (fixed-message path), the `bnez legacy` branch
    is replaced with `beqz packed` (fall-through to RR07 when flag clear).
  - New sentinel check: `xori v0, a2, 0x00FE; bnez v0, legacy; sw zero, 0x98(v1);
    j return` — clears the flag on first word and skips it, so subsequent words
    use the type-8 packed path automatically.
  - Cave remains exactly 46 instructions (184 bytes); RR06 boundary unchanged.
- Updated `build_rr08_test_iso.py` to apply the fixed-message patch after the
  cave patches.  Clean build verified; SHA-256
  `b486ed39ceb57b55ca30a42acee8fcbbf8b24f8ea99d34a3b30aff46d406e018`.
- No runtime test performed.  Expected: negotiation restart shows
  "Mister! Poku is mad at you!" in place of the previous Japanese text.

### 2026-06-19 — Negotiation-restart format dispatch candidate

- Identified the producer as `talk_eve_dispatch_tick`'s fixed-message override
  and the captured source as native-endian EBOOT fixed-message record `0x47`,
  not an EVE/RR07 record or dynamically generated text.
- No repository English source owns this fixed-message table.  The candidate
  therefore restores `glyph_texture_decode` for this path, preventing corrupt
  RR07 unpacking while retaining Japanese text.
- Dispatch uses context `+0x98` for native legacy streams and `+0x88` for
  legacy control-code insertions.  It does not rely on `value < 0x100`, because
  valid legacy cells can exceed `0xFF`.
- All 214,548 printable words across the complete RR07 corpus have valid
  nonzero type-8 high bytes; all 36,054 controls remain standalone; zero words
  are ambiguous or invalid under the packed format rules.
- RR05 replay, RR06 offsets/`s7`, and general options are unchanged outside the
  RR05 cave.  Built and statically verified
  `/tmp/test_rr08_negotiation_dispatch.iso`, SHA-256
  `5afc8cf1f8dc11caa44758a6f5f8e4bafc98c0de156a90ca6e6b03d6090ca972`.
- No runtime test was performed.  Static details and supplied human evidence
  are separated in `artifacts/rr08_negotiation_restart_candidate.md`.

### 2026-06-19 — FW-01/FW-02 dialogue widening + fixed-message stubs

#### Dialogue box widened to 40 chars per row
- Changed `build_replay_cave()` in `patch_dialogue_reroute.py`:
  - `addiu $s1,$zero,17` (rows) → `addiu $s1,$zero,12`
  - `addiu $s2,$s2,120` (row stride) → `addiu $s2,$s2,160`
- Cell array: 12 rows × 40 cells × 4 bytes = 1920 bytes at context+0xA4,
  within the 0x8A0-byte context stride (2044 bytes available from 0xA4). ✓
- Row-count array at context+0x38: 12 entries × 4 bytes = 48 bytes; no
  overlap with cell array. ✓
- Built and statically verified `/tmp/test_rr08.iso`, SHA-256
  `9dadd6056ea7602252fd9e2d586de62014795ad54dfd455b6db7b0f23f7e5679`.
- No runtime test performed.  Expected: "You need something from me, right?"
  (34 chars) now fits without clipping; PAUSE/END must be verified.

#### Fixed-message stubs and glyph atlas expansion
- Expanded glyph atlas by inference from sequential kana ordering
  (0x3F=あ..0x43=お confirmed, full aiueo through 0x6C=ん; voiced rows
  0xD3=じ/0xD7=だ confirmed; voiced ba-row 0xDC=ば inferred).
- Added two new translated records:
  - `0x07`: おじさんのいうこと なんでもきくよ！ → "I'll do whatever you say, Mister!"
  - `0x48`: おじちゃんの ばか??!! → "You big dummy, Mister!!"
- Added `--fill-stubs N` argument to `patch_eboot_fixed_messages.py`:
  records 0..N-1 not explicitly translated receive stub "...<PAUSE>".
- Build script now calls `apply_patch(..., fill_stubs=0x80)`, patching
  128 records (3 translated + 125 stubs).  No lock-up possible from any
  record in range 0x00–0x7F.
- Same ISO as widening candidate (both changes in the same build).

### 2026-06-19 — Initial 6 px patched-glyph geometry

- Added shared geometry constants: 8-texel atlas cells remain unchanged while
  patched glyph render width and character advance are both 6 px.
- Added a patched-only EBOOT cave wrapper at file `0x13F240`.  It saves the
  native `glyph_draw_extended` runtime width at VMA `0x088F0154`, installs
  `6.0f` for the draw, and restores the saved width immediately afterward.
  Native renderer call sites remain untouched.
- Routed RR05 replay, both RR06 packed characters, and both general-option
  packed characters through the wrapper.  RR05/RR06 character advances and
  second-character offsets are 6 px; packed general-option and insertion
  advances are 12 px.  RR05 storage remains 40 cells with a 160-byte stride.
- Strengthened static checks for executable zero-filled placement, cave
  non-overlap, wrapper call targets and width restoration, shared advances,
  and declared binary-difference scope.  `inject_type8_glyphs.py` is unchanged,
  so glyph sampling still uses complete 8x12 atlas cells.
- `build_rr08_test_iso.py` passed twice with byte-identical output at
  `/tmp/test_rr08.iso`, SHA-256
  `ccdf446c1079c373fd5a869a01d0ce93c6b6bc987b4581f4725d70f55d77f650`.
- 6 px is an initial tuning value awaiting user visual feedback.  No screenshot
  comparison or runtime visual test was performed.

### 2026-06-19 — Full-width UV with 6 px destination geometry

- Replaced the temporary-runtime-width approach with a patched-only vertex
  adjustment. `glyph_draw_extended` now retains its native `8.0f` width, so
  every patched glyph keeps the complete 8x12 `u..u+8`, `v..v+12` atlas area.
- The shared geometry wrapper is at file `0x13F240` / ELF `0x13F1C0` / VMA
  `0x089431C0`. It sets patched-call state, invokes the native renderer, clears
  the flag immediately on return, and safely skips adjustment on renderer
  early exit.
- The common vertex allocator return is hooked at file `0x2C4C` / ELF
  `0x2BCC`. Its recorder is at file `0x13F300` / ELF `0x13F280` / VMA
  `0x08943280`; flag and vertex-pointer state occupy file `0x13F340..0x13F347`
  / VMA `0x089432C0..0x089432C7`.
- Both compositor variants are handled: ELF `0x2BE0` has destination right-X
  halfwords `+0x0E/+0x22`, while rotated ELF `0x2EC4` uses `+0x10/+0x24`.
  The wrapper subtracts 2 only from the selected pair, producing `x+6` for
  top-right and bottom-right while leaving all UV and vertical fields intact.
- RR05 replay, both RR06 characters, and both general-option characters call
  the geometry wrapper. Atlas width remains 8 texels; character width/advance
  remains 6 px; packed-word advance remains 12 px; RR05 retains 40 cells and
  its 160-byte row stride.
- Static verification passed for both compositor layouts, native 8-texel UV
  extent, destination-only X reduction, state clearing, patched call targets,
  executable zero-filled cave placement/non-overlap, constants, relocation and
  delay-slot targets, and binary differences restricted to declared regions.
- All three patchers passed. `build_rr08_test_iso.py` passed twice with
  byte-identical output. `/tmp/test_rr08.iso` SHA-256:
  `62327a07cd3389e9b7813d7716579b401a604db1313efe06dca8be5915db8aeb`.
- Screenshot comparison and extensive visual testing were intentionally not
  performed. Runtime visual confirmation remains pending.

### 2026-06-20 — RR09 Inserter cursor position analysis

- Static-walked `text_walker_dispatch` (ELF `0x41610`) and the setup-phase
  dispatcher at ELF `0x73DD0` to locate all six inserter handlers.
- Confirmed two-phase architecture: SETUP (ingest, ELF `0x73DD0`) stores
  string pointers into context; RENDER (legacy outer loop ELF ~`0x76000`)
  draws with `glyph_texture_decode` at fixed JP coordinates.
- All six handler ELF addresses confirmed: LNAME `0x73E4C`, FNAME `0x73E70`,
  DNAME `0x73EB8`, DISTRICT `0x73EE0`, CITY `0x73EF4`, NNAME `0x73F38`.
- Jump table at ELF `0x10C308` (36 entries, pre-reloc ELF vaddrs).
- Non-standard calling convention: `t5`=sp, `t7`=return addr, `t8`=context ptr.
- Confirmed that patching setup handlers directly is wrong: the accumulated
  inline x is only available as register `s6` during REPLAY, not at INGEST time.
- Correct approach: intercept inserter codes in the INGEST CAVE and store
  English glyph codes directly into `ctx+0xA4` tagged-cells array.
- Artifact: `artifacts/rr09_inserter_cursor_analysis.md`

### 2026-06-20 — RR10 FNAME/LNAME name injection via ingest cave

- Added LNAME (`0x8006`) and FNAME (`0x8007`) intercepts to the ingest cave
  (`build_cave()` in `patch_dialogue_reroute.py`).
- Five-instruction delay-slot-optimized check at cave entry branches to name
  handler at file `0x13F174` / ELF `0x13F0F4`.
- Name handler writes type-11 glyph codes directly into `s1+0xA4` tagged-cells
  array, advances `col_counts[row]` by N−1 (outer loop adds the final +1),
  and returns to `RETURN_ELF` — bypassing the legacy JP name renderer entirely.
- LNAME = "Kazuha": codes (21,37,62,57,44,37). FNAME = "Kyoji": codes (21,61,51,46,45).
- Cave remains exactly 46 instructions (184 bytes); name handler is 34
  instructions (136 bytes) within the 192-byte budget at that location.
- All 14 static verification checks pass; ISO builds clean.
- Runtime not yet triggered (no FNAME/LNAME control code encountered in testing).

### 2026-06-24 — RR11 DISTRICT/CITY inserter patch

- Investigated BSS architecture: DISTRICT (ELF `0x3F6D1A`) and CITY (ELF
  `0x3F6D14`) are runtime-populated BSS addresses holding SJIS sequential
  uint16 codes set by area-transition game code. Static analysis cannot
  determine their values without a runtime trace.
- Implemented via the same ingest-cave intercept pattern as RR10: 5 additional
  instructions in `build_cave()` detect `a2 == 0x801B` (DISTRICT) and
  `0x801C` (CITY) using the delay-slot trick, branching to a new `DC_HANDLER`
  block.
- `NAME_HANDLER_FILE` shifted from `0x13F174` to `0x13F188` (+20 bytes) to
  accommodate the 5 extra cave instructions. All existing handler code was
  regenerated at the new address; both addresses are in zero-filled executable
  space.
- New `build_dc_handler()` added to `patch_dialogue_reroute.py`:
  - `city_handler` at file `0x13F640` / ELF `0x13F5C0` / VMA `0x089435C0`:
    writes "Tokyo" (5 codes: T=30 o=51 k=47 y=61 o=51) to tagged-cells array.
  - `district_handler` at file `0x13F680` / ELF `0x13F600` / VMA `0x08943600`:
    writes "Katsushika" (10 codes) to tagged-cells array.
- `patch_negotiation_reroute.py` updated to include `DC_HANDLER_FILE` in its
  allowed-regions set.
- All 15+ static verification checks pass. ISO build SHA-256:
  `785e8630ff6b6ee61b1b5bf06e4bb2041efa39cbd51fb3fbf0f8e16bf1152823`.
- Runtime not yet triggered. DISTRICT is hardcoded as "Katsushika" (correct for
  early game; future work adds dynamic lookup once SJIS sequential codes are
  captured at runtime). CITY is hardcoded as "Tokyo" (correct for entire game).
- Artifact: `artifacts/rr11_district_city_patch.md`

### 2026-07-16 — RR14 dynamic player-name inserters (static complete)

- Decision (user): single player name, ≤8 chars, stored in the native NNAME
  buffer (ELF `0x3F6D04`); `<FNAME>`/`<LNAME>`/`<NNAME>` all render it.
  No hardcoded player names; no save-layout changes; packing rejected.
- Extended `rr11_setup_inject` with a 5-way a1 dispatch and a
  `write_player_name` loop: reads up to 8 uint16 legacy codes at VMA
  `0x08BFAD04`, stops at zero, converts digits (identity), a–z (+26,
  confirmed code range 0x0B–0x24), A–Z (−26, hypothesis 0x25–0x3E),
  skips kana, writes tagged cells at the last active row.
- Jump-table slots 6/7/35 (0x8006/0x8007/0x8023) redirected to the RR11
  skip stub; original entries (0x73E4C/0x73E70/0x73F38) verified in source.
- RR10's inert ingest-cave handler intentionally left in place (unreachable)
  to keep this build's diff vs. the runtime-confirmed RR11 build minimal;
  removal is a post-runtime-confirm cleanup.
- All static checks pass in all three patchers; two ISO builds byte-identical.
  `/tmp/test_rr08.iso` SHA-256
  `b1eacf2abc102ed6bcf0244c82b27300d1f2a64c9085557eaaeff0bb744950cb`.
- Runtime test plan in `artifacts/rr14_dynamic_name_inserters.md` § 6:
  enter a CAPS name on the JP entry screen, hit FNAME/LNAME/NNAME dialogue,
  confirm English rendering. Lowercase awaits RR15 (entry screen).

### 2026-09-08 — RR12 static source resolved and English candidate built

- Found the writer missed by the direct-store search: the regdata loader's
  section-pointer loop stores through `s1` at ELF `0x14BB8`. Global
  `0x2F8554` is regdata section 6, not an unresolved EVE-script allocation.
- Extracted all 319 eight-byte name slots using section 29's native UTF-8
  character table and 16-byte archive alignment. IDs match the original
  `sub_74360` resolver (Pixie 0x7A, Jack Frost 0x78).
- Added an isolated RR12 setup-handler patch and candidate English catalog
  covering 306 named slots. Five native dynamic slots and eight reserved
  boss slots retain the explicit `??` fallback; terminology variants are
  documented as candidate project spellings.
- Preserved the pre-existing RR16/17 player/place-handler changes. New demon
  insertion checks both native row bounds and remaining column capacity.
- All 21 files / 10,204 entries pass the 40-cell width audit with the longest
  demon-name allowance increased from 8 to 16; no source-text edits needed.
- Unicorn executes every catalog ID plus invalid IDs and row/column edges;
  original archive accessor and name resolver also pass execution checks.
- Built `/tmp/test_rr12_dname.iso`, SHA-256
  `2de66b3870a110aaf87908117a04bbf2a94a391a1f5c9dbda124726cf04d28f2`.
  Static verification passes; PPSSPP rendering remains untested.
- Handoff: `artifacts/rr12_dname_patch.md`; build report:
  `artifacts/tools/rr12_dname/verification.json`.

### 2026-09-08 — Full fixed-message translation bundled with RR12

- Translated all 113 native fixed-message records with source comments and a
  raw-word manifest. Removed 85 placeholders and covered another 25 records
  beyond the previous build's `0x58` cutoff.
- Fixed shared UTF-8 character indexing to account for NUL-padded two-byte
  symbols. Confirmed all 319 RR12 source name records remain unchanged.
- Added full-coverage build requirements and bounded, independently decoded
  fixed-message verification. Five tests pass; all source PAUSE/END controls
  remain intact, all records remain 46 bytes, maximum English width 39 cells.
- Built `/tmp/test_rr12_fixed_messages.iso`, SHA-256
  `318a3f47643752f5a29aac758770e8723994e3341a46c6310331249e26b1bf7e`.
  Exactly 3,784 changed bytes versus the previous RR12 ISO, all within the
  fixed-message table; every other ISO byte is identical.
- Gameplay testing remains pending and will be bundled with other changes.
  Next implementation target: existing menu/fusion/UI translations (FW-04).

### 2026-09-08 — Menu/UI integration and RR12 relocation correction

- Integrated 157 source-checked menu strings through the native queue.
- Fixed RR12's data-segment base omission; ID reads now match relocated
  original instructions. All 15 menu/name/fixed-message tests pass.
- Built `/private/tmp/test_rr_menu_ui.iso`; only 4,592 bytes differ from the
  previous fixed-message ISO, all in declared EBOOT patch regions.
- Gameplay checks remain bundled with ordinary progress. Sprite extraction
  already exists; the user owns manual edits. The 2026-09-09 screenshots
  exposed additional menu renderers; see the next handoff. Earlier handoff:
  `artifacts/menu_ui_integration.md`.

### 2026-09-09 — Missing title/command help and shop choices

- Corrected the earlier menu coverage claim: the 157-string queued layer did
  not handle command help, title help, or persistent shop choices. The supplied
  screenshot confirms “Buy items” from that layer, with other paths still JP.
- Added 65 source-checked translations: 52 command/help records, six title
  descriptions, and seven item/MAG shop choices. Their native loops now route
  tagged Latin characters through the existing glyph helpers. Sprite files
  remain untouched; manual sprite editing belongs to the user.
- All 12 menu execution/regression tests pass. Original native fallback,
  title fade, shop color, record bounds, and clearing are covered.
- Built `/private/tmp/test_rr_menu_help.iso`, SHA-256
  `eb90b6a8d0f33902c7da6d47b36c112f24fd38fd3e031857689225459e04e7a5`.
  Exactly 4,343 bytes differ from the previous menu ISO, confined to the new
  EBOOT/regdata records and hooks. EVE, datapack, and other bytes are identical.
- PPSSPP visual confirmation is pending, to be combined with normal play.
  Remaining menus include other shop families, actual item/spell descriptions,
  and five help records needing dynamic names, confirmation layout, or a
  button-icon identification. Do not call the entire menu effort complete.
- Handoff: `artifacts/menu_help_integration.md`; report:
  `artifacts/tools/menu_help/verification.json`.

### 2026-09-09 — User gameplay review and continuation handoff

This review updates the preceding candidate's runtime status: specific screens
are now visually confirmed; the entire menu/UI effort is not complete.
Current test ISO remains `/tmp/test_rr_menu_help.iso` (same file as
`/private/tmp/test_rr_menu_help.iso`), SHA-256
`eb90b6a8d0f33902c7da6d47b36c112f24fd38fd3e031857689225459e04e7a5`.
No implementation or ISO changes were made during this review. This entry
records findings and decisions for the next context.

#### Confirmed by the user

- Main command help looks good overall. The Formation screen displays its
  English heading and description, but shows a wonky lowercase `r` and
  uneven spacing. The root cause (glyph shape, bearing, advance, or letter-pair
  spacing) is not yet established; investigate the shared English renderer.
- The photographed item shop displays Buy / Sell / Equip / Leave correctly,
  with the selected Buy option highlighted, and the English “Buy items” help.
  This validates that shop's top-level screen, not every shop or submenu.
- The user saw the new title text and disliked “Start anew. Choose a difficulty
  first.” Wording needs editorial review. “Choose a difficulty and start a new
  game.” was suggested, not approved or applied by the agent.

#### Outstanding work, including screenshot findings

1. **Street interaction prompt:** when offered a chance to talk to someone,
   the Yes/No prompt remains Japanese and appears to contain malformed glyphs.
   Trace its text source and renderer before assuming this is only missing
   translation. Evidence: screenshot 11.06.19.
2. **Items/equipment/spells:** actual list names, categories, target information,
   and effect descriptions still need coverage. The shop purchase screenshot
   shows Japanese names and both description lines (11.05.00).
3. **Configuration:** row labels, setting values (including map orientation
   and message speeds), and button descriptions remain partly Japanese.
   The screenshot 11.02.20 identifies the triangle-button help previously
   deferred as section 14 record 45 / glyph 0x0671. Confirm the code-to-icon
   mapping when implementing. Preserve native button artwork with English
   text alongside; an editable token such as <TRIANGLE> is a possible mechanism,
   not an implemented feature. Check the additional button shortcut hint too.
4. **Goumaden and other service menus:** the Goumaden introductory prompt is
   English but its choices are JP: two-/three-demon fusion, symbol guide,
   fusion search, status, and demon compendium (11.07.54). Audit deeper screens
   and the remaining recovery/bar/other shop families as well.
5. **Fusion chart and legend:** race names in row/column headings and result
   cells remain Japanese; the symbol legend also retains JP explanations.
   The English chart title overflows its blue box and has visible spacing or
   overlap issues (11.08.22 and 11.08.31). See the firm layout decision below.
6. **Other confirmations/dynamic text:** section 14 records 11/17 still need
   Yes/No layout work; records 15/55 need dynamic item/demon-name support.
   Verify player/demon/place insertions through ordinary gameplay, and resolve
   the RR12 dynamic/reserved slots currently showing `??` where appropriate.
   English name-entry support remains unfinished. Do not regress existing
   player-name or place-name patches.
7. **Font and editorial polish:** investigate shared spacing, especially `r`,
   and screen-specific clipping; let the user review and tweak English prose.
8. **Embedded sprite text:** extraction already exists. The user owns manual
   sprite edits; do not edit sprites for them. Identified statusw targets:
   0004, 0006, 0007, 0008, 0009, 0014, 0019; optional 0018. Datapack 0002 needs
   a usage map. Later reinsertion/verification must incorporate the user's work.
9. **Full-game QA:** the 21 EVE files / 10,204 entries are integrated, not all
   runtime-verified. Continue checks for dialogue, battles, negotiations, later
   areas, missing text, controls, and overflow as normal play progresses.

#### Decisions and working preferences

- **Fusion chart abbreviations are required.** Use consistent, distinguishable
  English race abbreviations in the chart headings and result cells. Provide
  an abbreviation-to-full-name key in the translation's distribution README.
  Exact abbreviations remain to be selected against the race terminology and
  measured cell widths. Do not try to fit full names into the existing cells.
  A separate full-name display in game was only an earlier suggestion, not a
  user requirement. The user's comment about a similar manual key was an
  expectation, not verified evidence about the original manual.
- Keep original button glyphs and render English alongside them.
- Preserve the user's editorial control. Editable menu prose is in
  `translated/menu_help_EN.json` and `translated/eboot_menu_ui_EN.json` (`en`
  fields); fixed messages are in Section 2 of `translated/eboot_menu_region_EN.txt`;
  dialogue is in `translated/loc_*_EN.txt`. Preserve source metadata and control
  tokens. Current help-record limit is 41 characters including spaces/newlines;
  current shop-choice limit is 15. These are implementation limits, not reasons
  to silently rewrite the user's wording. Review current files before editing,
  because the user may change or commit text independently.
- Combine runtime/name/negotiation checks with other normal gameplay. Do not
  ask for isolated negotiation grinding or repeat the obsolete RR12 memory-read
  request; the static section-pointer writer was already resolved.
- The review was discussion-only. The user then authorized recording it in
  status and requested a brief continuation prompt; implementation resumes
  when requested in the next context.
- Suggested implementation order (assistant recommendation, not a fixed user
  mandate): malformed street prompt, item/equipment text, Goumaden/config
  including chart abbreviations and README key, then shared font polish.
  Refer to `artifacts/menu_help_integration.md` for code locations, rebuild
  command, and the 12 passing menu CPU tests; screenshots provide additional,
  narrowly scoped runtime evidence beyond those tests.

#### Review addendum — compass and overworld location text

The user supplied three more screenshots showing untranslated location UI:

- **Compass panel:** location label `矢来銀座` beneath the W/N/E compass
  (screenshot 2026-09-09 11.09.50). The compass direction letters themselves
  are already English.
- **Overworld banner:** city/district label `平崎市　矢来区`
  (screenshot 11.10.05).
- **Overworld destination list:** `朝日区`, `臨海公園`, `笠置山`, and `矢来区`,
  including the selected destination's yellow highlight (screenshot 11.10.19).

Add these to the remaining UI coverage audit. Their storage/rendering paths
have not been traced during this review: screenshots alone do not establish
whether the labels are strings assembled from font glyphs or text baked into
sprite images. Verify each source before assigning implementation work.

**Ownership:** any complete labels baked into sprites are the user's manual
editing work. Identify the precise assets and record them for the user; do
not edit them. Text rendered from strings remains translation/renderer work
for the agent. Use consistent location terminology across compass, overworld,
destination lists, and dialogue, and check available widths and highlight
colors. Existing dialogue place-name insertion support does not establish
coverage of these separate UI displays.

This addendum only updates status; no assets, translation strings, code, or
ISO were changed. The previous continuation prompt still applies, with these
compass/overworld findings included in the status handoff.

### Implementation continuation — street, item help, Goumaden/config (2026-09-09)

Resumed from the preceding **User gameplay review and continuation handoff**,
including its compass/overworld addendum. That handoff and the user's local edits
are preserved. The new candidate is `/tmp/test_rr_ui_continuation.iso`, SHA-256
`ab3858f93d6f2d0f31e4fded7506df8e7ee2b0b8545c1bbdb66d44153ac73ba7`.
The prior `/tmp/test_rr_menu_help.iso` remains untouched. No PPSSPP session was
run for this batch; the earlier user-confirmed runtime results are not expanded.

Implemented and CPU-verified:

- Street “Someone is here. Talk?” / Yes / No, with native registration, selected
  color and clearing. The malformed JP text used kana atlas cells already
  replaced by type-11 punctuation; this was not an EVE/options encoding fault.
- 192 item/equipment help records and 20 spell help records. Names are **still
  untranslated**, and 330 other item/spell help slots remain deferred (including
  empty/reserved slots). Source extraction is now reproducible with
  `tools/extract_item_help.py`; sections 4/5 use 104-byte records and one-based IDs.
- Config triangle help with the original `0x0671` artwork, plus 27 source records
  covering row labels, shortcuts, orientation, speed, screen/frame values and
  the save-deletion menu hint. No settings/input/save actions were changed.
- 63 Goumaden/service choice records. Its font is `unit_pack.bin` section 0,
  type `0x59`, a custom palette-first 4bpp atlas; no texture was changed. The
  unexplained choice slot 8 containing `0x96DF` is preserved for later tracing.
- All 43 race abbreviations in fusion heading/result tables, with a required
  matching key in `distribution/README.md`. Special-result symbols stay native.
- Four chart titles shortened to fit the measured 116px native blue box; exact
  native selector/quad bounds tested. Only these four existing prose entries
  changed. The title-screen sentence the user disliked remains for their review.

Validation: **31 regression tests pass**, plus **18 UI CPU execution checks
against the final ISO's combined EBOOT/regdata**. Relative to the old candidate,
only EBOOT (5129 changed bytes) and regdata (13466) differ. EVE, datapack and all
other ISO regions are byte-identical. No sprites were edited or reinserted;
no existing translation edits were overwritten. `OPENCODE_AUDIT.md` and `tmp.py`
were already untracked and remain untouched.

Font finding: original `r`/`m` bounding boxes overlap by 3px in “Formation,”
including 6 overlapping ink pixels; `m`/`a` shares another ink pixel. This
supports a shared advance/bearing issue. Glyph artwork and global advances are
unchanged pending a coordinated width/layout pass, not an isolated `r` redraw.

Full evidence, addresses, editable catalog locations, rebuild details and one
bundled street/shop/Goumaden/config gameplay checklist are in
[artifacts/ui_continuation_integration.md](artifacts/ui_continuation_integration.md).
The previous `artifacts/menu_help_integration.md` links forward to it.

**Next:** actual item/equipment/spell list names and remaining descriptions,
category/target text outside help, then the symbol legend/deeper service screens
and remaining config hints. Preserve the original remaining list: help 11/17
Yes/No layout, 15/55 dynamic insertion, RR12 reserved/dynamic names, name entry,
compass/overworld source tracing, sprite ownership/usage mapping, shared font
polish, title editorial review and full-game QA. Bundle runtime checks with
normal play; do not request negotiation grinding.


### 2026-09-09 — Candidate sprite workflow and corrected reinsertion readiness

The user requested sprites alongside editable translations, grouped by source
file, with automatic reinsertion after text. This is now implemented. Earlier
notes saying sprite extraction/replacement tools existed did **not** establish
pixel-safe replacement or integration with the RR builder; those readiness
claims were incomplete.

- Extracted 45 PNG sheets from the English font-metrics candidate into
  `translated/sprites/`: `datapack/` (17), `statusw/` (22), and `eve_files/` (6).
  `manifest.json` records original ISO paths, source section hashes/offsets,
  canvas dimensions and PNG/RGBA baselines. Existing legacy extraction remains
  untouched. This covers the MIG sheets in these three archives, not all game
  graphics. Non-MIG sections and the custom unit_pack 4bpp atlas remain deferred.
- Added `tools/sprite_pipeline.py extract --iso ...`; extraction never overwrites
  an existing sprite-edit directory. Export newer candidate references to a
  separate folder. PNG artwork remains the user's manual editing work.
- Fixed `scripts/mig.py replace`: the previous whole-sheet RGB quantizer changed
  10,955 visible pixels (and one alpha value) on an unchanged statusw section-7
  roundtrip. Replacement now retains the original palette/indices for unedited
  pixels, converts only edited pixels to the closest original RGBA color, and
  preserves all wrapper, palette and hidden padding bytes.
- The normal `tools/build_rr08_test_iso.py` automatically reads
  `translated/sprites` after all text/font patches. It overlays only edited MIG
  sections onto the newly patched archives and now writes/verifies statusw as
  well. Unedited PNGs cannot revert fresh text/font data. Changed dimensions,
  missing/unmapped PNGs, stale edited templates and measured font-atlas changes
  are rejected. Every imported PNG and palette mapping count appears in the
  build report. `--sprites-dir` selects an alternate exported edit folder.
- Validation: all 45 real MIG sheets roundtrip byte-identically, including both
  RGBA8888 and RGBA5551 palettes. Eight regression tests pass, covering pixel
  edits/padding, palette preservation, extraction protection, stale templates,
  and a full build with temporary one-pixel edits in all three archives. The
  edited test ISO differs from its no-edit counterpart in exactly three bytes,
  with identical EBOOT/text patches. Synthetic edits were confined to temporary
  test folders; no user artwork was edited.
- Built `/tmp/test_rr_sprite_pipeline_20260909.iso`, SHA-256
  `576c27223e505687524cfe24222f285f09dc24c8c307f381a5169b91bf1b3108`.
  It is byte-identical to `/tmp/test_rr_latin_metrics_20260909.iso` because the
  exported PNGs are unedited. Existing candidates were not overwritten. This
  provides a pipeline check, not additional PPSSPP gameplay verification.
- Exact editing/rebuild/refresh instructions: `translated/sprites/README.md`.
  Evidence: `artifacts/tools/sprite_pipeline_build/verification.json` and
  `sprite_tests.txt`. The earlier font candidate's known pixel-budget overflows
  are unchanged; its explicit diagnostic build flag remains necessary.

Location-source finding from the user's compass screenshot: `矢来銀座`
(**Yarai Ginza**) occurs as little-endian native glyph codes
`029C 020D 02C2 02C3` at original EBOOT **file offset 0x17DA02**. This identifies
an exact text source; the compass consumer/drawing path still needs confirming.
It is not yet translated and has not been assigned as a manual sprite-edit
asset. Overworld city/district banners and destination lists still need tracing.

User screenshots visually confirmed Formation/help spacing and generally good
configuration labels for the metric candidate. The ordinary `Message` label has
a leading space inherited from the shared `Battle Message` substring; record it
as pending layout cleanup. Battle, negotiation, save/reload and longer gameplay
checks remain pending and should be combined with normal play.


### 2026-09-09 — Sprite publication policy

User clarification: dumped and modified sprite artwork must not be published;
only patches may be distributed. Editable text translations may stay in Git.
`translated/sprites/` is therefore a local, ignored working directory, with only
its README retained as trackable documentation. Its PNGs and extraction
manifest are not source-controlled. New checkouts run the documented candidate
extraction to populate the directory; both building and extraction permit the
README-only case, so a new checkout can first build a candidate for extraction.

Ignore rules also cover known legacy sprite dumps, MIG sections, sprite archive
copies and font previews. Already-tracked matching assets are removed from the
index with local files preserved. This does not remove assets from existing Git
history, which must be addressed separately before publishing that history.
Screenshots/documentation and editable text are outside this sprite-dump cleanup.
Sprite-specific patch export/import is still pending; the current pipeline
creates local test ISOs, not publishable sprite packages.


### 2026-09-09 — Live item names and remaining help candidate

- Built `/tmp/test_rr_live_text_20260909.iso`, SHA-256
  `728b8656572f9ecdbba835fdd87c9e28144ed60e7e9f0aa7defdfd49a74b7575`.
  Required builder includes local sprites; all 45 were unedited at build time.
- Added 90 item/equipment names through source-confirmed wrappers ELF
  `0x80034`/`0x92DC4`, preserving native records for other consumers. This does
  **not** cover spell names or all inventory/list renderers.
- Added 245 help records (64 item, 181 spell/skill), preserving all 213 existing
  catalog entries exactly. Fixed extraction of trailing native blank lines.
  Actual item/spell help coverage: 457 translated, 19 real untranslated,
  61 reserved and 5 native-undecided slots. Do not count reserved slots as work.
- 39 regression tests and 24 final-ISO CPU tests pass. Final readback verifies
  every item/spell name remains native and every reserved help record unchanged.
  All 21 existing pixel exceptions are identical to baseline; new names use a
  strict 120px full-quad bound and new help retains 84-byte storage.
- Baseline differences: EBOOT 1,388 bytes; regdata 17,379 bytes. Font/datapack,
  EVE, statusw and all other ISO regions are identical. No font/metric edits.
- Compass source sits at +2 in the 32-byte record starting file `0x17DA00`;
  **consumer still unconfirmed, no compass patch**. Banner/destinations, service
  legend/config hints, help 11/17 and 15/55, and RR12 dynamic IDs 256–260 remain
  open. Reserved RR12 IDs 305/313–319 were not filled with invented names.
- Exact remaining IDs, allocations, editable sources, evidence and ordinary-play
  checklist: [artifacts/live_text_20260909.md](artifacts/live_text_20260909.md).
  No commit/publish by this session; concurrent user commits and preview-tool
  edits were preserved. PPSSPP gameplay is still pending.


### 2026-09-09 — User gameplay findings: locations, negotiation, COMP enemy text

User review follows testing of `/tmp/test_rr_live_text_20260909.iso`. These are
specific runtime findings, not confirmation of complete coverage. The user
requested discussion only, then authorized this STATUS update; no implementation,
translation, font, sprite or ISO changes are included in this review.

- **Location label remains untranslated (confirmed).** Screenshot
  `Screenshot 2026-09-09 at 1.18.18 PM.png` shows `矢来銀座` (Yarai Ginza).
  The preceding candidate did not patch this renderer. Its source offset is
  known, but the compass consumer remains unconfirmed. City/district banners
  and destination lists also remain outstanding; do not imply the location
  work was delivered or classify the labels as baked artwork without tracing.
- **Negotiation options show mixed English/Japanese and a stray glyph
  (confirmed visual defect; regression status unconfirmed).** Screenshot
  `Screenshot 2026-09-09 at 1.19.19 PM.png` shows the prompt “Mister, who are
  you?”, English options “I will not tell you” and “It does not matter”, a
  Japanese upper-right option, and a lone `平` at lower left. The user suspects
  one option may have regressed but is unsure. Trace each option's source,
  renderer and any player/place-name insertion. Compare the same prompt with
  the prior candidate before calling it a new regression. Byte-identical EVE
  and font data narrow the investigation but do not exclude interactions with
  executable patches. Do not infer the intended lower-left text from this image.
- **COMP enemy information/message text remains untranslated (new confirmed
  coverage gap).** Screenshot `Screenshot 2026-09-09 at 1.20.07 PM.png` shows
  an English `ENEMY` heading above Japanese text beginning `逃げるが勝ち`, with
  punctuation-like marks following it. The heading being English does not
  establish coverage of the body. Identify the actual source record/table and
  its display consumer separately from negotiation choices, item/spell help,
  and previously translated fixed messages. Determine whether the trailing
  marks are native punctuation or a rendering defect from source/runtime
  evidence; the screenshot alone does not settle this. No exact sprite asset
  or text renderer has yet been identified for this body text.

Coverage clarification: the last implementation delivered 90 item/equipment
names through two verified wrappers and 245 help records. It did not deliver
location translation, spell-list names, a negotiation fix, or complete COMP
enemy text. Passing static/CPU tests cover their stated paths and do not override
these gameplay findings. Treat these three visible issues as explicit follow-up
work when implementation resumes. Keep battle/negotiation checks bundled with
ordinary play; do not request isolated grinding. Preserve existing user prose,
font metrics and manual sprite ownership.


### 2026-09-09 — Inventory names missing; shop descriptions corrupted

Additional user gameplay findings for the live-text candidate. Documentation
only: the user's discussion-only boundary remains active; no code, translations,
artwork or ISO changes accompany this entry.

- **Inventory item/equipment names remain Japanese (confirmed).** Screenshot
  `Screenshot 2026-09-09 at 1.20.28 PM.png` shows the selected Randall Knife
  (`ランドールナイフ`), Jambiya (`ジャンビーヤ`), Lady Smith, Desert Eagle and
  normal ammunition in Japanese. Randall Knife and Jambiya are already in the
  new name catalog, so their inventory rendering is an uncovered consumer,
  not simply missing English entries. The upper description panel is blank
  in this frame; establish its expected display state before assigning a cause.
- **Some shop names display correctly, but coverage is incomplete (confirmed).**
  Screenshot `Screenshot 2026-09-09 at 1.21.37 PM.png` shows Medicine,
  Dis-Stone, Dis-Paralyze, Dis-Poison, Dis-Charm and Revival Charm in English.
  The same list still contains Japanese `金丹`. This confirms only the visible
  names in that shop, not all 90 entries, other shops or inventory consumers.
- **Shop descriptions are severely corrupted (confirmed runtime failure).**
  In the same screenshot, Medicine is selected and the upper description panel
  contains scattered oversized symbols, tile fragments and Japanese-looking
  glyphs instead of readable help. The user reports descriptions are totally
  broken. This is not ordinary clipping or one of the accepted font-budget
  exceptions. The new Medicine description modifies shared regdata, whereas
  the tested help path was ELF `0x3D610`; that test does not establish that this
  shop uses the same consumer. Investigate the shop's actual description path
  and whether it interprets tagged Latin words as native glyph IDs. This is a
  hypothesis, not a confirmed root cause. Trace every consumer of modified
  description records before applying any further shared-data changes.

**Acceptance correction:** the candidate fails the shop-description gameplay
check and does not meet the intended playable-candidate standard. The 245 added
help records and 457 total translated item/spell records describe catalog/binary
integration only, not working display across screens. Passing the 39 isolated
regression tests and 24 final-ISO CPU tests did not cover this failing consumer.
Do not cite those passes as proof that descriptions work, or suggest more general
play is needed to establish this already-visible failure. Shop descriptions
must be repaired and tested through their actual runtime path when implementation
resumes; inventory names require separate coverage. Preserve the working visible
shop names and existing font artwork/metrics. Keep the negotiation regression
question separate: its regression status is still unconfirmed.

### 2026-09-09 — Shop description repair and separate inventory name consumers

Built `/tmp/test_rr_live_text_repair_20260909.iso`, SHA-256
`db2b5e820d2b31a3781fee9c488e2ed1335ed5799785647d46224ab29253fd8a`.
The previous candidate's gameplay failure is preserved; this replacement has
CPU evidence but **no PPSSPP visual acceptance**.

- Traced the actual shop description path `0x92E7C -> 0x9F89C -> 0x9EEA8`.
  Reproduced Medicine's tagged English being queued as native-atlas glyphs from
  the broken ISO. Added tagged queue handling at `0x9F940`, retaining native
  controls/fallback, coordinates, colors and clear/replay. Added the separate
  inventory description hook at `0x3EBF8` (`0x3EB54` loop).
- Connected four inventory/equipment name loops (`0x30BE8`, `0x39610`,
  `0x48518`, `0x2EF38`) to the existing catalog. All 91 names execute through
  these loops in tests; native name records remain unchanged. Added Golden
  Pill for the user's 金丹 finding, preserving all previous English names.
  Existing working shop wrappers are retained; spell names remain open.
- 45 regression tests and 29 final-ISO CPU tests pass. All 21 pixel exceptions
  match the preceding report exactly. Strict storage/source/relocation/cave
  guards remain active. 45 local sprite sheets were checked, none changed.
  No font artwork, advances, bearings or sprite artwork was edited.
- Negotiation source trace separates EVE text from controls 0x8016 (native
  葛葉キョウジ) and 0x8015 (three-cell dynamic BSS buffer), both drawn through
  `0xAB3AC`. The same controlled four-option fixture is identical across
  baseline, broken and repaired ISOs. This does not replay the user's saved
  prompt; **regression status remains unconfirmed**, and no negotiation fix
  is claimed. Unchanged EVE/font bytes alone were not used as proof.
- COMP text is section 19 message 257, body at regdata `0x2EAEE`; pointer setup
  `0x6C0F8`, parser `0x6C26C`, separate queue `0x6BFD4`, replay `0x6C028`.
  Source dots alternate with timing control 0x8010. Body translation and
  control-aware rendering remain open, separately from negotiation/help.
- Compass consumer confirmed: file `0x17DA02` -> eight-byte copy at `0x16354`
  -> BSS -> four-cell loop `0x1670C`. Full “Yarai Ginza” needs a 90px quad span
  versus the native four-cell 64px span with unchanged metrics. No unsafe
  in-record replacement or width exception was added. Compass layout work,
  city/district banner sources and destination-list tracing remain open;
  they are not classified as sprite artwork without evidence.
- Integration counts stay 457 translated / 19 real untranslated / 61 reserved /
  5 native-undecided help records. Retain service/config, fusion-symbol
  explanations, section 14 confirmations 11/17 and dynamic 15/55, RR12 dynamic
  IDs 256–260 and legitimately reserved entries, plus prior full-game gaps.

Exact allocations, source/control traces, coverage limits, preserved bytes and
bundled shop/inventory/ordinary-play checklist:
[artifacts/live_text_repair_20260909.md](artifacts/live_text_repair_20260909.md).
Concurrent user staging and commits were left intact. This session did not stage, commit or
publish. Battle/negotiation checks stay bundled with normal play.

### 2026-09-09 — Repair candidate gameplay: shop improvement, name catalog gaps

User supplied screenshots at 13:46:06, 13:46:17, 13:46:42 and 13:47:33,
following the repair candidate, and reports the shop looks OK so far.
This adds narrowly scoped runtime evidence to the preceding CPU-only handoff.

- Medicine's shop description now visibly reads “Heal one ally / Restore a
  little HP.” The earlier oversized symbols/tile fragments are absent in this
  frame. Golden Pill and the other visible shop names are English. This
  confirms this Medicine panel and visible list, not every shop record or flow.
- Randall Knife and Jambiya visibly render in inventory; Randall Knife also
  renders on the equipment screen. The selected Lady Smith description and
  armor/accessory stat help are readable English. These are specific runtime
  confirmations of the separate name/help routes.
- Remaining visible Japanese names are all absent from the current 91-entry
  name catalog: section 4 IDs **86, 87, 113, 129, 130, 150, 151, 170, 171,
  190, 191**. Sources: レディ・スミス, デザートイーグル, 通常弾,
  Ｓ’Ａチェーン, ６’ｓチョーカー, ガルチェのスーツ, サニエスのスーツ,
  召鬼<0x0650><0x0635>, 降魔の指<0x0635>, サイドゴアブーツ,
  シェラガモブーツ. Numeric tokens are extractor limitations; preserve exact
  source bytes and use the user's visible glyphs for further identification.
  Missing catalog coverage explains their native fallback; these frames do
  not demonstrate another broken equipment renderer. Most visible armor and
  accessories remain untranslated, so equipment coverage is still incomplete.
- Equipment stat/category labels and the recommended-equipment heading also
  remain Japanese in the equipment screenshot. Their source/rendering paths
  are separate from the item-name catalog; no sprite attribution is implied.

Next coverage work should include the missing item/equipment names across
categories, while preserving the now-visible shop repair and existing prose.
All previously listed COMP, negotiation, location, spell, service/config,
confirmation/dynamic-help and reserved-name gaps remain open. This entry records
feedback only: no code, catalog prose, artwork or ISO changed; no commit/publish.

### 2026-09-09 — Broad item/equipment completion before the user's playthrough

The user clarified that their playthrough is the final audit and wants as much
implementation completed beforehand as possible. The table inventory is now a
development input/check, not a user checklist for finding missing names.

- Built `/tmp/test_rr_item_names_20260909.iso`, SHA-256
  `d7bf98531566c05ae3a34805b9e37ecc5e8895e869ac960bb95f8003e9f1b378`.
- Added **172 names**, bringing item/equipment catalog coverage to **263/273
  non-reserved names**, through both shop wrappers and all four traced
  inventory/equipment loops. All 91 previous entries remain unchanged. All
  11 Japanese item/equipment names in the latest screenshots are included.
- Replaced the exhausted contiguous map/string allocation with guarded linked
  records in padding after RR12 demon-name terminators. Demon strings,
  terminators, slot addresses and dynamic/reserved semantics remain intact;
  every RR12 name ID is execution-tested with the new padding contents.
- Enumerated all 287 item/equipment and 255 spell/skill records. Original-atlas
  review resolves 102 previously unmapped glyphs in a supplemental text map;
  ambiguous glyphs remain unresolved. The normal builder now emits complete
  `name_coverage.json` and a remaining-name Markdown report automatically.
- Remaining non-reserved item names: IDs **9/11/41/42/47/49/58/66/135/251**.
  Fourteen item slots stay reserved. Spell names remain open: 204 readable
  untranslated, four with unresolved glyphs, 47 reserved. Their translated
  help does not establish translated spell-list names.
- **48 regression tests and 30 final-ISO CPU tests pass**; no new PPSSPP visual
  acceptance is claimed. All 21 pixel exceptions are identical to baseline;
  new names pass strict 120px bounds. No font artwork/advance/bearing changes.
- Included the user's local statusw section-4 sprite edit (219 exact pixels,
  no palette approximation); other 44 sheets unchanged. Sprite-aware audit
  checks source/output hashes and strict outside-section preservation.
  Regdata, EVE, datapack and all help/name source records remain unchanged
  relative to the repair candidate. No agent artwork edit or commit/publish.

Exact storage design, validation, complete inventory and retained gaps:
[artifacts/item_name_completion_20260909.md](artifacts/item_name_completion_20260909.md).
The user's final playthrough remains ordinary play, without isolated grinding
or a request to rediscover known untranslated screens. COMP, negotiation,
locations, spell consumers, service/config, fusion symbols, confirmation/dynamic
help and RR12 dynamic/reserved distinctions remain as previously recorded.


### Sprite refresh — 2026-09-09

Rebuilt `/tmp/test_rr_item_names_sprites_20260909.iso` with current local user
sprites via the normal RR08 builder. Includes `statusw/section_0004.png`,
`section_0006.png`, and `section_0007.png`; all three decoded ISO images exactly
match current PNG pixels, with zero palette mapping. SHA-256:
`542ee7c9b0b62c730ed379445dc4a8f9028865c0bf53793e0228a34186467782`.

Full ISO comparison against `/tmp/test_rr_item_names_20260909.iso` confirms
only sections 6 and 7 changed (2183 bytes); executable, text, fonts and all
other bytes are identical. All 21 documented baseline width exceptions are
unchanged; remaining build guards pass. Report:
`/tmp/rr_item_names_sprites_20260909/verification.json`. No new gameplay claim;
existing text coverage gaps remain as recorded above. Test the updated sprites
during ordinary menu use in the user playthrough.


### User gameplay evidence — 2026-09-09 14:20

Screenshots confirm expanded equipped names render in English: Desert Eagle,
Normal Ammo, S’A Chain, Gaultier Suit, Summon Ring and Chelsea Boots, alongside
Randall Knife. Stat-panel artwork remains Japanese despite the sprite refresh.
Read-only lsof inspection confirms PPSSPP has the sprite-refresh ISO open, and
sections 6/7 decoded from that ISO still exactly match the edited PNGs. This
proves packaging, not runtime sprite acceptance. Save-state restoration of old
loaded assets is a hypothesis pending how the run was resumed; do not attribute
the discrepancy to the wrong ISO. Equipment auto-selection help and heading
remain Japanese in the supplied screenshots.

User confirmed a fresh ISO boot with an in-game save, ruling out restoration
from an old PPSSPP save state. Sprite runtime failure remains open; packaging
verification alone must not be described as a working sprite update. The
default PPSSPP TEXTURES directory is empty despite ReplaceTextures being enabled.
A search found no full duplicate original section-6/7 pixel payload in the ISO;
this does not establish the actual runtime texture source.

### 2026-09-09 — Location names: compass and native location title

- Built `/tmp/test_rr_location_names_20260909.iso` through the required RR08
  builder with current sprites. SHA-256:
  `a8fb96ef3dc5749f9db47cccfb9ac323da82395ddaef94c56f227796bbefbf6d`.
- Implemented **Yarai Ginza** and 23 other English labels, covering all **144
  original location-table records**, through compass glyph call `0x16784`
  and the separate location-title call `0x48CBC`. Source records, eight-byte
  compass copy, floor metadata and native fallback remain intact.
- Accounted for the native four-cell width by widening the compass background
  64px and giving English an unconditional 128px full-quad limit. Title floor
  placement moves right to make room. No font artwork or metrics changed.
  Native background geometry passes in all three positions; PPSSPP visual
  acceptance is pending the user's ordinary playthrough.
- 54 regression tests passed, then an additional backdrop geometry test;
  34 final-ISO tests passed, then the additional final-ISO backdrop test.
  All 144 records execute in both covered loops, including all three compass
  positions. CPU draw interception does not establish gameplay acceptance.
- Full ISO comparison: **751 bytes changed**, confined to the location patch.
  All other bytes—including existing English, equipment/help, fonts, EVE,
  regdata and current sprite sections 4/6/7—are identical to the supplied
  sprite-refresh baseline. All **21 baseline overflow exceptions exactly
  match**; no new width exception was introduced. Current sprite hashes match.
- Traced the eighteen `MAZE/elev00..11.bin` files: section-0 floor grids enter
  `0x27088 -> 0x15BCC`; selected labels enter `0x25E60 -> 0x16354`. Of 64
  elevator label rows, 56 source signatures match the new catalog; eight
  `elev11` labels remain native. Floor-choice grids are unmodified. This is
  separate from overworld travel destinations, which remain untraced.
- City/district banners remain open: searches did not establish their encoding,
  exact asset or consumer. No sprite attribution or banner fix is claimed.
  The additional four-cell consumer at `0x6EBCC` remains native because adjacent
  fields require a separate layout solution. Other prior coverage gaps remain.
- **Sprite evidence correction:** runtime failure is not established. The user
  has not finished every sheet. Match visible Japanese to actual edited pixels
  before diagnosing; fresh-boot evidence alone does not establish a failed edit.
  Expanded equipment names remain gameplay-confirmed. User artwork and sprite
  untracking were preserved; no commit/publish or font edit was performed.

Details, precise source/consumer traces, storage limits and remaining gaps:
[artifacts/location_names_20260909.md](artifacts/location_names_20260909.md).
The user's ordinary playthrough remains the final audit; no reconfirmation of
known defects or isolated grinding is requested. Existing concurrent STATUS
notes, untracked audit work and user files were preserved.

### 2026-09-09 — Latest icon refresh on location candidate

Rebuilt `/tmp/test_rr_location_names_icons_20260909.iso` using the normal RR08
builder with current user PNGs. SHA-256:
`7b5296211b6ce15aebffac756a6fdb052142d89a564e81295416852a10aa251d`.
Decoded final-ISO statusw sections **4/6/7/9/14** exactly match the current PNG
pixels. Full comparison against the preceding location ISO finds 3,245 changed
bytes, all confined to sprite sections; all non-sprite bytes, location patches,
existing English and fonts are identical. All 21 baseline overflow exceptions
match exactly; other build guards pass. Verification and refresh readback audit:
`/tmp/rr_location_names_icons_20260909/`. No artwork edits, commit or publishing;
no new runtime claim. Ordinary play remains the final audit.

### 2026-09-09 — Compass overflow/background repair after 15:05 screenshot

- User screenshot confirms the preceding location layout failed: English
  exceeded the green panel and was cut off. The earlier backdrop test checked
  draw origins, not finished quads, and missed unchanged strip widths plus
  the renderer's +72px screen offset. Its layout-acceptance inference is
  superseded; this defect is separate from user icon work.
- Fixed the panel by expanding left while retaining the native screen right
  edge at x=406. Added nine native center-strip tiles without stretching borders
  or editing artwork. All three compass positions, moon and floor follow the
  shifted position table. Fonts/metrics and global scissor state are unchanged.
- Stronger tests execute native sprite/glyph rendering through final vertex
  writes. They cover real UVs, complete quads, continuous fill under the name,
  every catalog name in all three positions, and a reproduction of the old
  overflow/hole. Nine location tests and 37 composed-ISO tests pass. PPSSPP
  visual acceptance remains pending ordinary play; no separate retest requested.
- Final ISO with latest concurrent user icons:
  `/tmp/test_rr_compass_layout_fix_icons_20260909.iso`. SHA-256:
  `743911532308776c02b3708babad1eee2a541b9c762a90696acad7cef00143d5`.
  Required RR08 builder, all strict guards, and the exact same 21 baseline
  overflow exceptions. Its EBOOT/regdata match the tested repair candidate.
- Decoded statusw sections **4/6/7/8/9/14/19** exactly match current PNGs.
  Versus the prior icon ISO: 120 compass-code/position bytes and 1,808 user
  sprite bytes changed; all other ISO bytes are identical. Existing English,
  fonts, sprite untracking, staged STATUS work and concurrent files preserved.
  No artwork edit, commit, staging or publishing by this session.

Evidence and remaining limits:
[artifacts/compass_layout_fix_20260909.md](artifacts/compass_layout_fix_20260909.md).
Other known location/banner/destination and full-game coverage gaps remain open.


### 2026-09-09 — Compact compass and English floor labels

- Replaced the oversized fixed-width compass from the 15:22/15:23 screenshots
  with adaptive geometry. `Yarai` / `Ginza` uses both rows in the original
  80-pixel panel; `Library` / `1F` also uses the original panel width. Longer
  names expand only as required, keeping the native right edge fixed.
- Compass floor text now uses `1F`, `2F`, `B1F`, etc. Zero means no floor label.
  Fonts/artwork/metrics are unchanged. Separate map-title floor formatting
  remains native; no broader floor-translation claim is made.
- Ten focused location tests and **38 composed-ISO CPU tests pass**, including
  final screen vertices, both-row background coverage, all native location
  records in three positions, and every signed-byte floor value. PPSSPP visual
  acceptance remains for ordinary play; no reconfirmation request.
- Rebuilt with the required RR08 builder and current sprites:
  `/tmp/test_rr_compact_compass_20260909.iso`. SHA-256:
  `370e1fd17563be1d275ac177ebc3229d2f6532b75b18742d483354b1257997d8`.
  Strict guards pass; all **21 baseline overflow exceptions match exactly**.
- Final readback matches current statusw PNG sections **4/6/7/8/9/14/19**.
  Versus the preceding repair ISO: 1,650 location-code bytes and 69 concurrent
  location-0 dialogue bytes changed; all other ISO bytes are identical. Current
  dialogue source hashes match the build. User artwork, sprite untracking,
  existing English and other concurrent work are preserved. No commit/publish.
- Banner/destination tracing and other previously recorded coverage gaps remain
  open. Sprite runtime failure is still not established.

Evidence: [artifacts/compact_compass_20260909.md](artifacts/compact_compass_20260909.md);
reproducible readback audit and test logs under
`artifacts/tools/compact_compass_20260909/`.

### 2026-09-09 — Radar icons rebuilt with direct RGBA support

- Candidate: `/tmp/test_rr_radar_icons_20260909.iso`; SHA-256
  `a432c15d8b70de2d2e44691790c49a23a36116fbe7d8e9188fe5742d04715ee4`.
- Actual ISO readback matches all eight edited statusw PNGs exactly:
  sections 2/4/6/7/8/9/14/19. Radar section 2 imports 2,636 changed bytes
  with no color mapping. Existing user artwork is preserved.
- EBOOT, regdata, datapack and EVE match the previous candidate that passed
  44 composed-ISO CPU tests. The codec/importer separately passed 12 tests,
  including direct RGBA edits in a complete ISO. Known pixel exceptions
  remain accepted; new radar artwork awaits ordinary in-game visual review.
- User's 16:20 screenshots confirm AA is readable in both the party panel
  and status screen after the overworld delay-slot correction.
- Fresh name coverage: 263 item/equipment names translated, 10 non-reserved
  names outstanding; 208 non-reserved spell/skill names outstanding, and
  their list consumers are not integrated. Battle item lists/dynamic item
  insertions remain open. English name entry, remaining help/service text
  and artwork, and broader gameplay/layout verification remain separate work.
- Build and coverage reports: `/tmp/rr_radar_icons_20260909/`.

### 2026-09-09 — Battle-results red labels translated

- Tracked the user's results-screen report and patched the native fixed glyph
  calls: 魔石 → Life Stone, 宝玉 → Bead, なし → None. The last is the no-item
  message, correcting the earlier interpretation of it as an ITEM suffix.
- Reuses the existing inventory English renderer and shared item catalog;
  replaces the three original instruction blocks without adding code caves.
  Original reward counts, active/dimmed colors, layer and coordinates remain.
  Six displaced native JAL relocations are removed; the no-item continuation
  and its delay-slot address relocation are preserved.
- New candidate: `/tmp/test_rr_battle_results_20260909.iso`, SHA-256
  `e86153cf10a3df03ec79620083fbcefed2ef56f8043856b660c87e179926c3aa`.
  EVE, regdata, datapack and statusw are byte-identical to the preceding radar
  candidate. All eight edited sprite sheets match the ISO pixels exactly.
- Focused CPU tests cover zero/mixed/99/255 counts, disabled colors, None
  visibility, unchanged nonzero item drops and numeric draws, and relocation
  preservation. All 47 composed-ISO UI tests pass. Final test log:
  `/tmp/rr_battle_results_20260909/ui_tests_final.log`.
- In-game visual acceptance remains pending. Nonzero battle item-drop names
  and negotiation fixed/dynamic identity answers remain separate open work.
  EXP labels are embedded artwork and were not changed.

Details: [artifacts/battle_results_20260909.md](artifacts/battle_results_20260909.md).

### Enemy COMP coverage report (2026-09-09 16:36)

- User confirms enemy COMP remains Japanese while player COMP is English.
- Exact screenshot line matches regdata section 19 message 253 at `0x2EA76`: `ニゲル、ナドトハ` followed by three timed dots.
- Track enemy COMP translation/rendering next, preserving delay controls and checking the working player COMP path. Separate from status sprite artwork and battle-results labels.
- Source trace and acceptance criteria: `artifacts/live_text_repair_20260909.md`, “Enemy COMP report”. Tracking only; candidate ISO unchanged.

### Equipment auto-equip runtime report (2026-09-09 16:37:49)

- Screenshot shows English equipment names (Randall Knife, Desert Eagle, Normal Ammo) and stat labels, with AA intact; auto-equip heading and top help remain Japanese.
- Top help matches `すべての装備を自動で行います`, already translated as “Equip everything automatically.” in `translated/menu_help_EN.json`, regdata section 14 index 19, source offset `0x2984C`. Investigate this screen's consumer/build coverage before adding duplicate translation. Running ISO is not identified by the screenshot.
- Heading appears to be `おすすめ装備` (“Auto Equip” / recommended equipment); its exact source remains to be traced.
- Acceptance: English heading and help on this exact equipment screen, preserving existing English item names and player name. No patch or ISO change from this report.

### User priority and results visual feedback (2026-09-09 16:47:52)

The user confirms the translated battle-results text looks good, but its
positioning is incorrect. Screenshot shows Life Stone overlapping the numeric
counter and extending past the right panel edge. Previous CPU horizontal bounds
were insufficient to establish this layout's correctness; visual acceptance
remains open. Life Stone and Bead are fixed reward counters. Other item drops
use a separate list, with None shown when that list is empty.

Next work, in the user's requested order:
1. Adjust battle-results label positions. Reserve space for the numeric column,
   align the two fixed labels, preserve active/dimmed colors, and verify against
   panel bounds and multi-digit counts. Keep the separate item-drop area clear.
2. Translate enemy COMP messages, preserving timing controls and working player
   COMP behavior (see message 253 trace).
3. Translate/fix auto-equip heading and description coverage; the description
   already has an English catalog entry (section 14, index 19).

This update records priorities and runtime feedback; it does not change the ISO.


### 2026-09-09 — Results positioning, enemy COMP, and auto-equip candidate

- Built `/private/tmp/test_rr_results_comp_autoequip_20260909.iso` through the
  required RR08 builder. SHA-256:
  `5a38dec7009b6c18c7336d987d21602e4c84978f98df79434d38f94aab152530`.
- Fixed Life Stone/Bead alignment and clearance: complete screen quads end at
  x=338/296, before native two-digit counts at x=346–362 and the panel edge
  x=376. The separate ITEM list and None moved left 20px, leaving their full
  eight-cell span clear. Reward logic, active/dimmed colors, numeric formatting,
  list visibility, EXP artwork and fonts are preserved. Final-vertex tests
  reproduce the old overlap/clipping and pass the corrected layout.
- Translated all 88 nonempty enemy escape responses in section 19 IDs 252–359;
  20 empty slots remain empty. Confirmed message 253 reads “You dare flee...”
  with each of the three original timing controls preserved. Packed English
  fits the existing body region. Native timing, controls, queue and fallback
  remain; all four speeds and colors pass. All 252 earlier allied IDs compare
  identically through native reader/queue/replay, and all 113 existing fixed
  messages including the player COMP status retain verified English bytes.
- Auto-equip help reads duplicate section 27 index 33 at `0x382D4`, rather than
  the already-translated section 14 index 19. Corrected that record and its
  separate consumer with the existing English wording. The native six-glyph
  heading loop now renders “Auto Equip”; original heading source bytes remain.
- **78 full regression tests and 53 final-ISO functional CPU tests pass.**
  Same 21 baseline width exceptions, exact equality; no new exception.
- Full ISO diff versus the previous battle-results candidate: 262 EBOOT bytes
  and 2,181 regdata bytes, entirely within the three fixes. EVE, datapack/fonts,
  statusw and every other byte are identical. All eight edited statusw sheets
  (2/4/6/7/8/9/14/19) decode to current PNG pixels exactly. User dialogue and
  unrelated edits, concurrent staging/commits and sprite untracking preserved.
  No staging, commit, publication or artwork edit by this session.
- PPSSPP verification remains ordinary play: results label/count spacing and
  ITEM list, enemy COMP text/dots plus working player COMP, and auto-equip
  heading/help/navigation. CPU tests do not establish visual acceptance.
  Nonzero battle-drop name translation, other section-27 dynamic text and prior
  broader coverage gaps remain separate work; no isolated grind requested.

Details: [artifacts/results_comp_autoequip_20260909.md](artifacts/results_comp_autoequip_20260909.md).
Build, final-ISO tests and audit: `/tmp/rr_results_comp_autoequip_20260909/`;
persistent evidence in `artifacts/tools/results_comp_autoequip_20260909/`.


### 2026-09-09 — Separate overhead-map confirmation and ITEM-caption correction

- User screenshots confirm the visible Auto Equip heading/help and enemy COMP
  lines; Life Stone/Bead positions and active/dimmed 1/0 colors also look good.
  None overlaps the ITEM artwork in the preceding candidate.
- User supplied both the Japanese overhead-map prompt and the working English
  first-person prompt, and confirmed fresh boot plus in-game save. The user
  was correct: these are separate copies in different encodings. The earlier
  read of the working source did not diagnose the untranslated screen.
- Exact map source: EBOOT file `0x178674`, Shift-JIS-index game codes, decoding
  to `＞誰かいる。話しかけますか？`; Yes/No are `0x178694`/`0x17869C`.
  ELF `0xA2A0C` copies these strings to the stack. Four `0x9F7B0` calls now
  use the existing Latin queue renderer. Native source/copies, selection
  colors, confirm/cancel behavior and the working `0x1908A4` grid path remain.
- None returns to original logical x=81. Nonempty ITEM drops begin one row
  below the caption, retaining clearance from the fixed labels; all four
  rows fit the original panel. No sprite/artwork, reward or count changes.
- Built `/private/tmp/test_rr_map_confirmation_results_20260909.iso`.
  SHA-256: `714ae1da5e9b09187321b37f8a1cc674be5624e319034ac9b349ef86f6cbbdf3`.
  Required RR08 builder; **83 regression and 58 final-ISO CPU tests pass**.
  New tests execute actual map stack copies, reproduce the old native source,
  exercise both choices and native result actions, and check ITEM clearance.
- Full ISO comparison with the preceding candidate: **98 EBOOT bytes changed**,
  confined to these fixes. Every other byte, including regdata, EVE, datapack,
  fonts and statusw, is identical. All eight edited statusw sheets match current
  PNG pixels exactly; 21 known width exceptions match exactly. User files,
  concurrent commits/staging and sprite untracking preserved; no agent commit.
- **Live PPSSPP debugger requests were stopped after the user reported repeated
  crashes. Do not resume live debugger access.** All work on this correction
  used offline files and CPU tests; no emulator process/state/settings access.
- In-game checks remaining during ordinary play: overhead-map prompt/choices
  and confirm/cancel, plus None/nonempty drop-list spacing. No new runtime
  acceptance or full-game completeness is claimed.

Details: [artifacts/map_confirmation_results_20260909.md](artifacts/map_confirmation_results_20260909.md).
Evidence: `/tmp/rr_map_confirmation_results_20260909/` and
`artifacts/tools/map_confirmation_results_20260909/`.


### 2026-09-09 17:33:53 — Map confirmation visually accepted

The user reports “Looks good” and supplies an overhead-map screenshot showing
“Someone is here. Talk?” with readable Yes/No choices, white Yes and selected
yellow No. The text fits the existing panels with no visible clipping. This
confirms the corrected overhead-map prompt and this visible selection state.
Confirm/cancel outcomes and revised None/nonempty ITEM-drop spacing remain
unverified in gameplay; existing offline tests still pass. No code, sprite,
ISO, emulator state or settings changed for this feedback update.


### 2026-09-09 — Demon analysis names, affinities and skills candidate

- Built `/private/tmp/test_rr_demon_analysis_v2_20260909.iso` through the
  required RR08 builder. SHA-256:
  `e7921e7975f28649fd80dd1ca0a5d9908e68f411da8162c521dd6fe2d86daa52`.
- Traced the actual selection, detail, party, popup and shop-preview consumers
  offline. Replaced 24 native glyph loops with the existing proportional Latin
  renderer. Names use RR12 English; all 42 race labels reuse the existing
  glossary. Full demon names remain in headers; 12 long selection names have
  compact display variants to fit beside the unchanged numeric columns.
- Translated 96 two-line affinity records, including “Repels Force” and “Weak
  to Death.” Complex descriptions use compact abbreviations within the original
  panel. Exact Japanese source bytes and display variants are cataloged.
- Corrected the spell backlog interpretation: **208 non-reserved records are
  not 208 untranslated names.** Reused 199 existing English catalog entries,
  filled nine gaps, and wired actual cost-page/popup consumers. Zio, Dia and
  Escape are covered. Long skills use bounded display strings. Other skill
  screens and battle insertions are not verified by this change.
- **92 full regression and 66 final-ISO CPU tests pass.** Tests cover all static
  name/race/affinity routes, 208 skills across four loops, all 255 unchanged
  native help-reader outputs, actual selection resolution, HP/MP calculations,
  blank slots, colors/numeric calls, and final glyph vertices. Same 21 width
  exceptions match exactly; no new exception accepted.
- Full ISO diff versus the map-confirmation candidate: 122,905 EBOOT bytes
  (mostly relocation-table compaction), 1,881 regdata bytes and 52,972 EVE bytes,
  limited to recorded analysis ranges and existing dialogue changes at locations
  0/1. All other ISO bytes are identical. Fonts/datapack/statusw unchanged;
  all eight edited statusw sheets exactly match current source PNG pixels.
- Location 0 changed again after the build. Its newer source remains intact;
  this ISO contains the build-time dialogue snapshot, recorded in the report.
  No user dialogue/sprites, unrelated files, staging or commits were modified
  by this task. The preservation audit explicitly records later source edits.
- **No live PPSSPP debugger, emulator process/state or settings access.**
  Remaining ordinary-play checks: fresh boot/save load; analysis list highlights,
  long names and numeric spacing; detail/popup names and both affinity rows;
  Zio/Dia/Escape plus long skills, costs, colors and navigation. Prior map
  confirm/cancel and None/nonempty ITEM-drop checks remain pending. CPU tests
  do not establish visual acceptance.

Details: [artifacts/demon_analysis_20260909.md](artifacts/demon_analysis_20260909.md).
Build and readback: `/tmp/rr_demon_analysis_v2_20260909/`;
persistent evidence: `artifacts/tools/demon_analysis_20260909/`.


### 2026-09-09 18:25 — Pixie analysis visually accepted

The user reports “Looks ok” and supplies screenshots of the selection list and
Pixie detail screen. The selected Fairy / Pixie row is readable with separate
LV 2, HP 24 and MP 26 columns. The detail header shows Fairy / Pixie; “Repels
Force” and “Weak to Death” fit their two rows. Zio, Dia and Escape display with
MP 4, MP 2 and HP 0 respectively, retaining the visible MP/HP label colors and
clear numeric spacing. These specific visible states are accepted in gameplay.

Long names, complex abbreviated affinities, other demons, popup/shop previews
and navigation behavior remain outside these screenshots' evidence. Prior map
confirm/cancel and None/nonempty ITEM-drop checks remain pending. This feedback
update changes status only; no code, artwork, ISO or emulator access.


### 2026-09-09 18:26 — Equipment-choice renderer gap reported

User screenshots show Japanese “装備しない” (Don't equip), the corresponding
“何も装備しません” help (Equip nothing), and dimmed “６’ｓチョーカー” in the
item-selection submenu. The user also reports untranslated ammunition.
Offline inspection confirms item 130 already has English “6's Choker” and all
ammunition IDs 113–128 have English catalog entries. This is not evidence of
missing English translations for those records.

The equipment-choice name loop calls the native glyph renderer at ELF
`0x2F270`, reading the section-4 stride-104 name at record+4. It is absent from
`patch_inventory_names.HOOKS` (0x30BE8, 0x39610, 0x48518, 0x2EF38).
The separate red unequip row has its own native glyph call at 0x2F5B0.
The exact help source/consumer still needs tracing. Prior inventory/equipment
coverage and tests covered four patched loops, not this whole submenu; the
screenshots establish an additional unpatched route. Exact reported ammunition
screen/IDs were not supplied, so its route remains unconfirmed. No code/ISO
change or live debugger/emulator access for this diagnosis.

### 2026-09-09 — Equipment-choice submenu fix: real code-space collision found and resolved

A prior session had already added the `0x2F270`/`0x2F5B0` hooks, a
`build_submenu_code` "Don't equip" helper, and a `menu_help_EN.json` entry for
"Equip nothing." (regdata section 27, index 32) — but its code cave was placed
at file `0x108940..0x1089C4`, which is **the exact same address**
`patch_map_confirmation` uses for its own cave. That footer (`0x1087B0..0x1089C4`,
532 bytes total) is already fully divided between COMP (336B), Auto Equip
(64B) and Map Confirmation (132B) with zero slack; the two patches had never
been exercised together before, so the collision went undetected. Running the
full `unittest discover` regression suite reproduced it directly:
`test_map_confirmation` and `test_demon_analysis` both failed with
`ValueError: map confirmation cave occupied`, even in isolation.

- Ran a byte-occupancy survey: the entire real build pipeline (every patcher
  in `build_rr08_test_iso.py`'s exact order) with only the new equipment
  addition disabled, diffed against the pristine EBOOT to find every byte no
  patch touches. Confirmed `0x173820..0x1738E0` (192 bytes) free — inside
  `patch_overworld_names.MAIN`/`MAIN_END`, but those are only a *logical*
  assembler origin for branch-offset math (see `link_code()`: "Logical
  assembly addresses are never written"); the real generated code lives in
  the unrelated `0x13Exx..0x140xx` `CODE_CAVES` chain, so these file bytes are
  genuinely unclaimed. Moved `patch_inventory_names.SUBMENU_FILE`/`SUBMENU_LIMIT`
  there and rebuilt the full pipeline for real: it completed with no "cave
  occupied" error anywhere.
- Fixed a second, cosmetic issue: `menu_help_EN.json`'s "Equip nothing." entry
  had a copy-pasted Auto Equip `jp` documentation string; `source_hex`/`en`
  were already correct (verified by decoding regdata section 27 through the
  native character table: index 32 at `0x38280` genuinely reads
  `何も装備しません`, distinct from index 33's real Auto Equip duplicate).
  Metadata-only; no build output changed.
- **99 full regression tests pass**, including the two that failed pre-fix.
  `test_equipment_selection.py`'s 7 tests drive the real native dispatch for
  ammunition 113-128, item 130 ("6's Choker") dimmed/enabled colors, the
  unequip help panel (`0x441C4 -> 0x4420C`), icons/quantities/stats/paging,
  and full-texture quad clearance before the quantity digit column.
- Built `/private/tmp/test_rr_equipment_submenu_20260909.iso`, SHA-256
  `1cadfc4310665f5952a4f6da67d1eba11ded89ae42039b1f83bee2d5675d72f1`, against
  the demon-analysis candidate as the exact 21-exception pixel baseline —
  all 21 match element-for-element, no new exception.
- Full ISO diff vs. the demon-analysis baseline: EBOOT 59 bytes (two hook
  rewrites + relocated cave), regdata 56 bytes (new help record), EVE 15,844
  bytes (location 0's dialogue source was edited after that baseline was
  built; this build correctly uses the *current* source, SHA `72de779b...`,
  not the stale build-time snapshot `e09a1e4d...`), datapack/statusw 0 bytes,
  all bytes outside declared extents byte-identical. Sprite audit passes for
  all edited statusw sheets with zero palette-mapped pixels; name_coverage
  counts unchanged (263/1/9/14 section 4; 208/47 section 5).
- No live PPSSPP debugger, emulator process, state or settings access.

Details: [artifacts/equipment_submenu_20260909.md](artifacts/equipment_submenu_20260909.md).
Build/report: `artifacts/tools/equipment_submenu_20260909/verification.json`;
regression log `/tmp/rr_equipment_submenu_regression.log`.

**Remaining ordinary-play checks:** open a party member's equipment-selection
submenu — confirm the red "Don't equip" row, "Equip nothing." help text, and
"6's Choker" dimmed/enabled colors; page through ammunition (113-128) and long
equipment names, checking quantities/stat comparisons/icons/paging. All other
previously recorded gaps (COMP body beyond message 253, negotiation regression
status, remaining spell-list names, compass/overworld banner tracing,
service/config/fusion-symbol screens, section 14 confirmations 11/17 and
dynamic 15/55, RR12 reserved/dynamic names, name entry, sprite ownership/usage
mapping, shared font polish, full-game QA) remain open and unaffected.

### 2026-09-09 evening — Playtest round: 7 confirmations, one real bug found and fixed

User playtested the equipment-submenu candidate and the `STATUS.md`
Current-State audit's 🟡 items directly, reporting back on all seven at once.

**Confirmed good (updated to ✅ in Current State):** compact compass, overworld
city/district banner + destination list, config screen including the
triangle-button glyph, fusion chart, Goumaden top-level choice text, and no
regression on Pixie's demon-analysis page. Equipment-selection submenu ("Don't
equip," help, ammunition, 6's Choker) also confirmed working.

**Real bug found:** on the main equipment/auto-equip overview screen (not the
choice submenu), an empty slot's row label and description panel showed
Japanese. Root cause traced offline (capstone disassembly of the pristine
EBOOT, no live debugger): a **second, previously-untranslated record**,
regdata section 27 index 38 ("何も装備していません", distinct from index 32's
"何も装備しません" used by the submenu help), read by a different native call
site (`0x43F18`) into the *same* shared renderer (`0x3EC30`) already proven
correct for indices 32/33. Fixed by:
- Adding index 38 to `patch_menu_help.py`'s audited section-27 allowlist
  (previously only 32/33).
- Translating it in `translated/menu_help_EN.json` as "Nothing equipped."
- Adding `test_main_equipment_screen_empty_slot_description` to
  `test_enemy_comp.py`, which drives `0x3EC30` directly with `(38,0,0)` and
  asserts the real English glyph-queue output — the same rigor as the
  existing index-32/33 tests, not just a static byte check.

All 100 regression tests pass (was 99; new test added). Not yet re-tested
in-game; if the *row label* specifically is still Japanese after this fix,
that indicates a third, still-untraced consumer distinct from both the
submenu help (32) and this description (38).

**Item 4:9 named.** User: "'連延著' -> 'stretching on continuously'. Fuck it,
name it 'Ourobouros Whip'." Added to `translated/shop_item_names_EN.json` as
`en: "Uroboros Whip"` (116px, fits the 120px catalog limit) / `full_en:
"Ourobouros Whip"` (the user's literal text, for detail panels with more
room). Flagging for the user: the standard English spelling is "Ouroboros,"
not "Ourobouros" — kept their literal input since word choice is theirs, but
worth a deliberate check that the extra "u" was intended. Item/equipment
catalog is now 264/287 translated, 0 untranslated (only the 9 unresolved-glyph
records and 14 reserved slots remain in that table).

**Two new open items found during this playtest, neither traced yet:**
- **Goumaden choice-panel overflow.** The "What will you do?" list (2/3-Demon
  Fusion, Symbol Guide, Fusion Search, Status, Compendium) uses the same
  shared 32-byte "eboot" choice-record renderer as the item shop (confirmed
  working elsewhere), so this isn't a text-rendering problem — it's the
  panel's background-sprite geometry not being sized for six English lines,
  and the child panel that opens on selection needs repositioning so it
  doesn't overlap the resized list. User request: enlarge the panel, move the
  child panel. Not investigated beyond confirming the shared text renderer
  isn't the cause.
- **Compendium status view.** Reached via Goumaden → Status/Compendium, this
  is a genuinely different screen from the already-confirmed demon-analysis
  page: the demon name header (e.g. "yピクシー"), the "召喚" (Summon) button,
  and the skill list (ジオ/ディア = Zio/Dia, in katakana) are still Japanese,
  while stat labels, the ST/IN/LK/MG/AG/EN hexagon, and affinity text
  ("Repels Force"/"Weak to Death") are already English. A fourth distinct
  demon-name/skill-name consumer (after demon-analysis and the two equipment
  screens above). Not traced.

No live PPSSPP debugger, emulator process, state, or settings access.

### 2026-09-09 — Compendium status audit and complete repair

This entry supersedes the earlier four-hook report, whose disassembly
interpretation and coverage claims were incorrect. The two header branches
select stats versus affinity/skills pages, not summoned versus unsummoned
states. Skill ID 0x90 separates MP costs from percentage-HP costs, not glyph
encodings. The texture path through 0x86490 draws the demon portrait, not the
Summon label. The original tests intercepted draw calls and inherited nine
older tests; they did not establish complete-page or final-pixel correctness.

Fixed the shared race reader 0x8A328, which was interpreting the translated
byte table as native halfwords. Both detail headers now reserve room for full
English race labels. Fixed the shared name reader 0x8A450, preserving gray/white
colors, layer 6, and the native 15-pixel custom-name stride. COMP analysis
retains its original 14-pixel custom-name stride. Narrow list rows reuse the
existing COMP analysis abbreviations and race/name columns; wider detail rows
retain full names.

Traced Summon from parent 0x8A4E8 to the exact six-byte source at file 0x10D3BC:
`a9 0a 06 07 00 80`. The parent copies that string onto the stack before
`jal 0x9F7B0` at 0x8AA48. Replaced that call with a bounded English-renderer
trampoline, keeping the source string, native button frame, blinking Triangle
icon, eligibility/page visibility rules, and Triangle input state transition.
The source identity and 68-pixel button budget are checked by the new catalog
`translated/compendium_status_EN.json`. No sprite artwork was edited.

Replaced the partial tests with ten independent tests executing both full
865B8 pages and the enclosing 8A4E8 parent, comparing original and patched
numeric costs, sprite calls, and state changes. Coverage includes all 319 name
IDs, 42 races, 208 skill names, dynamic-name buffers/styles/spacing, blank-row
compaction, and final renderer vertices. All 110 regression tests pass, and 19 compendium/COMP analysis tests pass
against bytes read back from the finished ISO. Logs are in the linked audit.

New candidate: `/private/tmp/test_rr_compendium_repaired_20260910.iso`.
SHA256: `f91516ca1ede5a4859493dc811fd4e522504bbf318db924abb118eaa24be0912`.
Build retains the exact 21 prior pixel exceptions. See
[repair audit](artifacts/compendium_repaired_20260910.md) for test logs,
source disassembly, readback verification and preservation results.

Status remains yellow until ordinary-play visual confirmation. No live PPSSPP
process, debugger, save state, or settings were accessed. No commit was made
by this task. Concurrent user dialogue edits were preserved.

### 2026-09-09 — Screenshot follow-up: header/LV and Summon centering

Confirmed demon 106 is Ba (source バー); its name is not truncated. The new
screenshots exposed Nacht Kobold reaching LV. Added a separate 90px static
header budget and explicit compact forms, including Nachtkobold, preserving
full names in wider views. Tightened final-vertex assertions to the LV edge.
Moved both Triangle phases and Summon text left 10px for equal 14px group
margins inside the existing frame. See [follow-up audit](artifacts/compendium_centered_20260910.md)
for the new ISO, source identity, test log and build report.


## 2026-09-10 — Compendium summoning list

Patched the screenshot's separate `0x89D44` summoning-list name path to reuse
COMP Analyse's English name resolver and compendium's 90px name variants.
Translated all six sort captions and the Registry percentage caption, keeping
native race abbreviations and numeric/selection/sort behavior. Three new
complete-list/coverage/geometry tests pass; all 22 compendium/list/Analyse tests
also pass against the finished ISO. Candidate:
`/private/tmp/test_rr_compendium_list_20260910.iso` (SHA256
`efc5c0d9ffa9a60dc36fac303eff1affbbcf11d838a1cca4031b8007cbcfda3e`).
Current user sprite edits are included, with source PNG hashes verified.
Ordinary-play confirmation is pending; no PPSSPP access or commit.
Details and regression evidence: `artifacts/compendium_list_20260910.md`.
Full offline regression result: **113 tests pass** in 211.646 seconds.


## 2026-09-09 21:58 EDT — Compendium list visual confirmation

User supplied an in-game screenshot and said “Looks pretty good.” The By Race
view shows Ba, Pixie, Kabuso, Knocker, and Nachtkobold fitting beside level
and price, Registry at 1%, and Knocker selected. Marked the summoning list
visually confirmed in STATUS.md and its audit. Other sort modes remain
CPU-tested; no rendering changes or rebuild were needed.


### 2026-09-10 — Spell/item selection and Goumaden layout

Connected all 208 spell/skill names to eight native selection loops across
`0x30420`, `0x314F0`, `0x39E60` and `0x3E2D0`. Native costs, filtering,
help pointers, row colors and selected IDs remain intact. Corrected the prior
status entry: `0x73CF4`/`0x73E8C` are dialogue item insertion readers and remain
outside this selection-list patch.

Connected usable battle/field item rows at `0x30D40`/`0x39A90` to the existing
264-name catalog stubs; earlier hooks covered only their dimmed counterparts.
Untranslated entries retain the exact native fallback.

Goumaden now has three 144px columns at x=20/168/316, with text four pixels
inside each. Native scaled sprite rendering preserves the original 80px UV
strips and row heights. Guide uses the same child panel layout. Source,
relocation, overlap and executable-region checks protect all displaced code.

All 126 offline regression tests pass. All 35 final-ISO CPU tests pass.
Regdata/datapack/statusw are identical to the prior candidate; seven existing
service wording edits and location-1 dialogue edits are preserved. The full
byte comparison allows only those edits and the exact patch/relocation regions.
Current dialogue and sprite source hashes match; 21 accepted width exceptions
remain. PPSSPP visual confirmation is pending through ordinary play.

Candidate: `/private/tmp/test_rr_selection_goumaden_v2_20260910.iso`
SHA256: `790bd2c64b7e690c074b5787db0ea3ac959f7b781eae8624a6fc084bfac96b3d`
Details: [selection/layout audit](artifacts/selection_goumaden_20260910.md).


## 2026-09-10 — Goumaden clipped layout correction

User screenshots rejected the previous layout: main menu off the left edge,
submenu text at the border, and Valid Fusions off the right. The patch had
used the 480px PSP canvas instead of the central x=72–408 game viewport; its
old coordinate tests missed that constraint and did not combine final text
and background rendering.

Main panel is now 120px wide at native x=76; the first child is 140px at x=200.
The third panel is 140px at x=244 and appears four pixels below its parent
(top=84+16×parent row count). Text origins have an 8px inset. Full labels and
native queue identity, colors, UVs, row heights and close behavior are retained.

36 final-ISO CPU checks pass, including integrated glyph/background vertices
and the adjacent spell, item, analysis and compendium renderer suites. The
new viewport regression rejects the previous ISO. A full byte comparison
confirms only Goumaden patch regions differ; all other ISO bytes and the 21
accepted width exceptions are unchanged. PPSSPP visual retest is pending.

Candidate: `/private/tmp/test_rr_goumaden_compact_20260910.iso`
SHA256: `0b62de724b50fe4d87cff300f51b455da5a49357750588b84d430dd93f9666a7`
Details: [Goumaden layout correction](artifacts/goumaden_compact_20260910.md).


## 2026-09-10 — Rebuild with latest artwork

Rebuilt the candidate with 11 edited sheets (eight statusw, three datatit) and
the edited launcher ICON0.PNG. ICON0 encodes losslessly to 12,930 bytes, beyond
its original 10,522-byte slot. The launcher importer now falls back to verified
zero-filled unallocated sectors, updates both endian forms of its ISO9660
location and size, and preserves ISO size and all other file locations.
The actual icon moved from byte 47,251,456 to 47,263,744; source artwork pixels
are unchanged. Smaller launcher replacements still use their original extents.

Five launcher tests pass, including two simultaneous oversized images, exact
RGBA round trips, directory/index preservation, both-endian metadata, and all
bytes outside declared writes. The candidate build verifies every output extent
and untouched regions. Current artwork hashes match the report; both launcher
images extracted from the ISO match current PNG pixels exactly. EBOOT and
regdata are byte-identical to the compact Goumaden candidate. No gameplay
renderer retest was needed for this artwork-only binary change.

Candidate: `/private/tmp/test_rr_latest_art_20260910.iso`
SHA256: `e7e95c8d64ce95d30f95ec64b0d3083430b15c72ce17c4f0021045f08d2422ca`
Reports: `artifacts/tools/latest_art_20260910/`. PPSSPP visual review pending.


## 2026-09-10 — Narrower font out of scope

User explicitly stated the narrower font is not needed. FW-06 is out of
scope, not pending or lower-priority work. Retain the current font.


## 2026-09-10 — Fusion legend likely sprite-based

User believes the fusion legend explanations are in a sprite. Classify this
as likely artwork work rather than a text-renderer task. The sprite source
and translation/completion are not yet confirmed.


## 2026-09-10 — Fusion legend sprite assumption withdrawn

User withdrew the suggestion that the fusion legend explanations are in a
sprite. Restore this as open translation work with its source/rendering path
unconfirmed; do not classify it as artwork without evidence.


## 2026-09-10 — Compact Goumaden layout visually confirmed

User reported: "latest goumaden layout looks good also." Mark the corrected
Goumaden panel layout as visually confirmed in PPSSPP. This confirmation
applies to the Goumaden layout; other pending visual checks remain separate.


## 2026-09-10 — Library return and persistent banner H repair

Hardware/new-game report led to two offline reproductions. Equipment and
compendium allocations overwrote 157 bytes of native overworld map data,
changing seven existing return destinations. Both allocations now use bounded,
owned storage outside the map; final builds guard the complete native data
region against the pristine original. Overworld banner/custom-name allocations
now start at slot 2, so freed persistent slots 0/1 cannot retain an H across
clears. Retired setup-handler storage validates redirects and removes only its
old relocations; battle-results compaction preserves prior removals.

Candidate `build-out/smtds-en-library-fix.iso`, SHA-256
`85dc16f91dd1f25f8571290b374149adcbfc37d800745f1acea0c0dddefdb4e0`; matching xdelta reconstruction passes.
Final ISO map/queue audit passes, 11 overworld tests and 14 final-ISO compendium
tests pass. Full 154-case suite had two test-contract/configuration failures,
both corrected and passing on targeted rerun; one test skipped. Hardware
transition retest remains pending. Full evidence and limitations:
`artifacts/library_transition_20260910.md`.


## 2026-09-10 — Library transition fixes confirmed on hardware

User retested the corrected build and reported: "H didn't appear. No longer
stuck when entering/exiting library. Hell yeah." Mark both the persistent H
and library entry/exit regression as hardware-confirmed resolved. Current
status and the repair artifact have been updated to replace pending retest.


## 2026-09-10 — Party COMP move-use names remain untranslated

User reported `Maha-AGION` in the top-left party COMP text when a party member
used the move during battle. The catalogs and translated spell lookup contain
`Maragion`, but the separate battle action-text consumer uses the retail compact
name table in regdata section 18. The library-fix ISO and earlier inspected
builds retain that table unchanged. This is missing consumer coverage, not a
regression introduced by the library repair.

Corrected current status to distinguish spell-selection/Analyse coverage and
completed enemy responses from this open party action-name path. Implementation
must connect the action-name consumer to translated names and verify move-use
text. Investigation and status annotation only; no gameplay changes applied.

## 2026-09-10 — Runtime-notes repairs

Addressed `artifacts/tools/playtest-20260910/runtime-notes.md`: shortened the
right-column negotiation reply, repaired both reported broken-English lines,
and replaced all 13 fixed `0x8016` Kyouji references with English EVE text.
The Japanese identity response reads a fixed executable record, not saved
player-name data. The separate dynamic `0x8015` consumer remains open.

Added battle-results glyph call `0x31C50` to the inventory catalog renderer,
covering all 264 translated item names including Normal Ammo. Retains native
fallback and four-drop/reward logic; packed delay slots keep the existing cave
allocation. Added actual negotiation-dispatch and compact-panel CPU fixtures,
and expanded results tests to English drops and uncatalogued fallback.

The compact H/M/... arrangement was traced to original game behavior: maximum
MP zero selects three dots. The relevant instructions, descriptors and datapack
sheet 6 are byte-identical to retail in the rebuilt ISO. Host PPSSPP audio and
WebSocket crashes are not represented as repaired game defects.

Candidate: `build-out/smtds-en-playtest-fixes-20260910.iso`, SHA-256
`4d33c929a0c7cf912842931b9c78f77b390b9f5fdb7e109d9319cd1fa3d13502`.
Static build passed with the exact existing 21 width exceptions; xdelta
reconstruction passed. Fresh PPSSPP visual confirmation remains pending.
Details: `artifacts/playtest_fixes_20260910.md`.

Validation follow-up: full suite passed 159 tests / 8,834 subtests with one
stale hardcoded delay-slot fixture and one Tk module skip. Corrected the fixture
to derive the inventory renderer end from generated code; the complete overworld
module passes on recheck. Production ISO remains the same verified artifact.
