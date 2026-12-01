#!/usr/bin/env python3
"""Translate fixed configuration cells without altering button glyphs or settings."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
from text_width_checks import check_width
import struct
import patch_native_grid as grid

menu,r=grid.menu,grid.r
CATALOG=r.REPO_ROOT/'translated/eboot/config.json'
CODE_FILE,CODE_LIMIT=0x140780,0x140A00
# Each original draw uses s2 as its cell index. Stubs supply its source address.
CALLS={
 0x35C30:('v0',0x30),0x35C6C:('v0',0),0x35CA8:('v0',0x10),0x35CE4:('v0',0x20),
 0x35D20:('v0',0x40),0x35D5C:('v0',0x50),0x35D98:('v0',0x56),0x35DD4:('v0',0x60),0x35E10:('v0',0x70),
 0x35E58:('v0',0x80),0x35EA8:('v0',0x80),0x35EF8:('v0',0x80),0x35F48:('v0',0x80),
 0x35F90:('s0',0xE0),0x35FB0:('s0',0xE8),
 0x36000:('s0',0xF0),0x3601C:('s0',0xF4),0x3603C:('s0',0xF8),
 0x3608C:('s0',0xF0),0x360A8:('s0',0xF4),0x360C8:('s0',0xF8),
 0x36120:('v0',0x100),0x36178:('v0',0x130),0x362C4:('v0',0x1B0),
 0x36370:('s0',0xF0),0x3638C:('s0',0xF4),0x363AC:('s0',0xF8),
 0x363F0:('s0',0xF0),0x3640C:('s0',0xF4),0x3642C:('s0',0xF8),
 0x36478:('s0',0xF0),0x36494:('s0',0xF4),0x364B4:('s0',0xF8),
 0x364F8:('s0',0xF0),0x36514:('s0',0xF4),0x36534:('s0',0xF8),
 0x36578:('s0',0xE0),0x36598:('s0',0xE8),
}


def encode_row(e):
    text=e['en'];words=[]
    if text.startswith('<TRIANGLE>'):
        words.append(0x671);text=text[len('<TRIANGLE>'):]
    codes=[menu.eve.CHAR_TO_CODE[c] for c in text]
    words += [0x8000|(codes[i]<<7)|(codes[i+1] if i+1<len(codes) else 0) for i in range(0,len(codes),2)]
    if len(words)>e['cells']:raise ValueError('config cell overflow')
    width=(16 if 0x671 in words else 0)+sum(r.glyph_advance(c) for c in codes)
    check_width(width+8, e['max_pixels'],
                f'config {e.get("source_offset", "test")} {text!r} (8px inset)')
    words += [0x8000]*(e['cells']-len(words))
    return struct.pack('<'+'H'*len(words),*words)


def build_code():
    stubs={};base=CODE_FILE-r.FILE_BIAS
    for pair in CALLS.values():
        if pair not in stubs:stubs[pair]=base+8*len(stubs)
    common=base+8*len(stubs)
    out=b''.join(struct.pack('<II',r.j(2,r.LOAD_BASE+common),r.addiu('t3',reg,off)) for reg,off in stubs)
    a=menu.Assembly(common)
    a.op(r.andi,'t4','a3',0xC000);a.op(r.xori,'t4','t4',0x8000);a.branch('t4','native',True)
    a.op(r.addiu,'sp','sp',-0x40)
    for off,reg in ((0,'a0'),(4,'a1'),(8,'a2'),(12,'t0'),(16,'a3'),(20,'t3'),(24,'s2'),(60,'ra')):a.op(r.sw,reg,off,'sp')
    a.label('previous')
    a.op(r.lw,'t4',24,'sp');a.branch('t4','draw')
    a.op(r.addiu,'t4','t4',-1);a.op(r.sw,'t4',24,'sp')
    a.op(r.lw,'t3',20,'sp');a.op(r.addiu,'t3','t3',-2);a.op(r.sw,'t3',20,'sp')
    a.op(r.lhu,'t6',0,'t3');a.op(r.andi,'t7','t6',0xC000);a.op(r.xori,'t7','t7',0x8000);a.branch('t7','previous',True)
    a.op(r.sw,'t6',28,'sp')
    a.op(r.lw,'t4',0,'sp');a.op(r.addiu,'t4','t4',-16);a.op(r.sw,'t4',0,'sp')
    a.op(r.srl,'a3','t6',7);a.op(r.andi,'a3','a3',127);a.branch('a3','previous')
    a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.lw,'t4',0,'sp');a.op(r.addu,'t4','t4','v0');a.op(r.sw,'t4',0,'sp')
    a.op(r.lw,'a3',28,'sp');a.op(r.andi,'a3','a3',127);a.branch('a3','previous')
    a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.lw,'t4',0,'sp');a.op(r.addu,'t4','t4','v0');a.op(r.sw,'t4',0,'sp');a.branch('zero','previous')
    a.label('draw')
    a.op(r.lw,'a3',16,'sp');a.op(r.srl,'a3','a3',7);a.op(r.andi,'a3','a3',127);a.branch('a3','done')
    a.op(r.sw,'a3',28,'sp');a.jump(r.ADVANCE_HELPER_ELF,True);a.op(r.sw,'v0',32,'sp')
    a.op(r.lw,'a3',28,'sp');a.op(r.xori,'t3','a3',96);a.branch('t3','low')
    for off,reg in ((0,'a0'),(4,'a1'),(8,'a2'),(12,'t0')):a.op(r.lw,reg,off,'sp')
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('low')
    a.op(r.lw,'a3',16,'sp');a.op(r.andi,'a3','a3',127);a.branch('a3','done')
    a.op(r.xori,'t3','a3',96);a.branch('t3','done')
    for off,reg in ((0,'a0'),(4,'a1'),(8,'a2'),(12,'t0')):a.op(r.lw,reg,off,'sp')
    a.op(r.lw,'t3',32,'sp');a.op(r.addu,'a0','a0','t3');a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('done');a.op(r.lw,'ra',60,'sp');a.op(r.addiu,'sp','sp',0x40);a.emit(r.jr('ra'),'jr ra');a.emit(r.nop(),'nop',delay_slot=True)
    a.label('native');a.jump(r.DRAW_ELF)
    out += b''.join(i.little_endian for i in a.assemble())
    return out,stubs


def apply_patch(source,original):
    grid.validate_base(source,original)
    catalog=json.loads(CATALOG.read_text())
    if catalog['source_sha256']!=r.sha256(original):raise ValueError('config source SHA mismatch')
    code,stubs=build_code()
    if CODE_FILE+len(code)>CODE_LIMIT:raise ValueError(f'config cave overflow: {len(code)}')
    if source[CODE_FILE:CODE_FILE+len(code)]!=bytes(len(code)):raise ValueError('config cave occupied')
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=CODE_FILE and CODE_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):raise ValueError('config cave not executable')
    regions=[(CODE_FILE,code)]
    for call,pair in CALLS.items():
        off=call+r.FILE_BIAS
        if source[off:off+4]!=struct.pack('<I',r.j(3,r.DRAW_ELF)):raise ValueError('config draw call changed')
        regions.append((off,struct.pack('<I',r.j(3,stubs[pair]))))
    for e in catalog['entries']:
        off=int(e['source_offset'],16);raw=encode_row(e)
        if off<0xEFB80 or off+len(raw)>0xEFD00 or off%2:raise ValueError('config record bounds')
        if bytes.fromhex(e['source_hex'])!=original[off:off+len(raw)] or source[off:off+len(raw)]!=original[off:off+len(raw)]:raise ValueError('config source bytes changed')
        if struct.unpack('<'+'H'*e['cells'],original[off:off+len(raw)]).count(0x671)!=e['en'].count('<TRIANGLE>'):raise ValueError('config button glyph changed')
        regions.append((off,raw))
    occupied=set()
    for off,raw in regions:
        if occupied.intersection(range(off,off+len(raw))):raise ValueError('config records overlap')
        occupied.update(range(off,off+len(raw)))
    seen=set()
    for loc,info,seg in menu.relocations(original):
        if loc in occupied:
            if loc-r.FILE_BIAS not in CALLS or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected config relocation')
            seen.add(loc-r.FILE_BIAS)
    if seen!=set(CALLS):raise ValueError('config call relocation missing')
    output=bytearray(source)
    for off,raw in regions:output[off:off+len(raw)]=raw
    return bytes(output),dict(records=len(catalog['entries']),draw_calls=len(CALLS),catalog_sha256=r.sha256(CATALOG.read_bytes()),regions=[dict(offset=hex(off),size=len(raw)) for off,raw in regions])
