#!/usr/bin/env python3
"""Make an RR11 setup-trace ISO by restoring only DISTRICT/CITY handlers."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import hashlib
import json
import shutil
from pathlib import Path


EBOOT_OFFSET = 0x28000
FILE_BIAS = 0x80
SETUP_TABLE_ELF = 0x10C308
SETUP_TABLE_FILE = SETUP_TABLE_ELF + FILE_BIAS
DISTRICT_ENTRY_FILE = SETUP_TABLE_FILE + 27 * 4
CITY_ENTRY_FILE = SETUP_TABLE_FILE + 28 * 4
DISTRICT_HANDLER_ELF = 0x73EE0
CITY_HANDLER_ELF = 0x73EF4


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("/tmp/test_rr11.iso"))
    parser.add_argument("--output", type=Path, default=Path("/tmp/test_rr11_dispatch_trace.iso"))
    parser.add_argument("--report", type=Path, default=Path("/tmp/test_rr11_dispatch_trace.json"))
    args = parser.parse_args()

    if args.input.resolve() == args.output.resolve():
        raise ValueError("refusing to modify the source ISO in place")
    shutil.copyfile(args.input, args.output)
    with args.output.open("r+b") as stream:
        stream.seek(EBOOT_OFFSET + DISTRICT_ENTRY_FILE)
        stream.write(DISTRICT_HANDLER_ELF.to_bytes(4, "little"))
        stream.seek(EBOOT_OFFSET + CITY_ENTRY_FILE)
        stream.write(CITY_HANDLER_ELF.to_bytes(4, "little"))

    report = {
        "purpose": "RR11 sub_7352C dispatcher trace",
        "input_iso": str(args.input.resolve()),
        "output_iso": str(args.output.resolve()),
        "output_iso_sha256": sha256(args.output),
        "patched_iso_offsets": {
            "district_jump_table_entry": EBOOT_OFFSET + DISTRICT_ENTRY_FILE,
            "city_jump_table_entry": EBOOT_OFFSET + CITY_ENTRY_FILE,
        },
        "restored_elf_targets": {
            "0x801B_DISTRICT": DISTRICT_HANDLER_ELF,
            "0x801C_CITY": CITY_HANDLER_ELF,
        },
        "runtime_breakpoint": "0x0887752C",
        "warning": "This diagnostic ISO intentionally restores the legacy DISTRICT/CITY setup paths and may show the Japanese overlay; do not use it as the final build.",
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
