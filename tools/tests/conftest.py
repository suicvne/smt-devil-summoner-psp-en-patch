"""Shared pytest setup for the tools test suite.

Run the suite from the repository root:

    .venv-rr/bin/python -m pytest

Two things happen here that the individual modules cannot do for themselves:

1. `tools/` is grouped into role directories but its modules import each other
   by bare name, so the flat namespace is rebuilt (`tools/lib/toolpath.py`)
   before collection starts. Each test module also does this itself, so it
   still runs standalone under `unittest`.

2. The runtime split is made visible. `test_preview_workspace.py` imports
   `tools/preview/preview.py`, which needs Tk; `.venv-rr` has no `_tkinter`, so
   that module raises `unittest.SkipTest` at import and pytest reports it as a
   skip instead of a collection error. No `--ignore` flag is needed, and the
   skip is reported rather than silently dropped. To actually execute those 7
   tests, use the Tk runtime `tools/preview/run_preview.sh` probes for:

       <tk-python> -m unittest tools.tests.test_preview_workspace

`pytest.ini` at the repository root supplies `testpaths` and `-n auto`; see
its comments for why parallel is the default.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace
