# Shift-JIS pipeline — reference only

**Nothing here is part of the build.** No live module imports it, and the
directory is deliberately outside `tools/`, because
`tools/lib/toolpath.py` puts every `tools/` subdirectory on `sys.path` —
a copy parked under `tools/` would be importable by bare name and could get
wired into the builder by accident.

## Why it is kept

This is the pre-re-route tooling. The *patching* half of it was superseded by
the type=8 re-route and was deleted outright in the Phase 2 cleanup. The
*extraction* half was not superseded by anything, and is the only record of
how the Japanese text was decoded out of the game's archives.

| File | What it did |
| --- | --- |
| `text_encoding.py` | the Shift-JIS mapping: `CONTROL_CODES`, `REGDATA_NAME_CODES`, the `smt_ds.tbl` builder |
| `extract_eve_text.py` | `eve_files.bin` → the 21 `loc_*.txt` Japanese dialogue dumps |
| `extract_regdata_names.py` | `regdata.bin` section 18 → compact name list |
| `extract_eboot_text.py` | fixed-slot EBOOT text candidates |
| `extract_jp_assets.py` | orchestrator that chained the four above |

## It will not run as-is

- `extract_eve_text.py` reads `dumpme.txt`, which Phase 1 deleted and replaced
  with `game_layout.json` (read via `tools/lib/base_files.py`).
- `extract_jp_assets.py` shells out to `JPtoEN/iso9660.py` and `tools/…` paths
  that no longer exist. The equivalents are `tools/lib/iso9660.py` and
  `tools/lib/archive.py`, both of which still have working CLIs.
- Output paths point at `JPtoEN/extracted/`, now `game-data/`.

Treat it as documentation of the decoding, not as a runnable pipeline.

## What still works today

The binary side of extraction is intact and CLI-driven:

- `tools/lib/iso9660.py extract` — pull `eve_files.bin`, `regdata.bin`,
  `datapack.bin`, `statusw.bin` out of a base ISO
- `tools/lib/archive.py extract|pack|verify` — split those into `*_sections/`
  with an `archive_manifest.json`, and prove the roundtrip
- `tools/lib/mig.py` — MIG textures

The gap is the **text dump** step only. Closing it — a real extractor that
rebuilds `game-data/text/` from a base ISO — is a Phase 5 task; see
`game-data/README.md`.
