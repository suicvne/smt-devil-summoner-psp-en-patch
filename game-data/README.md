# game-data/

Working copies of the retail game's own data, extracted from **your** ISO.

## What is and isn't tracked

Only files this project has actually modified belong in the repository.
Everything here that is a byte-for-byte extract of Atlus's data is
gitignored — it stays on disk because the build, the tests, and the
translation work all read it locally, but it is never committed.

| Path | Tracked | Why |
| --- | --- | --- |
| `*.bin`, `*_sections/*.bin`, `*_sections/*.mig` | no | unmodified game data and art |
| `sprites/` | no | unmodified game art |
| `text/` | no | the game's own Japanese script, unmodified |
| `*_sections/archive_manifest.json` | yes | archive layout this project derived |
| `tables/*.tbl` | yes | glyph-mapping tables this project produced |

The English side of the translation lives in `translated/`, and *that* is
tracked — it is the project's own work.

## Regenerating it

The **binary** side works today, from the CLI:

```
python tools/lib/iso9660.py extract <base.iso> /PSP_GAME/USRDIR/regdata.bin game-data/regdata.bin
python tools/lib/archive.py extract game-data/regdata.bin game-data/regdata_sections
```

`iso9660.py` pulls the four archives (`flwdat/eve_files.bin`, `regdata.bin`,
`datapack.bin`, `statusw.bin`); `archive.py` splits them into `*_sections/`
with an `archive_manifest.json`, and `archive.py verify` proves the roundtrip.

The **text** side has no working extractor. The Shift-JIS scripts that built
`game-data/text/` are kept as reference in
[`docs/history/sjis-pipeline/`](../docs/history/sjis-pipeline/), but they
depend on paths and on `dumpme.txt`, all of which Phase 1 and Phase 2 replaced
— they will not run as-is. Supplying a real replacement is a Phase 5 task.

Until then a fresh clone cannot rebuild `game-data/text/` from a base ISO.
Your local copy is complete: all 21 Japanese dialogue files are present.
