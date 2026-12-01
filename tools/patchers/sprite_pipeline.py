#!/usr/bin/env python3
"""Extract every MIG sheet from the four art archives and apply user PNG edits
after text patching.  Non-MIG sections and other archives are not extracted.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
import archive
import mig
import iso9660
import launcher_images

DEFAULT_DIR = ROOT / 'translated/sprites'
SOURCES = {
    'datatit': '/PSP_GAME/USRDIR/datatit.bin',
    'datapack': '/PSP_GAME/USRDIR/datapack.bin',
    'statusw': '/PSP_GAME/USRDIR/statusw.bin',
    'eve_files': '/PSP_GAME/USRDIR/flwdat/eve_files.bin',
}
FORMAT = 'rr-sprite-edits-v1'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sections(data):
    count, sizes = archive.parse_header(data)
    offset = 4 + count*4
    result = []
    for index, size in enumerate(sizes):
        if offset+size > len(data):
            raise ValueError(f'archive section {index} exceeds source bounds')
        section_offset, section_size = offset, size
        prefix = mig.find_mig_start(data[offset:offset+size])
        if prefix >= 0 and data[offset+prefix+0x44:offset+prefix+0x46] == b'\x03\x00':
            # Legacy size-table slices include preceding alignment padding and
            # can truncate the tail. Direct RGBA needs every pixel byte; use
            # its actual header and declared root chunk extent. Keep indexed
            # slices stable for existing edited PNGs and their manifests.
            section_offset = offset + prefix
            section_size = 0x10 + struct.unpack_from('<I', data, section_offset+0x14)[0]
            if section_offset + section_size > len(data):
                raise ValueError('direct RGBA section exceeds archive bounds')
        result.append((index, section_offset, data[section_offset:section_offset+section_size]))
        offset += size
    return result


def read_sources(iso):
    index = iso9660.index_iso(iso)
    result, extents = {}, {}
    with iso.open('rb') as stream:
        for name, path in SOURCES.items():
            record = iso9660.lookup(index, path)
            offset, size = record['lba']*2048, record['size']
            stream.seek(offset); data = stream.read(size)
            if len(data) != size:
                raise ValueError(f'short source archive: {path}')
            result[name] = data
            extents[name] = dict(offset=offset, size=size, iso_path=path)
    return result, extents


def load_manifest(directory):
    manifest = json.loads((directory/'manifest.json').read_text())
    if manifest['format'] != FORMAT or set(manifest['archives']) not in (set(SOURCES), set(SOURCES) - {'datatit'}):
        raise ValueError('unsupported sprite manifest')
    seen = set()
    for entry in manifest['assets']:
        source, index = entry['archive'], entry['section']
        if source not in manifest['archives'] or not isinstance(index, int) or index < 0:
            raise ValueError('invalid sprite source section')
        expected = f'{source}/section_{index:04d}.png'
        if entry['png'] != expected or expected in seen:
            raise ValueError('invalid or duplicate sprite PNG mapping')
        seen.add(expected)
    actual = {str(path.relative_to(directory)) for path in directory.rglob('*.png') if path.parent != directory/'launcher'}
    if actual != seen:
        raise ValueError(f'sprite PNG inventory differs: missing={sorted(seen-actual)}, unknown={sorted(actual-seen)}')
    return manifest


def extract(iso: Path, directory: Path):
    """Never overwrite existing artwork, including when extracting again."""
    # A fresh checkout contains the tracked guide but no local sprite data.
    existing = list(directory.iterdir()) if directory.exists() else []
    previous = None
    if any(path.name != 'README.md' or not path.is_file() for path in existing):
        if not (directory/'manifest.json').exists():
            raise FileExistsError(f'{directory} is nonempty; existing files were preserved')
        manifest = load_manifest(directory)
        if 'datatit' in manifest['archives']:
            launcher = launcher_images.extract(iso, directory/'launcher')
            return dict(status='already-extracted-edits-preserved', assets=len(manifest['assets']),
                        source_iso=manifest['source_iso'], output=str(directory), launcher=launcher)
        previous = manifest
    sources, extents = read_sources(iso)
    assets, images, archives = [], [], {}
    # Validate every decoded sheet and its byte-identical no-edit roundtrip
    # before creating the editable directory.
    for name, data in sources.items():
        if previous and name in previous['archives']:
            continue
        ignored = []
        for index, offset, template in sections(data):
            if archive.section_ext(template) != '.mig':
                ignored.append(index); continue
            img = mig.to_image(template)
            if mig.replace_from_png(template, img) != template:
                raise AssertionError(f'{name} section {index}: unchanged MIG roundtrip failed')
            relative = f'{name}/section_{index:04d}.png'
            assets.append(dict(archive=name, section=index, png=relative,
                source_section_sha256=sha(template), source_offset=offset, source_size=len(template),
                width=img.width, height=img.height, baseline_rgba_sha256=sha(img.tobytes())))
            images.append(img)
        archives[name] = dict(**extents[name], source_iso=str(iso.resolve()), source_sha256=sha(data),
                              non_mig_sections=ignored)
    directory.mkdir(parents=True, exist_ok=True)
    for entry, img in zip(assets, images):
        path = directory/entry['png']; path.parent.mkdir(exist_ok=True)
        # 'xb' also prevents accidentally overwriting a concurrently added edit.
        with path.open('xb') as output:img.save(output, format='PNG')
        entry['baseline_png_sha256'] = sha(path.read_bytes())
    if previous:
        assets = previous['assets'] + assets
        archives = {**previous['archives'], **archives}
    manifest = dict(format=FORMAT, source_iso=previous['source_iso'] if previous else str(iso.resolve()), archives=archives, assets=assets,
        scope='All MIG sheets in datatit.bin, datapack.bin, statusw.bin and flwdat/eve_files.bin. Non-MIG and other archives are not extracted.',
        palette_policy='Preserve original palette and unchanged pixels; map edited colors to nearest source RGBA.',
        refresh_policy='Extraction never overwrites an existing directory. Extract a newer candidate to a separate directory for comparison.')
    (directory/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    launcher = launcher_images.extract(iso, directory/'launcher')
    return dict(status='extended' if previous else 'extracted', launcher=launcher, assets=len(assets), output=str(directory),
                by_archive={name:sum(e['archive']==name for e in assets) for name in SOURCES},
                unchanged_roundtrips='byte-identical')


def apply(sources: dict[str, bytes], directory: Path = DEFAULT_DIR):
    """Overlay changed sheets onto freshly text-patched archives in memory.

    Baseline PNGs are skipped, so they cannot revert future text/font patches.
    An edited sheet must match its extraction template hash before reinsertion.
    No archive is resized or rebuilt; only its original MIG extent is replaced.
    """
    if not directory.exists() or all(path.name == 'README.md' and path.is_file() for path in directory.iterdir()):
        return dict(sources), dict(status='sprites-not-extracted', changed_assets=[], unchanged_assets=0)
    manifest = load_manifest(directory)
    if set(sources) != set(SOURCES):
        raise ValueError('sprite stage requires all four source archives')
    parsed = {name:{i:(offset,blob) for i,offset,blob in sections(data)} for name,data in sources.items()}
    outputs = {name:bytearray(data) for name,data in sources.items()}
    changed, unchanged = [], 0
    for entry in manifest['assets']:
        path = directory/entry['png']; raw = path.read_bytes()
        if sha(raw) == entry['baseline_png_sha256']:
            unchanged += 1; continue
        with Image.open(path) as image:
            if image.size != (entry['width'], entry['height']):
                raise ValueError(f'{path}: sprite dimensions changed')
            img = image.convert('RGBA')
        if sha(img.tobytes()) == entry['baseline_rgba_sha256']:
            unchanged += 1; continue
        name, index = entry['archive'], entry['section']
        if index not in parsed[name]:raise ValueError(f'{path}: source section missing')
        offset, template = parsed[name][index]
        if (offset, len(template), sha(template)) != (entry['source_offset'], entry['source_size'], entry['source_section_sha256']):
            raise ValueError(f'{path}: edited sprite has a stale source template; extract the newer candidate to a separate directory and rebase this edit')
        replacement = mig.replace_from_png(template, img)
        if len(replacement) != len(template):raise AssertionError('sprite section resized')
        before, after = mig.to_image(template), mig.to_image(replacement)
        original_pixels, edited_pixels, result_pixels = list(before.getdata()), list(img.getdata()), list(after.getdata())
        if any(a != c for a,b,c in zip(original_pixels,edited_pixels,result_pixels) if a == b):
            raise AssertionError(f'{path}: unedited pixel changed during replacement')
        outputs[name][offset:offset+len(template)] = replacement
        changed.append(dict(png=entry['png'], archive=name, section=index, offset=offset,
            size=len(template), input_png_sha256=sha(raw), source_sha256=sha(template),
            output_sha256=sha(replacement), changed_bytes=sum(a!=b for a,b in zip(template,replacement)),
            edited_pixels=sum(a!=b for a,b in zip(original_pixels,edited_pixels)),
            palette_mapped_pixels=sum(a!=b for a,b in zip(edited_pixels,result_pixels))))
    result = {name:bytes(data) for name,data in outputs.items()}
    for name,data in result.items():
        if len(data) != len(sources[name]):raise AssertionError('sprite archive resized')
        allowed = [(e['offset'],e['offset']+e['size']) for e in changed if e['archive']==name]
        for index,(a,b) in enumerate(zip(sources[name],data)):
            if a!=b and not any(start<=index<end for start,end in allowed):
                raise AssertionError('sprite overlay changed bytes outside edited sections')
    return result, dict(status='pass', source_directory=str(directory),
        changed_assets=changed, unchanged_assets=unchanged,
        archive_sizes_preserved=True, outside_edited_sections_byte_identical=True)


def repair_direct_exports(iso: Path, directory: Path, backup: Path):
    """Refresh only unchanged legacy direct-RGBA exports; preserve all artwork."""
    manifest = load_manifest(directory)
    sources, _ = read_sources(iso)
    parsed = {name: {i: (off, blob) for i, off, blob in sections(raw)}
              for name, raw in sources.items()}
    updates = []
    for entry in manifest['assets']:
        off, blob = parsed[entry['archive']][entry['section']]
        layout = mig.parse_layout(blob)
        if layout['bpp'] != 32:
            continue
        decoded = mig.to_image(blob)
        if ((entry['source_offset'], entry['source_size'], entry['source_section_sha256']) == (off, len(blob), sha(blob))
                and entry['baseline_rgba_sha256'] == sha(decoded.tobytes())):
            continue
        raw = sources[entry['archive']]
        old = raw[entry['source_offset']:entry['source_offset']+entry['source_size']]
        if sha(old) != entry['source_section_sha256']:
            raise ValueError('direct RGBA repair source differs from extraction baseline')
        path = directory / entry['png']
        with Image.open(path) as image:
            if sha(image.convert('RGBA').tobytes()) != entry['baseline_rgba_sha256']:
                raise ValueError(f'{path}: edited direct RGBA PNG was preserved; rebase manually')
        image = decoded
        if image.size != (entry['width'], entry['height']):
            raise ValueError('direct RGBA repair dimensions changed')
        updates.append((entry, image, off, blob))
    if not updates:
        return dict(status='already-correct', repaired=[])
    # Validate every repair before writing, and back up the exact old files.
    backup.mkdir(parents=True, exist_ok=False)
    shutil.copy2(directory/'manifest.json', backup/'manifest.json')
    for entry, image, off, blob in updates:
        saved = backup/entry['png']; saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(directory/entry['png'], saved)
    for entry, image, off, blob in updates:
        path = directory/entry['png']
        image.save(path)
        entry.update(source_offset=off, source_size=len(blob), source_section_sha256=sha(blob),
                     baseline_rgba_sha256=sha(image.tobytes()), baseline_png_sha256=sha(path.read_bytes()))
    (directory/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return dict(status='repaired', repaired=[entry['png'] for entry, _, _, _ in updates], backup=str(backup))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    extract_cmd=sub.add_parser('extract',help='extract every MIG sheet without overwriting edits')
    extract_cmd.add_argument('--iso',type=Path,required=True)
    extract_cmd.add_argument('--output',type=Path,default=DEFAULT_DIR)
    repair=sub.add_parser('repair-direct',help='repair unchanged legacy RGBA exports, with backup')
    repair.add_argument('--iso',type=Path,required=True)
    repair.add_argument('--output',type=Path,default=DEFAULT_DIR)
    repair.add_argument('--backup',type=Path,required=True)
    args=parser.parse_args()
    result = (extract(args.iso,args.output) if args.command == 'extract' else
              repair_direct_exports(args.iso,args.output,args.backup))
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
