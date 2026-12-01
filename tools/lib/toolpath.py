"""Reassemble the flat `tools/` import namespace.

The pipeline's modules import each other by bare name -- `import base_files`,
`import patch_native_grid as grid`, `import test_menu_ui as t` -- which worked
while all of them sat in one directory.  They are now grouped by role, so that
flat namespace has to be rebuilt at import time instead of being a side effect
of where the files happen to live.

Every module under `tools/` starts with a four-line bootstrap that puts this
file's directory on `sys.path` and imports it; importing it once is enough,
since `sys.path` is process-wide.  Group the modules differently and this is
the only file that needs to change.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]

for _group in sorted(TOOLS_DIR.iterdir()):
    if not _group.is_dir() or _group.name.startswith((".", "_")):
        continue
    _entry = str(_group)
    if _entry not in sys.path:
        sys.path.insert(0, _entry)
