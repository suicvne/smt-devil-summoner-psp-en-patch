"""Lossless launcher PNG edits, using verified unused ISO space if needed."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import hashlib
import io
import json
import struct
import sys
import zlib
from pathlib import Path
from PIL import Image

import iso9660

FILES = ('ICON0.PNG', 'PIC1.PNG')
FORMAT = 'rr-launcher-edits-v1'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_sources(iso):
    index = iso9660.index_iso(iso)
    sources, extents = {}, {}
    with iso.open('rb') as stream:
        for name in FILES:
            path = '/PSP_GAME/' + name
            rec = iso9660.lookup(index, path)
            offset, size = rec['lba'] * 2048, rec['size']
            stream.seek(offset)
            data = stream.read(size)
            if len(data) != size:
                raise ValueError(f'short launcher source: {path}')
            sources[name] = data
            extents[name] = dict(iso_path=path, offset=offset, size=size)
    return sources, extents


def load_manifest(directory):
    manifest = json.loads((directory/'manifest.json').read_text())
    if manifest['format'] != FORMAT or set(manifest['assets']) != set(FILES):
        raise ValueError('unsupported launcher manifest')
    actual = {p.name for p in directory.iterdir() if p.is_file()}
    if actual != {*FILES, 'manifest.json'}:
        raise ValueError('launcher PNG inventory differs; preserve both original filenames')
    return manifest


def extract(iso, directory):
    if directory.exists():
        manifest = load_manifest(directory)
        return dict(status='already-extracted-edits-preserved', output=str(directory))
    sources, extents = read_sources(iso)
    assets = {}
    for name, raw in sources.items():
        with Image.open(io.BytesIO(raw)) as im:
            if im.format != 'PNG':
                raise ValueError(f'{name}: source is not PNG')
            im = im.convert('RGBA')
        assets[name] = dict(**extents[name], source_sha256=sha(raw),
                            width=im.width, height=im.height,
                            baseline_rgba_sha256=sha(im.tobytes()), baseline_png_sha256=sha(raw))
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in sources.items():
        (directory/name).write_bytes(raw)
    (directory/'manifest.json').write_text(json.dumps(dict(format=FORMAT,
        source_iso=str(iso.resolve()), assets=assets), indent=2)+'\n')
    return dict(status='extracted', assets=list(FILES), output=str(directory))


def encode_png(image):
    """Find a lossless PNG encoding; never reduce colors or alpha precision."""
    variants = [image]
    if image.getextrema()[3] == (255, 255):
        variants.append(image.convert('RGB'))
    # Use an indexed encoding only if it represents every RGBA pixel exactly.
    indexed = image.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
    if indexed.convert('RGBA').tobytes() == image.tobytes():
        variants.append(indexed)
    encodings = []
    for candidate in variants:
        output = io.BytesIO()
        candidate.save(output, format='PNG', optimize=True)
        encodings.append(output.getvalue())
    raw = min(encodings, key=len)
    with Image.open(io.BytesIO(raw)) as check:
        if check.convert('RGBA').tobytes() != image.tobytes():
            raise AssertionError('launcher PNG encoding changed pixels')
    return raw


def encode_fixed_png(image, size, *, encoded=None):
    """Pad exact pixels with a valid ancillary chunk inside a fixed extent."""
    raw = encoded if encoded is not None else encode_png(image)
    gap = size - len(raw)
    if gap == 0:
        return raw
    if gap < 12:
        raise ValueError(f'launcher PNG exceeds fixed storage budget: encoded {len(raw)} bytes; '
                         f'capacity {size} bytes (12 padding bytes required). Simplify the artwork.')
    payload = b'\0' * (gap - 12)
    chunk = b'rrPd' + payload
    padded = raw[:-12] + struct.pack('>I', len(payload)) + chunk + struct.pack('>I', zlib.crc32(chunk)) + raw[-12:]
    with Image.open(io.BytesIO(padded)) as check:
        if check.convert('RGBA').tobytes() != image.tobytes():
            raise AssertionError('launcher PNG encoding changed pixels')
    assert len(padded) == size
    return padded


def directory_record_offset(iso, iso_path):
    """Locate the primary ISO9660 file record; preserve all unrelated fields."""
    parent, name = iso_path.rsplit('/', 1)
    entry = iso9660.lookup(iso9660.index_iso(iso), parent)
    start = entry['lba'] * 2048
    with iso.open('rb') as stream:
        stream.seek(start)
        data = stream.read(entry['size'])
    found = []
    offset = 0
    while offset < len(data):
        child = iso9660.record(data, offset)
        if child is None:
            offset = (offset // 2048 + 1) * 2048
            continue
        if child['name'].split(b';', 1)[0] == name.encode('ascii'):
            found.append(start + offset)
        offset += child['length']
    if len(found) != 1:
        raise ValueError(f'expected one launcher directory entry: {iso_path}')
    return found[0]


def unused_extent(iso, size, preferred, reserved):
    """Allocate only zero-filled sectors between indexed files/directories.

    Do not use leading volume/path-table metadata or grow the ISO. Reserve
    whole sectors, including for multiple oversized launcher replacements.
    """
    block = 2048
    needed = (size + block - 1) // block * block
    index = iso9660.index_iso(iso)
    spans = [(e['lba'] * block, (e['lba'] * block + e['size'] + block - 1) // block * block)
             for e in index.values()]
    spans += reserved
    spans.sort()
    end = spans[0][1]
    gaps = []
    for lo, hi in spans[1:]:
        if lo - end >= needed:
            gaps.append((end, lo))
        end = max(end, hi)
    with iso.open('rb') as stream:
        for lo, hi in sorted(gaps, key=lambda gap: abs(gap[0] - preferred)):
            stream.seek(lo)
            data = stream.read(needed)
            if len(data) == needed and not any(data):
                reserved.append((lo, lo + needed))
                return lo
    raise ValueError('no verified unused ISO extent fits the launcher PNG')


def apply(iso, directory):
    if not directory.exists():
        return [], dict(status='launcher-not-extracted', changed_assets=[], unchanged_assets=0)
    manifest = load_manifest(directory)
    sources, extents = read_sources(iso)
    writes, changed, unchanged = [], [], 0
    reserved = []
    relocated = []
    for name in FILES:
        entry = manifest['assets'][name]
        raw = (directory/name).read_bytes()
        if sha(raw) == entry['baseline_png_sha256']:
            unchanged += 1
            continue
        with Image.open(io.BytesIO(raw)) as im:
            if im.format != 'PNG' or im.size != (entry['width'], entry['height']):
                raise ValueError(f'{name}: launcher PNG format or dimensions changed')
            image = im.convert('RGBA')
        if sha(image.tobytes()) == entry['baseline_rgba_sha256']:
            unchanged += 1
            continue
        source, extent = sources[name], extents[name]
        if (sha(source), extent['offset'], len(source)) != (entry['source_sha256'], entry['offset'], entry['size']):
            raise ValueError(f'{name}: stale source template; extract to a separate directory and rebase')
        encoded = encode_png(image)
        gap = len(source) - len(encoded)
        original_extent = dict(extent)
        if gap == 0 or gap >= 12:
            replacement = encode_fixed_png(image, len(source), encoded=encoded)
        else:
            replacement = encoded
            new_offset = unused_extent(iso, len(replacement), extent['offset'], reserved)
            record_offset = directory_record_offset(iso, extent['iso_path'])
            # ISO9660 stores both little- and big-endian LBA/length fields.
            lba = new_offset // 2048
            metadata = (struct.pack('<I', lba) + struct.pack('>I', lba) +
                        struct.pack('<I', len(replacement)) + struct.pack('>I', len(replacement)))
            writes.append((record_offset + 2, metadata))
            extent = dict(extent, offset=new_offset, size=len(replacement))
            relocated.append(dict(iso_path=extent['iso_path'], source_offset=original_extent['offset'],
                                  source_size=original_extent['size'], offset=new_offset,
                                  size=len(replacement), directory_record_offset=record_offset))
        writes.append((extent['offset'], replacement))
        changed.append(dict(png='launcher/'+name, **extent, source_sha256=sha(source),
                            output_sha256=sha(replacement), input_png_sha256=sha(raw),
                            source_offset=original_extent['offset'], source_size=original_extent['size'],
                            relocated=extent['offset'] != original_extent['offset'],
                            changed_bytes=sum(a != b for a, b in zip(source, replacement)) + abs(len(source)-len(replacement))))
    return writes, dict(status='pass', changed_assets=changed, unchanged_assets=unchanged,
                        file_sizes_preserved=not relocated, pixels_preserved_exactly=True,
                        relocated_assets=relocated, iso_size_preserved=True)
