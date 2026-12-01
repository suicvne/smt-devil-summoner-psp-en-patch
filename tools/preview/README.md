# Devil Summoner translation preview

Native Tk workspace for reviewing the repository's English translation sources.
It does not run a web server or modify an ISO.

Run from the repository root:

```sh
tools/preview/run_preview.sh
```

Choose **Open Translation Project…** and select the repository's `translated/`
directory. Then select a Devil Summoner ISO through **Choose ISO…**. The tool
reads the type-11 atlas directly from that ISO; it has no bundled image fallback.
The selected ISO path is stored only in `<repository>/.preview-tool.local.json`,
which is ignored by Git. The last successfully opened project folder is also
remembered in the preview tool’s own repository-local settings and reopened on
launch, along with its saved ISO. The project picker starts in that folder.
Each project also remembers its last tab, dialogue file and entry, and selected
record in each catalog tab. Missing files or entries fall back to the default
selection. Navigation settings stay local alongside the ISO path.
If the folder is no longer available, choose **Open Translation Project…** again.

The **Dialogue** tab is the editable first-release workflow. Pick a
`loc_*_EN.txt` bank, select an entry, preview its EVE controls and pages, scan
for the 40-cell/pixel-width overflow conditions, and save the entry after
confirmation. Switching entries, banks, projects, or tabs asks whether to save,
discard, or cancel unsaved dialogue edits.

Use **Search all dialogue** and press Enter or click **Search** to find text,
filenames, or entry numbers across all dialogue banks. Search ignores case and
line breaks and includes unsaved text in the current entry. Select a result to
open its file and entry; the usual save/discard/cancel prompt protects current
edits. Run the search again after edits to refresh the results.

**System & menus**, **Shops & services**, and **Compendium & names** discover
all currently known catalog files and provide searchable, read-only metadata.
Compass-location records additionally preview the production font and dynamic geometry (the surrounding compass shell is schematic): names without a floor use the compact one- or two-line form, names with a floor stay on one line, and the compass panel expands left around the text while retaining its x=406 right edge. Set the signed floor control to preview the floor suffix. Other catalogs remain metadata-only until their ISO-derived renderer and validator are implemented.

An original Japanese or patched ISO can be selected. When the selected ISO has
the baseline JP type-11 atlas, the previewer applies the repository's production punctuation injector in a temporary directory, then decodes that
result. The ISO is never written or replaced; the status line identifies this
as a temporary production font patch.

**Scan for Awkwardness** reviews the loaded dialogue bank, including unsaved
changes to the current entry. It suggests reflow when adjacent phrase fragments
fit within both the actual pixel width and 40-cell limit, and flags stranded
words, empty rendered rows, suspicious punctuation, repeated words, and a few
known proofreading errors from the flow pass. Double-click a result to open its
entry and box. It requires the ISO font, changes no text, and should be rerun
after edits. These are rule-based review hints, not a comprehensive grammar,
translation-fidelity, or character-voice assessment; intentional speech may be
flagged. Use **Scan overflows** separately to check hard display limits.

For a batch run, use the same Python runtime as the preview:

```sh
"$PREVIEW_PYTHON" tools/preview/scan_awkwardness.py
"$PREVIEW_PYTHON" tools/preview/scan_awkwardness.py --apply
```

Set `PREVIEW_PYTHON` to a Python executable with Tk and Pillow. The default run
only scans; `--apply` saves conservative phrase reflow and the explicit
`artifical`/`still unconsciousness` corrections. It preserves control tokens,
skips sentence-ending boundaries and long blank separators, and rejects changes
that increase the number of overflow findings. It uses production glyph metrics
without opening an ISO. This is a mechanical pass, not a general grammar rewrite.
Reports go to `artifacts/awkwardness-review/` (override with `--report-dir`).
`manual-review.md` contains wording/punctuation findings, `layout-review.md`
contains remaining reflow hints, and `overflows.md` contains hard display issues.
Common vocal repetitions and the preview's repeated sample names are separated
into `expressive-review.md`. `results.json` describes the latest scan;
`edit-log.json` records before/after text from the last `--apply` run.

An overflow-only pass is available with
`"$PREVIEW_PYTHON" tools/preview/fix_overflows.py --apply` (omit `--apply` for a
proposal). It rewraps overflowing entries without changing words or control-token
order and saves only entries that fit all three rows, 40 cells per row, and the
296-pixel text area, including an eight-W player-name stress check. Unknown
controls and entries needing shortening or paging decisions are left for review.
Results and exact edits are written to `artifacts/overflow-review/results.json`;
`manual-review.md` includes the remaining English entries and Japanese source.
Rerun `scan_awkwardness.py` afterward to refresh the general reports.
