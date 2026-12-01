"""
MIG.00.1PSP texture decoder/encoder for PSP game files.

MIG header (0x80 bytes typical):
  0x00: "MIG.00.1PSP\\0" (12 bytes)
  0x10-0x3F: Type 2, 3, 4 entries (16 bytes each)
  0x34: u32 palette_data_offset (from pixel_start)
  0x48: u16 width, u16 height, u16 bpp, u16 fmt
  indexed pixel data starts at determined offset (tries 0x80, 0xA0)
  format 3 / 32bpp: direct RGBA8888, no CLUT; frame offset at 0x70
  is relative to image-info at 0x40, with swizzling in 16-byte × 8-row blocks.

CLUT (immediately after pixel data):
  0x00-0x4F: 0x50-byte CLUT header (type 5)
  0x50: palette data (RGBA8888: 256×4, or 5551: 256×2)

PSP 8bpp swizzle: 16×8 blocks, row-major order.
  Block size = 128 bytes. Pixel (lx,ly) within block at ly*16+lx.
  Block index = (y/8) * (stride/16) + (x/16).

Usage:
  python scripts/mig.py info <file.mig>
  python scripts/mig.py decode <file.mig> <output.png>
  python scripts/mig.py encode <input.png> <output.mig> [--width W] [--height H]
  python scripts/mig.py replace <template.mig> <edited.png> <output.mig>
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


def align(value: int, step: int) -> int:
    return (value + step - 1) // step * step


def storage_height(height: int) -> int:
    return align(height, 8)


def index_buffer_size(stride: int, height: int) -> int:
    return stride * storage_height(height)


def unswizzle(src: bytes, stride: int, height: int) -> bytes:
    bw, bh = 16, 8
    bpr = stride // bw
    stored_h = storage_height(height)
    dst = bytearray(stride * stored_h)
    for y in range(stored_h):
        for x in range(stride):
            bx, by = x // bw, y // bh
            lx, ly = x % bw, y % bh
            si = (by * bpr + bx) * (bw * bh) + ly * bw + lx
            if si < len(src):
                dst[y * stride + x] = src[si]
    return bytes(dst)


def reswizzle(src: bytes, stride: int, height: int) -> bytes:
    bw, bh = 16, 8
    bpr = stride // bw
    stored_h = storage_height(height)
    dst = bytearray(stride * stored_h)
    for y in range(stored_h):
        for x in range(stride):
            bx, by = x // bw, y // bh
            lx, ly = x % bw, y % bh
            si = (by * bpr + bx) * (bw * bh) + ly * bw + lx
            if y * stride + x < len(src):
                dst[si] = src[y * stride + x]
    return bytes(dst)


KNOWN_REMAINING = {0x250, 0x450, 0x4A0, 0x4B0}
CLUT_HEADER_SIZE = 0x50
MIG_MAGIC = b'MIG.00.1PSP\x00'


def find_mig_start(data: bytes) -> int:
    """Return the MIG header offset, allowing small archive section prefixes."""
    if data[:4] == b'MIG.':
        return 0
    off = data.find(MIG_MAGIC, 0, 0x40)
    if off >= 0:
        return off
    return -1


def clut_type_at(data: bytes, offset: int) -> int | None:
    if offset < 0 or offset + 4 > len(data):
        return None
    return struct.unpack_from("<I", data, offset)[0]


def detect_pixel_offset(data: bytes, stride: int, height: int) -> int:
    """Try common pixel offsets and find one that gives a known CLUT size."""
    section_size = len(data)
    idx_len = index_buffer_size(stride, height)
    for ps in [0x80, 0xA0]:
        remaining = section_size - ps - idx_len
        clut_type = clut_type_at(data, ps + idx_len)
        if clut_type is not None and (clut_type & 0xFFFF) == 5:
            return ps
        if remaining in KNOWN_REMAINING:
            return ps
    return 0x80  # fallback


def clut_total(data: bytes, clut_offset: int, remaining: int) -> int:
    if clut_offset + 8 <= len(data):
        declared = struct.unpack_from("<I", data, clut_offset + 4)[0]
        if 0 < declared <= max(remaining, 0x1000):
            return declared
    return remaining


def palette_format(data: bytes, clut_offset: int, remaining: int) -> str:
    total = clut_total(data, clut_offset, remaining)
    payload = max(0, max(total, remaining) - CLUT_HEADER_SIZE)
    if payload > 256 * 2:
        return "rgba8888"
    return "rgba5551"


def parse_palette(data: bytes, clut_offset: int, remaining: int) -> list[tuple[int, int, int, int]]:
    fmt = palette_format(data, clut_offset, remaining)
    pal_raw = data[clut_offset + CLUT_HEADER_SIZE:clut_offset + remaining]
    if fmt == "rgba8888":
        pal = []
        padded = pal_raw[:256 * 4].ljust(256 * 4, b"\x00")
        for i in range(0, 256 * 4, 4):
            pal.append(tuple(padded[i:i+4]))
        return pal
    else:
        pal = []
        padded = pal_raw[:256 * 2].ljust(256 * 2, b"\x00")
        for i in range(0, 256 * 2, 2):
            v = struct.unpack_from('<H', padded, i)[0]
            r = ((v >> 10) & 0x1F) << 3
            g = ((v >> 5) & 0x1F) << 3
            b = (v & 0x1F) << 3
            a = 255 if (v >> 15) else 0
            pal.append((r, g, b, a))
        return pal


def parse_layout(section_data: bytes) -> dict:
    mig_start = find_mig_start(section_data)
    if mig_start < 0:
        raise ValueError("Not a MIG file")
    data = section_data[mig_start:]

    w, h = struct.unpack_from("<HH", data, 0x48)
    pixel_format, order = struct.unpack_from('<HH', data, 0x44)
    bpp = struct.unpack_from('<H', data, 0x4C)[0]
    if pixel_format == 3 and bpp == 32:
        if order != 1:
            raise ValueError('unsupported direct RGBA texture order')
        # Frame offsets are relative to the image-info block at 0x40.
        pix_start = 0x40 + struct.unpack_from('<I', data, 0x70)[0]
        byte_stride = align(w * 4, 16)
        pixel_size = index_buffer_size(byte_stride, h)
        if pix_start < 0x80 or pix_start + pixel_size > len(data):
            raise ValueError('direct RGBA pixel data exceeds section')
        return dict(mig_start=mig_start, data=data, width=w, height=h,
                    stride=byte_stride // 4, byte_stride=byte_stride,
                    stored_height=storage_height(h), pixel_offset=pix_start,
                    pixel_size=pixel_size, bpp=32, palette_format=None,
                    clut_offset=pix_start + pixel_size, clut_remaining=0)
    if pixel_format != 5 or bpp != 8:
        raise ValueError(f'unsupported MIG format/order/bpp: {pixel_format}/{order}/{bpp}')
    stride = align(w, 16)
    idx_len = index_buffer_size(stride, h)
    pix_start = detect_pixel_offset(data, stride, h)
    pix_end = pix_start + idx_len
    if pix_end > len(data):
        raise ValueError(
            f"pixel data exceeds section: pixel=+0x{pix_start:X}, "
            f"size=0x{idx_len:X}, total=0x{len(data):X}"
        )
    remaining = len(data) - pix_end
    if remaining < CLUT_HEADER_SIZE:
        raise ValueError(f"CLUT block is too small: remaining=0x{remaining:X}")

    return {
        'mig_start': mig_start,
        'data': data,
        'width': w,
        'height': h,
        'stride': stride,
        'byte_stride': stride,
        'bpp': 8,
        'stored_height': storage_height(h),
        'pixel_offset': pix_start,
        'pixel_size': idx_len,
        'clut_offset': pix_end,
        'clut_remaining': remaining,
        'palette_format': palette_format(data, pix_end, remaining),
    }


def decode(data: bytes) -> dict:
    layout = parse_layout(data)
    body = layout['data']
    pix_start = layout['pixel_offset']
    pix_end = pix_start + layout['pixel_size']
    if layout['bpp'] == 32:
        return dict(width=layout['width'], height=layout['height'],
                    stride=layout['stride'], pixel_offset=pix_start,
                    rgba=unswizzle(body[pix_start:pix_end], layout['byte_stride'], layout['height']),
                    palette=None, layout=layout)
    palette = parse_palette(body, layout['clut_offset'], layout['clut_remaining'])
    indices = unswizzle(body[pix_start:pix_end], layout['stride'], layout['height'])

    return {
        'width': layout['width'],
        'height': layout['height'],
        'stride': layout['stride'],
        'pixel_offset': pix_start,
        'indices': indices,
        'palette': palette,
        'layout': layout,
    }


def expand_indices(compact_indices: bytes, width: int, height: int, stride: int) -> bytes:
    stored_h = storage_height(height)
    out = bytearray(stride * stored_h)
    for y in range(height):
        src = y * width
        dst = y * stride
        out[dst:dst + width] = compact_indices[src:src + width]
    return bytes(out)


def encode(width: int, height: int, indices: bytes, palette: list[tuple[int, int, int, int]]) -> bytes:
    stride = align(width, 16)
    idx_len = index_buffer_size(stride, height)

    # Palette data (RGBA8888)
    pal_data = bytearray()
    for r, g, b, a in palette[:256]:
        pal_data.extend([r, g, b, a])
    pal_data += b'\x00' * (256 * 4 - len(pal_data))

    # Build CLUT area (0x50-byte header matching original format)
    pal_total = len(pal_data)
    clut_total = CLUT_HEADER_SIZE + pal_total
    clut_data = struct.pack('<IIIII', 5, clut_total, clut_total, 0x10, 0x30)
    clut_data += struct.pack('<HHI', 3, 0x0100, 0x00100020)
    clut_data += struct.pack('<HHII', 1, 2, 0, 0x30)
    clut_data += struct.pack('<II', 0x40, clut_total)
    clut_data += struct.pack('<II', 0, 0x00010002)
    clut_data += struct.pack('<II', 0x00010003, 0x40)
    clut_data += struct.pack('<IIII', 0, 0, 0, 0)

    # Swizzle indices
    if len(indices) == width * height:
        indices = expand_indices(indices, width, height, stride)
    swiz = reswizzle(indices, stride, height)

    # Assemble section
    sec = bytearray()

    # MIG header (0x80 bytes)
    sec.extend(b'MIG.00.1PSP\x00')             # 0x00: magic
    sec.extend(struct.pack('<I', 1))            # 0x0C: version/unk
    sec.extend(struct.pack('<IIII',             # 0x10: type 2 entry
        2, 0x80 + idx_len + CLUT_HEADER_SIZE + len(pal_data), 0x10, 0x10))
    sec.extend(struct.pack('<IIII',             # 0x20: type 3 entry
        3, 0x80 + idx_len + CLUT_HEADER_SIZE + len(pal_data) - 0x10, 0x10, 0x10))
    sec.extend(struct.pack('<IIII',             # 0x30: type 4 entry
        4, idx_len + CLUT_HEADER_SIZE, idx_len + CLUT_HEADER_SIZE, 0x10))
    sec.extend(b'\x00' * 8)                    # 0x40-0x47: padding
    sec.extend(struct.pack('<HHHH',             # 0x48: dimensions
        width, height, 8, 16))
    sec.extend(b'\x00' * 0x30)                 # 0x50-0x7F: padding

    # Pixel data
    sec.extend(swiz)

    # CLUT
    sec.extend(clut_data)
    sec.extend(pal_data)

    return bytes(sec)


def quantize_rgba_image(img, colors: int) -> tuple[bytes, list[tuple[int, int, int, int]]]:
    from PIL import Image

    colors = max(1, min(256, colors))
    img = img.convert('RGBA')

    bg = Image.new('RGB', img.size, (0, 0, 0))
    bg.paste(img, mask=img.split()[3])
    img_q = bg.quantize(colors=colors)
    palette = img_q.getpalette() or []
    indices = img_q.tobytes()
    alpha_vals = img.getchannel("A").tobytes()

    idx_to_alpha: dict[int, int] = {}
    for i, idx in enumerate(indices):
        if idx not in idx_to_alpha:
            idx_to_alpha[idx] = alpha_vals[i]

    pal_rgba = []
    for i in range(256):
        if i < len(palette) // 3:
            r, g, b = palette[i*3:i*3+3]
            a = idx_to_alpha.get(i, 255)
            pal_rgba.append((r, g, b, a))
        else:
            pal_rgba.append((0, 0, 0, 0))

    return indices, pal_rgba


def pack_palette(palette: list[tuple[int, int, int, int]], fmt: str) -> bytes:
    if fmt == "rgba8888":
        out = bytearray()
        for r, g, b, a in palette[:256]:
            out.extend([r, g, b, a])
        return bytes(out).ljust(256 * 4, b"\x00")

    out = bytearray()
    for r, g, b, a in palette[:256]:
        rv = min(31, r >> 3)
        gv = min(31, g >> 3)
        bv = min(31, b >> 3)
        av = 1 if a >= 128 else 0
        out.extend(struct.pack("<H", (av << 15) | (rv << 10) | (gv << 5) | bv))
    return bytes(out).ljust(256 * 2, b"\x00")


def to_image(data: bytes):
    """Decode a visible RGBA sheet, excluding stored stride/height padding."""
    from PIL import Image
    tex = decode(data)
    if tex['layout']['bpp'] == 32:
        stride = tex['layout']['byte_stride']
        raw = b''.join(tex['rgba'][y*stride:y*stride+tex['width']*4]
                       for y in range(tex['height']))
        return Image.frombytes('RGBA', (tex['width'], tex['height']), raw)
    img = Image.new("RGBA", (tex['width'], tex['height']))
    img.putdata([tex['palette'][index] for y in range(tex['height'])
                 for index in tex['indices'][y*tex['stride']:y*tex['stride']+tex['width']]])
    return img


def replace_from_png(template_data: bytes, img) -> bytes:
    """Replace visible pixels, preserving the source format and storage.

    Direct RGBA8888 pixels retain all four channels without quantization.
    Indexed images use the original palette; never requantize the sheet.

    Unchanged pixels retain their exact original index, including duplicate
    palette colors. Changed pixels use the closest source RGBA color. Palette,
    wrapper, stride padding and hidden bottom rows remain byte-identical.
    Thus decode -> replace with no edits returns the exact original section.
    """
    tex = decode(template_data)
    layout = tex['layout']
    if img.size != (layout['width'], layout['height']):
        raise ValueError(
            f"edited PNG dimensions {img.size[0]}x{img.size[1]} do not match "
            f"template {layout['width']}x{layout['height']}"
        )
    if layout['bpp'] == 32:
        out = bytearray(template_data)
        start = layout['mig_start'] + layout['pixel_offset']
        stride = layout['byte_stride']
        for pos, value in enumerate(img.convert('RGBA').tobytes()):
            y, x = divmod(pos, layout['width'] * 4)
            address = start + ((y//8)*(stride//16) + x//16)*128 + (y%8)*16 + x%16
            out[address] = value
        return bytes(out)
    entry_size = 4 if layout['palette_format'] == "rgba8888" else 2
    capacity = min(256, (layout['clut_remaining'] - CLUT_HEADER_SIZE) // entry_size)
    if capacity < 1:
        raise ValueError("MIG has no writable palette indices")
    palette = tex['palette'][:capacity]
    cache = {}
    out = bytearray(template_data)
    pixel_start = layout['mig_start'] + layout['pixel_offset']
    for pos, color in enumerate(img.convert('RGBA').getdata()):
        x, y = pos % layout['width'], pos // layout['width']
        old_index = tex['indices'][y*layout['stride']+x]
        if color == tex['palette'][old_index]:
            continue
        if color not in cache:
            cache[color] = min(range(capacity), key=lambda index:
                sum((a-b)**2 for a, b in zip(color, palette[index])))
        # Change only this visible pixel in the original swizzled payload.
        block = (y//8)*(layout['stride']//16) + x//16
        address = pixel_start + block*128 + (y%8)*16 + x%16
        out[address] = cache[color]
    return bytes(out)


def info(data: bytes) -> str:
    try:
        layout = parse_layout(data)
    except ValueError:
        return "Not a MIG file"
    pal_fmt = (layout['palette_format'] or 'none (direct RGBA8888)').upper()
    prefix = f"  prefix=0x{layout['mig_start']:X}" if layout['mig_start'] else ""
    return (f"MIG.00.1PSP  {layout['width']}x{layout['height']}  bpp={layout['bpp']}  "
            f"stride={layout['stride']} stored_h={layout['stored_height']}{prefix}  "
            f"pixel=+0x{layout['pixel_offset']:X}  palette={pal_fmt}  "
            f"clut=0x{layout['clut_remaining']:X}  total={len(layout['data'])} bytes")


def main() -> None:
    parser = argparse.ArgumentParser(description="Decode, encode, and replace PSP MIG textures")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_info = sub.add_parser("info")
    p_info.add_argument("file", type=Path)

    p_decode = sub.add_parser("decode")
    p_decode.add_argument("file", type=Path)
    p_decode.add_argument("output", type=Path, nargs="?")

    p_encode = sub.add_parser("encode")
    p_encode.add_argument("png", type=Path)
    p_encode.add_argument("output", type=Path, nargs="?")

    p_replace = sub.add_parser("replace", help="replace changed pixels using the original palette; preserve all other bytes")
    p_replace.add_argument("template", type=Path)
    p_replace.add_argument("png", type=Path)
    p_replace.add_argument("output", type=Path)

    args = parser.parse_args()

    if args.cmd == 'info':
        data = args.file.read_bytes()
        print(info(data))

    elif args.cmd == 'decode':
        from PIL import Image

        src = args.file
        dst = args.output if args.output is not None else src.with_suffix('.png')
        data = src.read_bytes()
        img = to_image(data)
        img.save(dst)
        print(f"Decoded {src} → {dst}  ({img.width}x{img.height})")

    elif args.cmd == 'encode':
        from PIL import Image

        src = args.png
        dst = args.output if args.output is not None else src.with_suffix('.mig')
        img = Image.open(src).convert('RGBA')
        w, h = img.size

        indices, pal_rgba = quantize_rgba_image(img, 256)
        sec_data = encode(w, h, indices, pal_rgba)
        dst.write_bytes(sec_data)
        print(f"Encoded {src} → {dst}  ({w}x{h})")

    elif args.cmd == 'replace':
        from PIL import Image

        template = args.template
        src = args.png
        dst = args.output
        img = Image.open(src).convert('RGBA')
        out = replace_from_png(template.read_bytes(), img)
        dst.write_bytes(out)
        print(f"Replaced {template} with {src} → {dst}  ({img.size[0]}x{img.size[1]}, {len(out)} bytes)")

    else:
        print(__doc__)


if __name__ == '__main__':
    main()
