#!/usr/bin/env python3
"""Decode the complete 113-record native fixed-message table from verified JP inputs."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import json
import struct
from pathlib import Path

import extract_demon_names as native
import patch_eboot_fixed_messages as fixed

RECORD_COUNT = fixed.RECORD_COUNT
CONTROL_NAMES = {value: key for key, value in fixed.CONTROL_TOKENS.items()}
CONTROL_NAMES[0x8001] = "<NEWLINE>"


def extract(eboot: bytes, regdata: bytes) -> dict:
    if fixed.sha256(eboot) != fixed.KNOWN_EBOOT_SHA256:
        raise ValueError("unexpected JP EBOOT SHA-256")
    chars = native.character_table(regdata)
    records = []
    for index in range(RECORD_COUNT):
        offset = fixed.TABLE_FILE + index * fixed.RECORD_SIZE
        units = list(struct.unpack_from("<23H", eboot, offset))
        if 0x8000 not in units:
            raise ValueError(f"record {index:#x} lacks END")
        end = units.index(0x8000)
        if any(units[end + 1:]):
            raise ValueError(f"record {index:#x} has nonzero data after END")
        text = []
        controls = []
        for code in units[:end + 1]:
            if code in CONTROL_NAMES:
                controls.append(code)
                text.append(CONTROL_NAMES[code])
            elif code < len(chars):
                text.append(chars[code])
            else:
                raise ValueError(f"unmapped glyph {code:#x} in record {index:#x}")
        if controls != [0x8003, 0x8000]:
            raise ValueError(f"unexpected native controls for record {index:#x}: {controls}")
        records.append({"index": index, "file_offset": offset,
                        "jp_text": "".join(text), "controls": controls,
                        "source_words": units, "source_hex": eboot[offset:offset + fixed.RECORD_SIZE].hex(),
                        "kind": "native-diagnostic" if index % 16 == 15 else "dialogue"})
    after = fixed.TABLE_FILE + RECORD_COUNT * fixed.RECORD_SIZE
    if 0x8000 in struct.unpack_from("<23H", eboot, after):
        raise ValueError("apparent additional fixed-message record; revisit table boundary")
    return {"format": "native-fixed-messages-v1", "record_count": RECORD_COUNT,
            "source_sha256": fixed.sha256(eboot), "regdata_sha256": fixed.sha256(regdata),
            "table_start": fixed.TABLE_FILE, "table_end_exclusive": after,
            "character_slot_bytes": 3, "character_count": len(chars), "records": records}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/tmp/fixed_messages_jp.json"))
    args = parser.parse_args()
    result = extract(fixed.DEFAULT_EBOOT_IN.read_bytes(), native.read_regdata(native.DEFAULT_ISO))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"Decoded {result['record_count']} records to {args.output}")


if __name__ == "__main__":
    main()
