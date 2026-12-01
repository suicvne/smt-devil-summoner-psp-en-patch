"""
Generic .bin archive tool for PSP game bundles.

Format:
  u32 count
  u32 sizes[count]        -- size of each section
  bytes sections[count]   -- section data (may have padding between)

Sections are typically MIG.00.1PSP textures. The last section may be
a PSPCHECK footer.

Usage:
  python scripts/archive.py extract <file.bin> <out_dir>
  python scripts/archive.py pack <in_dir> <out.bin> [--allow-resize]
  python scripts/archive.py verify <original.bin> <extracted_dir>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

MIG_MAGIC = b'MIG.00.1PSP\x00'
MANIFEST_NAME = "archive_manifest.json"
SECTION_RE = re.compile(r"^section_(\d{4})\.(?:bin|mig)$")


def find_sections(data: bytes) -> list[tuple[int, int]]:
    """Find all MIG sections by scanning for magic signatures.
    Returns list of (offset, size) for each section.
    """
    migs = []
    for i in range(len(data) - 12):
        if data[i:i+12] == MIG_MAGIC:
            migs.append(i)

    sections = []
    for i, m in enumerate(migs):
        end = migs[i + 1] if i + 1 < len(migs) else len(data)
        sections.append((m, end - m))

    return sections


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_header(data: bytes) -> tuple[int, list[int]]:
    """Parse archive header: returns (count, sizes_list)."""
    if len(data) < 4:
        raise ValueError("archive is too small to contain a section count")
    count = struct.unpack_from('<I', data, 0)[0]
    header_size = 4 + count * 4
    if count > 0x10000 or header_size > len(data):
        raise ValueError(f"invalid section table: count={count}, header_size=0x{header_size:X}")
    sizes = list(struct.unpack_from(f'<{count}I', data, 4))
    return count, sizes


def section_ext(data: bytes) -> str:
    return ".mig" if data.find(MIG_MAGIC, 0, 0x40) >= 0 else ".bin"


def extract(path: Path, out_dir: Path, write_manifest: bool = True) -> None:
    """Extract all sections from a .bin archive."""
    data = path.read_bytes()
    count, sizes = parse_header(data)
    off = 4 + count * 4

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "format": "devil-summoner-size-table-archive-v1",
        "source": str(path),
        "archive_size": len(data),
        "header_size": off,
        "section_count": count,
        "sections": [],
        "trailing": None,
        "sha256": sha256(data),
    }

    for i, sz in enumerate(sizes):
        if off >= len(data):
            break
        original_size = sz
        sz = min(sz, len(data) - off)  # clamp to file boundary
        sec_data = data[off:off + sz]
        ext = section_ext(sec_data)
        name = f"section_{i:04d}{ext}"
        (out_dir / name).write_bytes(sec_data)
        print(f"  {name}: 0x{off:X} - 0x{off+sz:X} ({sz} bytes)")
        manifest["sections"].append({
            "index": i,
            "filename": name,
            "offset": off,
            "size": sz,
            "declared_size": original_size,
            "sha256": sha256(sec_data),
        })
        off += sz

    if off < len(data):
        trailing = data[off:]
        (out_dir / "trailing.bin").write_bytes(trailing)
        print(f"  trailing.bin: 0x{off:X} - 0x{len(data):X} ({len(trailing)} bytes)")
        manifest["trailing"] = {
            "filename": "trailing.bin",
            "offset": off,
            "size": len(trailing),
            "sha256": sha256(trailing),
        }

    if write_manifest:
        (out_dir / MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2) + "\n",
            encoding="utf-8",
        )


def load_manifest(in_dir: Path) -> dict | None:
    path = in_dir / MANIFEST_NAME
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def pack_from_manifest(in_dir: Path, out_path: Path, manifest: dict, allow_resize: bool) -> None:
    """Pack an extracted archive directory using its manifest layout."""
    sections = sorted(manifest["sections"], key=lambda s: s["index"])
    section_data = []
    sizes = []

    for entry in sections:
        path = in_dir / entry["filename"]
        if not path.exists():
            raise FileNotFoundError(f"missing section file: {path}")
        data = path.read_bytes()
        original_size = int(entry["size"])
        if not allow_resize and len(data) != original_size:
            raise ValueError(
                f"{entry['filename']} changed size: {len(data)} bytes, "
                f"expected {original_size}. Use --allow-resize only for non-ISO-layout output."
            )
        section_data.append(data)
        sizes.append(len(data) if allow_resize else original_size)

    trailing_data = b""
    trailing = manifest.get("trailing")
    if trailing:
        trailing_path = in_dir / trailing["filename"]
        if not trailing_path.exists():
            raise FileNotFoundError(f"missing trailing file: {trailing_path}")
        trailing_data = trailing_path.read_bytes()
        if not allow_resize and len(trailing_data) != int(trailing["size"]):
            raise ValueError(
                f"{trailing['filename']} changed size: {len(trailing_data)} bytes, "
                f"expected {trailing['size']}"
            )

    count = len(section_data)
    header = struct.pack('<I', count)
    header += struct.pack(f'<{count}I', *sizes)

    out = bytearray(header)
    for data in section_data:
        out.extend(data)
    out.extend(trailing_data)

    if not allow_resize:
        expected_size = int(manifest["archive_size"])
        if len(out) != expected_size:
            raise ValueError(f"packed archive is {len(out)} bytes, expected {expected_size}")

    out_path.write_bytes(out)
    mode = "resized" if allow_resize else "layout-preserving"
    print(f"Packed {count} sections into {out_path} ({mode}, {len(out)} bytes)")


def section_files(in_dir: Path) -> list[Path]:
    files = []
    for path in in_dir.iterdir():
        if SECTION_RE.match(path.name):
            files.append(path)
    return sorted(files, key=lambda p: int(SECTION_RE.match(p.name).group(1)))  # type: ignore[union-attr]


def pack(in_dir: Path, out_path: Path, allow_resize: bool = False, pspcheck: bool = False) -> None:
    """Pack files from a directory into a .bin archive."""
    manifest = load_manifest(in_dir)
    if manifest:
        pack_from_manifest(in_dir, out_path, manifest, allow_resize)
        return

    files = section_files(in_dir)
    if not files:
        raise ValueError(f"no section_####.bin/.mig files found in {in_dir}")
    section_data = [f.read_bytes() for f in files]
    count = len(section_data)
    sizes = [len(d) for d in section_data]

    header = struct.pack('<I', count)
    header += struct.pack(f'<{count}I', *sizes)

    # If there's an initial gap (for PSPCHECK footer), pad to align
    # Re-pack sections contiguously
    out = bytearray()
    out.extend(header)
    for data in section_data:
        out.extend(data)

    trailing = in_dir / "trailing.bin"
    if trailing.exists():
        out.extend(trailing.read_bytes())

    if pspcheck:
        out.extend(b'PSPCHECK\x00\x00\x00')

    out_path.write_bytes(out)
    print(f"Packed {count} sections into {out_path}")


def verify(original_path: Path, in_dir: Path) -> None:
    """Pack an extracted directory and compare it to the original archive."""
    import tempfile

    original = original_path.read_bytes()
    with tempfile.NamedTemporaryFile() as tmp:
        pack(in_dir, Path(tmp.name), allow_resize=False)
        rebuilt = Path(tmp.name).read_bytes()

    if rebuilt != original:
        raise SystemExit(
            f"Roundtrip differs: original sha256={sha256(original)} "
            f"rebuilt sha256={sha256(rebuilt)}"
        )
    print(f"OK: byte-identical roundtrip for {original_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and pack Devil Summoner size-table .bin archives")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_extract = sub.add_parser("extract", help="extract archive sections to a directory")
    p_extract.add_argument("file", type=Path)
    p_extract.add_argument("out_dir", type=Path, nargs="?")
    p_extract.add_argument("--no-manifest", action="store_true", help="do not write archive_manifest.json")

    p_pack = sub.add_parser("pack", help="pack an extracted directory back to an archive")
    p_pack.add_argument("in_dir", type=Path)
    p_pack.add_argument("out_file", type=Path, nargs="?")
    p_pack.add_argument("--allow-resize", action="store_true", help="update section sizes instead of enforcing original layout")
    p_pack.add_argument("--pspcheck", action="store_true", help="legacy mode: append a PSPCHECK marker when no manifest exists")

    p_verify = sub.add_parser("verify", help="verify an extract/pack roundtrip against the original archive")
    p_verify.add_argument("original", type=Path)
    p_verify.add_argument("in_dir", type=Path)

    args = parser.parse_args()

    if args.cmd == 'extract':
        src = args.file
        dst = args.out_dir if args.out_dir is not None else Path(src.stem + '_extracted')
        print(f"Extracting {src}...")
        extract(src, dst, write_manifest=not args.no_manifest)
        print(f"Done → {dst}/")

    elif args.cmd == 'pack':
        src = args.in_dir
        dst = args.out_file if args.out_file is not None else Path(src.name + '.bin')
        print(f"Packing {src}...")
        pack(src, dst, allow_resize=args.allow_resize, pspcheck=args.pspcheck)
        print(f"Done → {dst}")

    elif args.cmd == 'verify':
        verify(args.original, args.in_dir)


if __name__ == '__main__':
    main()
