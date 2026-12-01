# RR14 — Dynamic FNAME / LNAME / NNAME Player-Name Inserters

Status: **static complete, runtime pending** (2026-07-16)
ISO: `/tmp/test_rr14_player_name.iso` SHA-256
`b1eacf2abc102ed6bcf0244c82b27300d1f2a64c9085557eaaeff0bb744950cb`
(deterministic across two builds; byte-identical to the same-session
`/tmp/test_rr08.iso` — the RR14 test name exists so runtime traces are
attributable to this build per the verify-trace-build rule)

## 1. Decision record

- Player names must NOT be hardcoded (user, 2026-07-16). DISTRICT/CITY stay
  hardcoded (RR11, accepted).
- **Single-name scheme** (user-selected 2026-07-16): one player name, up to
  8 chars, lives in the native 8-slot NNAME BSS buffer at ELF `0x3F6D04`
  (VMA `0x08BFAD04`). `<FNAME>` (0x8007), `<LNAME>` (0x8006), and `<NNAME>`
  (0x8023) all render it. The 3-slot FNAME/LNAME buffers are never read,
  resized, or repacked → save-data layout untouched. Rationale: FNAME/LNAME
  are only 3 uint16 slots; packing and buffer relocation were both rejected
  as too risky; single-name collapse is standard localization practice.
  Tag usage in translated dialogue: FNAME 69×, LNAME 70×, NNAME 24×.

## 2. Mechanism

Same setup-time injection as RR11 (`rr11_setup_inject`). Three more jump-table
slots redirected to `SETUP_SKIP_FILE` (which jumps to the inject handler):

| Slot | Code | Table entry (file) | Original handler (ELF, verified in source) |
|---|---|---|---|
| 6  | 0x8006 LNAME | `SETUP_TABLE_FILE + 6*4`  | `0x73E4C` |
| 7  | 0x8007 FNAME | `SETUP_TABLE_FILE + 7*4`  | `0x73E70` |
| 35 | 0x8023 NNAME | `SETUP_TABLE_FILE + 35*4` | `0x73F38` |

The inject handler's dispatch chain now tests a1 for
0x801B / 0x801C / 0x8006 / 0x8007 / 0x8023 (delay-slot xori chain); the three
name codes share one `write_player_name` block; an unrecognized word injects
nothing and continues to common teardown (`0x73E28`).

## 3. write_player_name block (ELF `0x13FAC0`, inside the setup-inject handler)

Loop over up to 8 uint16 codes at VMA `0x08BFAD04`, stopping at the first
zero slot. Per code, legacy sequential → type-11 conversion:

| Legacy range | Meaning | Conversion | Type-11 |
|---|---|---|---|
| 0x01–0x0A | '0'–'9' | identity | 1–10 |
| 0x0B–0x24 | 'a'–'z' (CONFIRMED via status strings at ELF ~0x19BFA8) | +26 | 37–62 |
| 0x25–0x3E | 'A'–'Z' (hypothesis: 26 slots ending at あ=0x3F; runtime-verify) | −26 | 11–36 |
| ≥ 0x3F | kana etc. | skipped (no cell written) | — |

Each accepted code is written as a tagged cell (`0x100 | code`) at the last
active row's current column (same row-scan as RR11); the row count is updated
once at the end. Registers used: t0–t2, t5, t7, t8, a0 — the same clobber set
the RR11 blocks already use before common teardown.

## 4. Code changes

All in `tools/patch_dialogue_reroute.py`:
- new `lhu()` encoder helper;
- RR14 constants (`*_SETUP_TABLE_FILE`, `ORIGINAL_*_HANDLER_ELF`,
  `PLAYER_NAME_BUFFER_VMA`, conversion deltas);
- `build_setup_inject_handler()`: 5-way dispatch + `write_player_name`;
- `apply_patch()`: three more table-entry writes;
- `verify_static()`: source-value checks for slots 6/7/35, patched-value
  checks, 4× common-teardown returns, player-block instruction checks
  (buffer address load, lhu, tag ori, both conversion addius), allowed-region
  additions.
`tools/patch_negotiation_reroute.py`: three table-entry ranges added to its
allowed-regions set.

## 5. Deviation from the RR14 packet

RR10's inert ingest-cave name handler (file `0x13F188`) and its cave branches
were NOT removed in this pass — they are unreachable (control words never
reach the ingest cave) and were left so the runtime-confirmed RR11 build
differs from this build only by the RR14 additions. Removal is a follow-up
cleanup once RR14 is runtime-confirmed.

## 6. Runtime test plan (pending)

1. Start a new game; enter a player name using full-width CAPS on the
   existing JP entry screen (user reports caps codes reach NNAME).
2. Advance to any dialogue containing `<NNAME>`/`<FNAME>`/`<LNAME>` and
   confirm the entered name renders in type-11 English at the inline
   position, no JP overlay, no crash.
3. If caps render as wrong letters, the 0x25='A' hypothesis is off — dump
   the 8 uint16s at `0x08BFAD04` in PPSSPP while the name is set and adjust
   `LEGACY_UPPER_TO_T11_DELTA`/ranges accordingly.
