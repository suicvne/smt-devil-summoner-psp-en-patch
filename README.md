# Shin Megami Tensei: Devil Summoner (PSP) — English Translation

An English fan translation of the Japanese PSP release of *Shin Megami Tensei:
Devil Summoner* (`ULJM05053`), along with the toolchain that builds it.

The goal is a natural-reading English script that also brings terminology in line
with modern Shin Megami Tensei and Persona games (for example, `MAHA-AGION` becomes
**Maragion**). The tooling is meant to let anyone build, modify or fork the patch,
including for another language.

> **Status: playable work-in-progress.** All story, NPC, battle and negotiation
> dialogue is translated and runs through a new English text renderer. Most menus,
> item and spell names, help text and the status screens are in English. Some
> screens and dynamic text are still Japanese; see [Known gaps](#known-gaps). No
> complete playthrough on the patched build has been verified yet.

> **AI disclosure:** AI was used to develop both the patch and its tools, and to
> produce the first-pass translation. A human reviews the translation message by
> message and tests the patch in-game. See [AI usage](#ai-usage).

---

## Applying the patch

You need your own copy of the Japanese UMD image. Its SHA-256 must match exactly:

| File | SHA-256 |
| --- | --- |
| `Shin Megami Tensei - Devil Summoner (Japan, Asia).iso` | `48e53b79dffc0ae4ed10a94328f6447278c1669d7acaa130f7b287fae86b6c9c` |

Patches are in [`release/`](release/):

| Patch | Built | Patched ISO SHA-256 | Notes |
| --- | --- | --- | --- |
| **`smtds-en-20260917.xdelta`** (recommended) | 2026-09-17 | `c6b030962de7797af816baf1413ef02b18865a41fedf4b48432619e14bd4baec` | Current source tree. Includes every fix below. |
| `smtds-en-20260910-title.xdelta` | 2026-09-10 | `9c427029749808d309e02cb0420f1b9444becfd8f2e36fadb69ac4eca3dd898a` | Previous long-playtest build. Has the overworld/library transition bug; kept for reference. |

Apply with any xdelta3 tool ([Delta Patcher](https://github.com/marco-calautti/DeltaPatcher),
xdelta UI, or the command line):

```sh
xdelta3 -d -s "Shin Megami Tensei - Devil Summoner (Japan, Asia).iso" \
  release/smtds-en-20260917.xdelta smtds-en.iso
```

The output is the same size as the original (409,468,928 bytes). It launches
as **"SMT Devil Summoner (EN)"**. Tested in PPSSPP and on real hardware (PSP Go).

### What changed between the two patches

The 2026-09-17 build adds the following to the 2026-09-10 "title" build. The font,
launcher icon and all other sprite edits are identical; the only art change is the
title-screen version stamp, which goes from "EN v0.8 9/10/26" to "EN v0.9 9/17/26".

- **Overworld/library transition fix.** The older build modified 157 bytes of native
  overworld map data. This could leave a stuck "H" banner, trap the player when
  entering or leaving the library, or place the player off the map grid after leaving
  some buildings (reported at Yatou Building in Yarai). The newer build leaves that
  data byte-identical to retail. The library fix was confirmed on hardware.
- Battle reward drops now show English item names (all 264 catalog names).
- Negotiation: the fixed "who are you" answer now reads "Kyouji Kuzunoha" in all 13
  uses. Overflowing replies and two broken-English lines are fixed.
- Dialogue flow and overflow passes over `loc_0000` and `loc_0002` (including the
  Yatou Building police officer) and an awkward-phrasing sweep.
- New **"Type 4" plain black window border** in Config. Confirmed in-game: it can be
  selected, draws correctly and persists across save/load.

---

## How complete is it?

Counts come from `translated/manifest.json` and the build's coverage audit. "Visually
confirmed" means it was checked in-game in PPSSPP or on a PSP. Everything else
passes the offline CPU-emulation tests and build checks.

| Area | Coverage | Notes |
| --- | --- | --- |
| Story, NPC, battle and negotiation dialogue (`eve_files.bin`, 21 banks) | **10,204 / 10,204 entries** | New English renderer: 40-cell rows, proportional Latin font with measured kerning. Core paths visually confirmed. 21 known lines slightly exceed their pixel budget. |
| Fixed system messages (EBOOT) | **113 / 113** | Visually confirmed in play. |
| Menu/UI strings (EBOOT menu region) | **157 / 157** | |
| Config screen | **27 / 27** | Visually confirmed, including the Triangle glyph. |
| Item & equipment names | **264 / 287** | 14 slots are unused. 9 use glyphs nobody has identified yet. Shops, inventory, equipment, battle item lists and rewards confirmed. |
| Spell & skill names | **208 / 255** | The other 47 slots are unused. Spell lists in battle/field menus, Analyse and the compendium. |
| Item / spell / service help text | 458 item + 68 menu + 149 service records | 19 item-help records not yet translated. |
| Demon names | **306 / 319** | 13 slots are runtime-generated or boss placeholders and show `??` by design. |
| Compact names (regdata section 18) | 304 / 304 | But see the party COMP gap below. |
| Enemy COMP responses (escape/taunt) | 108 / 108 slots | 20 are legitimately empty. Visually confirmed. |
| Locations, compass, elevator floors, overworld city/district banner & destinations | Complete | Visually confirmed. |
| Fusion chart, Goumaden/service menus, compendium list & status pages, battle results, auto-equip | Complete | Fusion chart, Goumaden layout, compendium list and results visually confirmed. Compendium status pages not yet checked in-game. |
| Player-name inserters (name / district / city in dialogue) | Working | Uppercase names confirmed. |
| Sprites with baked-in Japanese | 12 sheets + launcher icon hand-edited (stored as pixel patches) | Title logo and copyright line with version stamp "EN v0.9 9/17/26" (`datatit`); status screen labels, icons, overlays and personality names (`statusw`); `ICON0.PNG`. |

Overall, nearly all text is translated. The remaining work is the handful of
untranslated screens below, plus a full-game QA pass.

### Known gaps

- **Party COMP action names.** When a party member uses a move, the top-left battle
  text still shows the retail compact name (e.g. `Maha-AGION` instead of `Maragion`).
  This consumer still reads the original regdata table.
- **Fusion symbol legend.** The explanation text is still Japanese.
- **Name entry** still uses the original Japanese input grid. Uppercase Latin names
  work in dialogue; lowercase input (RR15) is unfinished.
- **Dynamic insertions.** Item names inserted into dialogue and the dynamic
  negotiation insertion `0x8015` are not rerouted yet.
- **Section 14 confirmations** 11/17 (Yes/No layout) and 15/55 (need dynamic item or
  demon names).
- **9 item names** use glyph codes `0x0621`–`0x0667`, which haven't been identified.
- Goumaden's custom `unit_pack.bin` font and datapack section 2 are not mapped yet.
- Cosmetic issues: a stray leading space on the "Message" label, 21 known slight
  overflows, and no line break between the two sentences in one DISTRICT/CITY line.

[`STATUS.md`](STATUS.md) is the detailed tracker, with evidence for each item. It is
a snapshot from 2026-09-17. [`STATUS_LOG.md`](STATUS_LOG.md) has the full history.
Fusion race abbreviations are listed in [`distribution/README.md`](distribution/README.md).

---

## How it works

The Japanese game draws dialogue from pre-rendered 16×16 kanji cells, which can't
hold readable English. Instead of redrawing those cells, the patch:

- **reroutes dialogue and negotiation choices** in the EBOOT to the game's own
  proportional bitmap font (type-11, `datapack.bin` section 9), using code caves.
  Missing punctuation glyphs are injected into the atlas. English is encoded as
  compact 16-bit codes in `eve_files.bin`
  ([`docs/reroute/`](docs/reroute/README.md),
  [`artifacts/rr05_dialogue_patch.md`](artifacts/rr05_dialogue_patch.md),
  [`artifacts/rr07_eve_encoding.md`](artifacts/rr07_eve_encoding.md));
- **hooks each menu/list renderer** (shops, inventory, spells, compendium,
  analysis, overworld, results…) so it reads translated catalogs instead of the
  retail Shift-JIS records;
- **rewrites fixed-slot strings** in the EBOOT and the size-table archives
  (`regdata.bin`) in place, never resizing an archive;
- **re-imports edited sprite sheets** (MIG format) after all text and font patches;
- **verifies everything statically:** base hashes, extent-only writes, a
  byte-identical check of every region outside the declared extents, and an xdelta
  round-trip.

The engineering write-ups for each patch are in [`artifacts/`](artifacts/). Builds
write their verification reports to `artifacts/tools/` locally; that folder isn't
tracked.

---

## Building from source

### Requirements

- Python 3 (built and tested with 3.15)
- `xdelta3` (`brew install xdelta`, or your distro's `xdelta3` package)
- Python packages: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
- The preview tool also needs Tk (`brew install python-tk` on macOS).

### Base game files

Put these in `smtds-psp-base/` (symlinks work). See
[`smtds-psp-base/README.md`](smtds-psp-base/README.md).

| File | SHA-256 |
| --- | --- |
| `Shin Megami Tensei - Devil Summoner (Japan, Asia).iso` | `48e53b79dffc0ae4ed10a94328f6447278c1669d7acaa130f7b287fae86b6c9c` |
| `ULJM05053_EBOOT.BIN` (decrypted `PSP_GAME/SYSDIR/EBOOT.BIN`) | `740350f0dc9969662475633f6fceee148d98214256b762aaa7f8efd612f3ca60` |

### One-command build

```sh
.venv/bin/python tools/build/build_release.py
```

This produces `build-out/smtds-en.iso`, `build-out/smtds-en.xdelta` and a
`-release.json` note. On a clean checkout it:

1. extracts the four retail archives into `game-data/` (gitignored);
2. builds a text-only stage-1 ISO;
3. extracts every sprite sheet from it into a temporary workspace and applies the
   pixel patches in `translated/sprite-patches/`;
4. runs the full build with the documented 21-overflow baseline
   (`tools/build/pixel_overflow_baseline.json`) and writes the xdelta.

The build is deterministic. Building this tree reproduces the
`smtds-en-20260917.xdelta` ISO hash exactly. Existing outputs are never
overwritten.

`tools/build/build_iso.py` is the underlying builder. Run it directly when you
want to control the work dir, report path, sprite folder or overflow handling.

### Editing the translation

- **Dialogue** lives in `translated/eve/loc_NNNN.json` as `jp`/`en` pairs with
  control tags (`<PAUSE>`, `<CLEAR>`, `<END>`, name inserters…). Lines wrap at 40
  cells.
- **Menus and catalogs** are in `translated/eboot/`, `translated/regdata/` and
  `translated/ui/`. After changing record counts, run
  `python tools/lib/translation_manifest.py --write`.
- **Preview tool:** `tools/preview/run_preview.sh` opens a Tk workspace that renders
  dialogue with the real in-game font from your ISO. It flags 40-cell and pixel-width
  overflow, and has search. See [`tools/preview/README.md`](tools/preview/README.md).
  `tools/preview/scan_awkwardness.py` and `fix_overflows.py` support bulk review
  passes.
- **Sprites:** the repository never stores sprite sheets, edited or not, because they
  are retail art. Each edit is kept as a pixel patch (changed pixels, mask and hashes)
  in `translated/sprite-patches/`. Run `build_release.py --init-sprite-workspace`
  once to get every sheet, with current patches applied, in the gitignored
  `translated/sprites/`. Edit there; later builds use that folder directly. Run
  `build_release.py --export-sprite-patches`, then commit `translated/sprite-patches/`.
  Details: [`translated/sprites/README.md`](translated/sprites/README.md).
- **Launcher title:** `translated/launcher_title.json`, or `--title` at build time.

### Tests

```sh
.venv/bin/python -m pytest
```

The suite (206 tests, 8,859 subtests) runs the patched EBOOT code under
Unicorn MIPS emulation and checks rendered output against the catalogs. It needs
the base files above and an extracted `game-data/`. Running `build_release.py`
once sets that up. Without them most tests error out.

---

## Repository layout

```
release/            Distributable xdelta patches
translated/         The translation itself: dialogue, menu and catalog JSON, sprite pixel patches
tools/
  build/            build_release.py (one command), build_iso.py, overflow baseline
  patchers/         EBOOT reroutes, catalog writers, glyph injection, sprite pipeline
  lib/              ISO9660, archive and MIG formats, glyph tables, release/xdelta helpers
  extractors/       Japanese source extractors
  audits/           Width, spacing, control-tag and coverage audits
  preview/          Tk translation preview and review tooling
  tests/            Unicorn-based CPU tests for every patch
game-data/          Archive manifests and glyph tables; retail extracts are gitignored
game_layout.json    ISO extents, dialogue locations, expected hashes
artifacts/          Per-patch engineering write-ups (build reports land in artifacts/tools/, untracked)
docs/               Reroute design, file formats, reverse-engineering notes
distribution/       End-user notes shipped with the patch (fusion race key)
smtds-psp-base/     Drop folder for your base ISO/EBOOT (never tracked)
```

Reverse-engineering and the native port continue in a separate repository. This
repository only covers the PSP English patch.

---

## AI usage

This project was developed with substantial AI assistance:

- **Patch and tools.** AI coding assistants were used for the reverse engineering
  behind the patch, the EBOOT patches themselves (MIPS code caves and renderer
  hooks), the build, extraction and sprite tooling, the preview tool, and the test
  suite. They also wrote most of the engineering write-ups in `artifacts/` and much
  of this documentation. The human maintainer directs the work, decides what gets
  merged, and verifies results in-game.
- **Translation.** A local Qwen3.5 model produced the first-pass JP→EN translation,
  in chunks because the script files are too large to process whole. A human then
  reviews every message in the game through the preview tool, checking that the
  text:
  - reads and flows well;
  - doesn't overflow;
  - makes sense, including in the context of Soul Hackers;
  - doesn't feel dry.
- **Art.** The sprite edits (title logo, status screen, launcher icon) were made by
  hand.

Testing is done by a human in PPSSPP and on real hardware (PSP Go). The automated
tests check that each patch behaves as intended. They don't replace playing the game.

## License

The tools, patches and translation in this repository are released under the
[GNU General Public License v3.0](LICENSE). You're free to use, modify and
redistribute them, including to build a patch for another language. Modified
versions you distribute must also be released under GPL-3.0, with source.

## Legal

This repository contains no game data. You must supply your own legally obtained copy
of the game; only the xdelta patches are distributed. *Shin Megami Tensei: Devil
Summoner* is © ATLUS / SEGA. This project is not affiliated with or endorsed by them.
