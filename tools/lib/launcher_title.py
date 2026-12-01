"""Fixed-size PARAM.SFO TITLE edits for PSP ISO, PBP and standalone SFO files."""
from __future__ import annotations

import argparse
import json
import shutil
import struct
from pathlib import Path
import iso9660

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / 'translated/launcher_title.json'


def title_entry(data: bytes) -> tuple[int, int, int, int]:
    if len(data) < 20 or data[:4] != b'\x00PSF':
        raise ValueError('invalid PARAM.SFO header')
    version, keys, values, count = struct.unpack_from('<4I', data, 4)
    if version != 0x101 or not 20 + count * 16 <= keys <= values <= len(data):
        raise ValueError('invalid PARAM.SFO tables')
    found = []
    spans = []
    for i in range(count):
        entry = 20 + i * 16
        key, fmt, length, capacity, relative = struct.unpack_from('<HHIII', data, entry)
        start = values + relative
        if keys + key >= values or length > capacity or start + capacity > len(data):
            raise ValueError('invalid PARAM.SFO entry bounds')
        end = data.find(b'\0', keys + key, values)
        if end < 0:
            raise ValueError('unterminated PARAM.SFO key')
        spans.append((start, start + capacity))
        if data[keys + key:end] == b'TITLE':
            if fmt != 0x204 or not length or data[start + length - 1] != 0:
                raise ValueError('TITLE must be a terminated UTF-8 string')
            data[start:start + length - 1].decode('utf-8')
            found.append((entry, start, length, capacity))
    spans.sort()
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise ValueError('overlapping PARAM.SFO values')
    if len(found) != 1:
        raise ValueError('expected exactly one TITLE entry')
    return found[0]


def patch(data: bytes, title: str) -> tuple[bytes, dict]:
    entry, start, length, capacity = title_entry(data)
    if not isinstance(title, str) or not title.strip() or '\0' in title:
        raise ValueError('title must be a nonempty string without NUL characters')
    encoded = title.encode('utf-8') + b'\0'
    if len(encoded) > capacity:
        raise ValueError(f'title requires {len(encoded)} bytes including NUL; capacity is {capacity}')
    old = data[start:start + length - 1].decode('utf-8')
    result = bytearray(data)
    if title != old:
        struct.pack_into('<I', result, entry + 4, len(encoded))
        result[start:start + capacity] = encoded.ljust(capacity, b'\0')
    return bytes(result), dict(old_title=old, title=title, capacity_bytes=capacity,
                              changed=bytes(result) != data)


def locate(path: Path) -> tuple[int, bytes]:
    with path.open('rb') as stream:
        header = stream.read(40)
        if header[:4] == b'\x00PSF':
            offset, size = 0, path.stat().st_size
        elif header[:4] == b'\x00PBP':
            if len(header) != 40:
                raise ValueError('truncated PBP header')
            offsets = struct.unpack_from('<8I', header, 8)
            if offsets[0] < 40 or list(offsets) != sorted(offsets) or offsets[-1] > path.stat().st_size:
                raise ValueError('invalid PBP offsets')
            offset, size = offsets[0], offsets[1] - offsets[0]
        else:
            rec = iso9660.lookup(iso9660.index_iso(path), '/PSP_GAME/PARAM.SFO')
            offset, size = rec['lba'] * iso9660.SECTOR, rec['size']
        stream.seek(offset)
        data = stream.read(size)
    if len(data) != size:
        raise ValueError('truncated PARAM.SFO extent')
    title_entry(data)
    return offset, data


def apply(iso: Path, config: Path = DEFAULT_CONFIG, title: str | None = None):
    if title is None:
        settings = json.loads(config.read_text(encoding='utf-8'))
        if not isinstance(settings, dict) or set(settings) != {'title'}:
            raise ValueError('launcher title config must contain only "title"')
        title = settings['title']
    if title is None:
        return [], dict(changed=False, status='original-title-preserved')
    offset, source = locate(iso)
    data, report = patch(source, title)
    return ([(offset, data)] if data != source else []), dict(report, offset=offset, size=len(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--title', help='omit to inspect the current title')
    parser.add_argument('--output', type=Path, help='new output file; required when editing')
    args = parser.parse_args()
    offset, data = locate(args.source)
    _, start, length, capacity = title_entry(data)
    if args.title is None:
        if args.output:
            parser.error('--output requires --title')
        print(json.dumps(dict(title=data[start:start + length - 1].decode('utf-8'), capacity_bytes=capacity), ensure_ascii=False))
        return
    if args.output is None:
        parser.error('--title requires --output')
    patched, report = patch(data, args.title)
    # Exclusive creation also prevents overwriting the source or an existing candidate.
    with args.output.open('xb') as output, args.source.open('rb') as source:
        shutil.copyfileobj(source, output)
        output.seek(offset)
        output.write(patched)
    if locate(args.output) != (offset, patched) or args.output.stat().st_size != args.source.stat().st_size:
        raise IOError('title write verification failed')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