4. A name with no Latin-range codes (e.g., pure kana) should render nothing
   where the tag appears (cells skipped) — confirm no crash.

Lowercase entry requires RR15 (entry-screen patch) and is not testable yet.

## 7. v2 correction — real name buffer + grid code space (2026-07-16)

Runtime test of v1 rendered a **blank** where the name should be (screenshot:
"DDS-NET: Mail for .") — handler ran (no JP overlay, no crash → jump-table
redirect works) but skipped every code.

Root causes found via savestate RAM analysis (`ULJM05053_1.02_0.ppst`,
zstd-decompressed; RAM block starts at raw offset 0x48 in the chunk stream;
mapping verified by exact 64-byte match of the setup-inject cave at its VMA):

1. **The staging buffer `0x3F6D04` is all zero at runtime.** The original JP
   handler blocks (disassembled at ELF `0x73E4C`/`0x73E70`/`0x73F38`) do NOT
   copy the name — they only pass the staging pointer to `sub_7352C`. The
   lazy fill happens elsewhere and never ran in our build.
2. **The real entered nickname lives in module BSS at ELF `0x5712C4`
   (VMA `0x08D752C4`)** — null-terminated uint16 grid codes, inside
   PT_LOAD[1] memsz (BSS end `0x5844E0`), plus a transient heap copy at
   ~`0x09537170` (u32-widened). Confirmed live in the user's PPSSPP session.
3. **Name-entry grid code space: fullwidth 'A' = 0xDC** ("MIKE" is stored as
   `E8 E4 E6 E0`). The v1 hypothesis (A=0x25 in the status-string code space)
   was a different code space entirely and matched nothing.

v2 changes: `PLAYER_NAME_BUFFER_ELF = 0x5712C4`; conversion is now
`code − 0xDC`, guard `< 26`, `+ 11` → type-11 caps 11–36. Digits and
lowercase grid codes are unknown — skipped until RR15 defines them (RR15
picks lowercase grid codes when patching the entry grid, then this mapping
gets extended).

ISO: `/tmp/test_rr14_player_name_v2.iso` SHA-256
`793e4ce8f3d934ee4d42e092f5e9a52238d7aab4ce2d0104f0c95b6a356e9b36`
(deterministic across two builds).

Expected on retest: "DDS-NET: Mail for MIKE." — caps name from the NNAME
entry rendered by all three tags.

Savestate analysis notes (reusable): PPSSPP `.ppst` = 16-byte header +
version/title strings, zstd frame at offset 176; decompressed stream is
chunk-sectioned ("SaveStart", "Memory" at 0x28); PSP RAM begins at raw
offset 0x48, flat through at least the 0x089xxxxx–0x08Dxxxxx range. NOTE:
one text-region mismatch vs the file was observed around VMA `0x08892EBC`
(RAM held different code than the relocated file bytes) — unexplained,
did not affect this analysis, but do not assume RAM==file globally.

## 8. v2 runtime CONFIRMED; v3 fixes overflow + spacing (2026-07-16)

v2 runtime test: **player name renders correctly** ("DDS-NET: Mail for MIKE.",
"Nice to meet youMIKE, where do you live?", "this is the MIKE residence").
RR14's core mechanism is confirmed working. Two defects observed:

1. **End-of-line truncation/corruption**: a name tag at the end of a nearly
   full 40-cell row rendered only "MIK" and leaked a character into the next
   row. Cause: `audit_loc_files.py` counted ALL controls as zero-width, so
   lines never budgeted the 8 rendered cells; and `write_player_name` had no
   column clamp, so cells at column >= 40 spilled into the next row's
   storage (160-byte stride).
2. **Missing spaces** around tags in the source text ("youMIKE"), same class
   as RR11's "City?Tokyo".

v3 changes:
- Cave: `write_player_name` clamps at column 39 (`sltiu $t8,$t5,40` before
  each store; stops when the row is full). City/district blocks are not
  clamped (their fixed 5/10-cell widths are now budgeted by the audit).
- `audit_loc_files.py`: new `INSERTER_WIDTHS` (names/DNAME=8, DISTRICT=10,
  CITY=5) counted as visible cells; `choose_break` guards against splitting
  inside a tag's phantom-cell run and against int-valued control events.
  Re-run found 41 violations -> 41 breaks inserted, now max 40 / 0 violations
  (changes: `artifacts/tools/rr14_tag_width_audit/changes.json`).
- New `tools/fix_inserter_spacing.py`: idempotent pass ensuring a space
  between tags and adjacent letters/digits/punctuation; 17 spaces inserted
  across 7 files (also fixes RR11's "City?Tokyo" cosmetic follow-up).

ISO: `/tmp/test_rr14_player_name_v3.iso` SHA-256
`6b9cffc62784114a3a6eef06119b83eff78a82b61eafd2f55dd6ed7130df25a6`
(deterministic across two builds).

Retest focus: the same "Kumiko, right? MIKE?" line (now pre-broken/spaced),
plus any long line containing the name near its end — expect the full name,
no stray characters on the following row.
