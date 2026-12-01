#!/usr/bin/env python3
"""Latin pairs in fixed native UI cells, retaining setup, colors, and deletion.

Bit 15 tags two seven-bit Latin codes. A zero low code is odd-length padding;
0xffff remains the native end-of-row sentinel. Native button codes stay raw.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
from text_width_checks import check_width
import struct
import patch_eboot_menu_region as menu

r = menu.r
CATALOG = r.REPO_ROOT / 'translated/ui/native_grid.json'
CODE_FILE, CODE_LIMIT = 0x140600, 0x140780
DRAW_CALL = 0x156F0


def encode_row(text, cells):
    codes = [menu.eve.CHAR_TO_CODE[c] for c in text]
    if not codes or len(codes) > cells * 2:
        raise ValueError('grid text exceeds fixed cell capacity')
    words = [0x8000 | (codes[i] << 7) | (codes[i+1] if i+1<len(codes) else 0)
             for i in range(0,len(codes),2)]
    words += [0xFFFF] * (cells-len(words))
    return struct.pack('<'+'H'*cells,*words)


def load_entries(original, path=CATALOG):
    catalog=json.loads(path.read_text())
    if catalog['source_sha256']!=r.sha256(original): raise ValueError('grid source SHA mismatch')
    seen=set()
    for e in catalog['entries']:
        off=int(e['source_offset'],16);size=2*e['cells']
        if off<0x17A640 or off+size>len(original) or off%2: raise ValueError('grid source bounds')
        if seen.intersection(range(off,off+size)): raise ValueError('overlapping grid records')
        seen.update(range(off,off+size))
        if original[off:off+size]!=bytes.fromhex(e['source_hex']): raise ValueError('grid source bytes differ')
        encode_row(e['en'],e['cells'])
        check_width(sum(r.glyph_advance(menu.eve.CHAR_TO_CODE[c]) for c in e['en'])+8,
                    e['max_pixels'], f'grid {e["source_offset"]} {e["en"]!r} (8px inset)')
    return catalog['entries']


def build_code():
    a=menu.Assembly(CODE_FILE-r.FILE_BIAS)
    # Native code range is 0..0x671. Only the explicit packed tag is handled.
    a.op(r.andi,'t3','a3',0xC000);a.op(r.xori,'t3','t3',0x8000)
    a.branch('t3','native',True)
    a.op(r.addiu,'sp','sp',-0x40)
    for off,reg in ((0,'a0'),(4,'a1'),(8,'a2'),(12,'t0'),(16,'a3'),(20,'s1'),(24,'s0'),(60,'ra')):
        a.op(r.sw,reg,off,'sp')
    # Walk preceding cells in this row and replace each native 16px step by
    # its packed pair's advance. No persistent frame state or extra BSS.
    a.label('previous')
    a.op(r.lw,'t4',20,'sp');a.op(r.addiu,'t5','s3',8)
    a.op(r.subu,'t5','t4','t5');a.branch('t5','draw')
    a.op(r.addiu,'t4','t4',-2);a.op(r.sw,'t4',20,'sp')
    a.op(r.lw,'t5',24,'sp');a.op(r.addiu,'t5','t5',-4);a.op(r.sw,'t5',24,'sp')
    a.op(r.lh,'t6',0x6A,'t5');a.op(r.lw,'t7',4,'sp')
    a.op(r.subu,'t6','t6','t7');a.branch('t6','draw',True)
    a.op(r.lhu,'t6',0,'t4')
    a.op(r.andi,'t7','t6',0xC000);a.op(r.xori,'t7','t7',0x8000)
    a.branch('t7','draw',True)
    a.op(r.sw,'t6',28,'sp')
    a.op(r.srl,'a3','t6',7);a.op(r.andi,'a3','a3',127)
    a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.lw,'t4',0,'sp');a.op(r.addiu,'t4','t4',-16);a.op(r.addu,'t4','t4','v0');a.op(r.sw,'t4',0,'sp')
    a.op(r.lw,'a3',28,'sp');a.op(r.andi,'a3','a3',127);a.branch('a3','previous')
    a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.lw,'t4',0,'sp');a.op(r.addu,'t4','t4','v0');a.op(r.sw,'t4',0,'sp')
    a.branch('zero','previous')
    a.label('draw')
    a.op(r.lw,'a3',16,'sp');a.op(r.srl,'a3','a3',7);a.op(r.andi,'a3','a3',127)
    a.op(r.sw,'a3',28,'sp')
    a.jump(r.ADVANCE_HELPER_ELF,True);a.op(r.sw,'v0',32,'sp')
    a.op(r.lw,'a3',28,'sp');a.op(r.xori,'t3','a3',96);a.branch('t3','low')
    for off,reg in ((0,'a0'),(4,'a1'),(8,'a2'),(12,'t0')):a.op(r.lw,reg,off,'sp')
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('low')
    a.op(r.lw,'a3',16,'sp');a.op(r.andi,'a3','a3',127);a.branch('a3','done')
    a.op(r.xori,'t3','a3',96);a.branch('t3','done')
    for off,reg in ((0,'a0'),(4,'a1'),(8,'a2'),(12,'t0')):a.op(r.lw,reg,off,'sp')
    a.op(r.lw,'t3',32,'sp');a.op(r.addu,'a0','a0','t3')
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('done');a.op(r.lw,'ra',60,'sp');a.op(r.addiu,'sp','sp',0x40)
    a.emit(r.jr('ra'),'jr ra');a.emit(r.nop(),'nop',delay_slot=True)
    a.label('native');a.jump(r.DRAW_ELF)
    return b''.join(i.little_endian for i in a.assemble())


def validate_base(source,original):
    if len(source)!=len(original) or r.sha256(original)!=r.EXPECTED_SOURCE_SHA256:
        raise ValueError('unexpected EBOOT source')
    for start,instructions in ((r.WIDTH_WRAPPER_FILE,r.build_width_wrapper()),(r.ADVANCE_HELPER_FILE,r.build_advance_helper())):
        raw=b''.join(i.little_endian for i in instructions)
        if source[start:start+len(raw)]!=raw:raise ValueError('matching RR05 helpers required')


def apply_patch(source,original):
    validate_base(source,original)
    entries=load_entries(original)
    code=build_code()
    if CODE_FILE+len(code)>CODE_LIMIT:raise ValueError('grid cave exceeds allocation')
    if source[CODE_FILE:CODE_FILE+len(code)]!=bytes(len(code)):raise ValueError('grid cave occupied')
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=CODE_FILE and CODE_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):
        raise ValueError('grid cave not executable')
    off=DRAW_CALL+r.FILE_BIAS
    if source[off:off+4]!=struct.pack('<I',r.j(3,r.DRAW_ELF)):raise ValueError('unexpected grid draw call')
    regions=[(CODE_FILE,code),(off,struct.pack('<I',r.j(3,CODE_FILE-r.FILE_BIAS)))]
    for e in entries:
        start=int(e['source_offset'],16);raw=encode_row(e['en'],e['cells'])
        if source[start:start+len(raw)]!=original[start:start+len(raw)]:raise ValueError('grid source already changed')
        regions.append((start,raw))
    seen=[]
    for loc,info,seg in menu.relocations(original):
        if any(s<=loc<s+len(raw) for s,raw in regions):
            if loc!=off or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected grid relocation')
            seen.append(loc)
    if seen!=[off]:raise ValueError('grid draw relocation missing')
    output=bytearray(source)
    for start,raw in regions:output[start:start+len(raw)]=raw
    return bytes(output),dict(status='static-pass-runtime-pending',records=len(entries),catalog_sha256=r.sha256(CATALOG.read_bytes()),regions=[dict(offset=hex(s),size=len(raw)) for s,raw in regions])
