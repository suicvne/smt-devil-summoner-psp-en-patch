"""Reuse explicitly retired setup handlers, preserving PSP relocation metadata."""
import struct
import patch_dialogue_reroute as r


def claim(source, original, start, end, redirects):
    """start/end are ELF offsets; redirects maps table file offsets to new targets."""
    lo, hi = start + r.FILE_BIAS, end + r.FILE_BIAS
    if source[lo:hi] != original[lo:hi]:
        raise ValueError('retired setup storage occupied (already modified)')
    for off, target in redirects.items():
        if struct.unpack_from('<I', source, off)[0] != target:
            raise ValueError('retired setup handler is still reachable')
    for pc in range(0, 0xD0000, 4):
        if start <= pc < end:
            continue
        w = struct.unpack_from('<I', original, pc + 128)[0]
        op = w >> 26
        target = None
        if op in (2, 3):
            target = (w & 0x3FFFFFF) * 4
        elif op in (1, 4, 5, 6, 7, 20, 21, 22, 23):
            target = pc + 4 + 4 * struct.unpack('<h', struct.pack('<H', w & 65535))[0]
        if target is not None and start <= target < end:
            raise ValueError(f'external entry to retired setup handler: {pc:#x}')
    ph = r.program_headers(original)
    if not any(h['type'] == 1 and h['flags'] & 1 and h['offset'] <= lo and hi <= h['offset'] + h['filesz'] for h in ph):
        raise ValueError('retired setup storage outside executable segment')
    out = bytearray(source)
    metadata = []
    shoff = struct.unpack_from('<I', source, 32)[0]
    for n in range(struct.unpack_from('<H', source, 48)[0]):
        header = shoff + n * 40
        sh = struct.unpack_from('<10I', source, header)
        if sh[1] != 0x700000A0:
            continue
        kept = []
        for pos in range(sh[4], sh[4] + sh[5], 8):
            off, info = struct.unpack_from('<II', source, pos)
            fileoff = ph[(info >> 8) & 255]['offset'] + off
            if lo <= fileoff < hi:
                if info & 255 not in (4, 5, 6):
                    raise ValueError('unexpected retired setup relocation')
                continue
            if info & 255 == 2 and (info >> 16) & 255 == 0:
                target = struct.unpack_from('<I', source, fileoff)[0]
                if start <= target < end:
                    raise ValueError('remaining pointer to retired setup handler')
            kept.append(source[pos:pos + 8])
        raw = b''.join(kept)
        out[sh[4]:sh[4] + sh[5]] = raw.ljust(sh[5], b'\0')
        struct.pack_into('<I', out, header + 20, len(raw))
        metadata.extend([dict(offset=hex(sh[4]), size=sh[5]), dict(offset=hex(header + 20), size=4)])
    return out, metadata
