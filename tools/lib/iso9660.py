#!/usr/bin/env python3
"""Minimal read-only ISO9660 indexer plus fixed-extent patch builder."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import struct
from pathlib import Path

SECTOR = 2048


def record(data: bytes, offset: int) -> dict | None:
    length = data[offset]
    if not length:
        return None
    raw = data[offset:offset + length]
    name_len = raw[32]
    return {
        "length": length,
        "lba": struct.unpack_from("<I", raw, 2)[0],
        "size": struct.unpack_from("<I", raw, 10)[0],
        "flags": raw[25],
        "name": raw[33:33 + name_len],
    }


def index_iso(path: Path) -> dict[str, dict]:
    with path.open("rb") as f:
        f.seek(16 * SECTOR)
        pvd = f.read(SECTOR)
        if pvd[0] != 1 or pvd[1:6] != b"CD001":
            raise ValueError(f"{path} does not contain an ISO9660 primary volume descriptor")
        root = record(pvd, 156)
        assert root is not None
        result: dict[str, dict] = {}

        def walk(entry: dict, parent: str) -> None:
            f.seek(entry["lba"] * SECTOR)
            directory = f.read(entry["size"])
            offset = 0
            while offset < len(directory):
                if directory[offset] == 0:
                    offset = ((offset // SECTOR) + 1) * SECTOR
                    continue
                child = record(directory, offset)
                assert child is not None
                child["record_offset"] = entry["lba"] * SECTOR + offset
                offset += child["length"]
                if child["name"] in (b"\x00", b"\x01"):
                    continue
                name = child["name"].decode("ascii").split(";", 1)[0]
                full = f"{parent}/{name}"
                result[full.upper()] = child
                if child["flags"] & 2:
                    walk(child, full)

        walk(root, "")
        return result


def lookup(index: dict[str, dict], iso_path: str) -> dict:
    key = ("/" + iso_path.lstrip("/")).upper()
    if key not in index:
        raise KeyError(f"path is absent from ISO: {iso_path}")
    return index[key]


def extract(iso: Path, iso_path: str, output: Path) -> None:
    entry = lookup(index_iso(iso), iso_path)
    with iso.open("rb") as f:
        f.seek(entry["lba"] * SECTOR)
        data = f.read(entry["size"])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    print(f"{iso_path}: LBA 0x{entry['lba']:X}, {len(data)} bytes -> {output}")


def build(source: Path, output: Path, replacements: list[str]) -> None:
    index = index_iso(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)
    source_size = source.stat().st_size

    with output.open("r+b") as out:
        for spec in replacements:
            if "=" not in spec:
                raise ValueError(f"replacement must be ISO_PATH=HOST_PATH: {spec}")
            iso_path, host_text = spec.split("=", 1)
            host = Path(host_text)
            data = host.read_bytes()
            entry = lookup(index, iso_path)
            if len(data) != entry["size"]:
                raise ValueError(
                    f"{iso_path}: replacement is {len(data)} bytes, ISO extent is {entry['size']} bytes"
                )
            offset = entry["lba"] * SECTOR
            out.seek(offset)
            out.write(data)
            out.flush()
            out.seek(offset)
            verify = out.read(len(data))
            if verify != data:
                raise IOError(f"verification failed for {iso_path}")
            print(f"patched {iso_path} @ 0x{offset:X}: sha256={hashlib.sha256(data).hexdigest()}")

    if output.stat().st_size != source_size:
        raise IOError("output ISO size changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_extract = sub.add_parser("extract")
    p_extract.add_argument("iso", type=Path)
    p_extract.add_argument("iso_path")
    p_extract.add_argument("output", type=Path)
    p_build = sub.add_parser("build")
    p_build.add_argument("source", type=Path)
    p_build.add_argument("output", type=Path)
    p_build.add_argument("replacements", nargs="+")
    args = parser.parse_args()
    if args.command == "extract":
        extract(args.iso, args.iso_path, args.output)
    else:
        build(args.source, args.output, args.replacements)


if __name__ == "__main__":
    main()
