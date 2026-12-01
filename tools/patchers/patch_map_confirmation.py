#!/usr/bin/env python3
"""Translate the separate overhead-map confirmation's stack-copied strings."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json,struct
import patch_eboot_menu_region as m
r=m.r
CATALOG=r.REPO_ROOT/'translated/ui/map_confirmation.json'
CODE_FILE,CODE_LIMIT=0x108940,0x1089C4

def build_code(original):
    catalog=json.loads(CATALOG.read_text())
    if catalog['source_sha256']!=r.sha256(original):raise ValueError('map confirmation source hash mismatch')
    entries=catalog['entries']
    if [int(e['source_offset'],16) for e in entries]!=[0x178674,0x178694,0x17869C]:raise ValueError('unaudited map confirmation sources')
    instructions,labels=m.build_entry(len(m.load_entries(original)),include_labels=True)
    records=CODE_FILE+60;strings=records+24;data=bytearray();pointers=[]
    for e in entries:
        off=int(e['source_offset'],16);raw=bytes.fromhex(e['source_hex'])
        if original[off:off+len(raw)]!=raw or raw[-2:]!=b'\xf2\xff':raise ValueError('map confirmation native string differs')
        text=m.encode(e['en']);pen=right=0
        for c in text[:-1]:
            if c!=96:right=max(right,pen+r.glyph_draw_offset(c)+16)
            pen+=r.glyph_advance(c)
        if right>(210 if len(pointers)==0 else 48):raise ValueError('map confirmation text exceeds panel')
        pointers.append(m.vma(strings+len(data)));data+=text
    a=m.Assembly(CODE_FILE-128);targets=[]
    for i in range(3):
        targets.append(a.pc);a.addr('t3',m.vma(records+8*i));a.op(r.addiu,'t1','zero',15);a.jump(labels['found'])
    raw=b''.join(i.little_endian for i in a.assemble())
    if len(raw)!=60:raise ValueError('map confirmation stub size changed')
    raw+=b''.join(struct.pack('<II',0,ptr) for ptr in pointers)+data
    if CODE_FILE+len(raw)>CODE_LIMIT:raise ValueError('map confirmation cave overflow')
    return raw,targets,entries,b''.join(i.little_endian for i in instructions)

def apply_patch(source,original):
    raw,targets,entries,renderer=build_code(original)
    if source[m.CODE_FILE:m.CODE_FILE+len(renderer)]!=renderer:raise ValueError('map confirmation requires matching menu renderer')
    if original[0x1087A4:0x1087B0]!=b'PSPCHECK\r\n\0\0':raise ValueError('archive padding footer differs')
    if source[CODE_FILE:CODE_LIMIT]!=bytes(CODE_LIMIT-CODE_FILE) or original[CODE_FILE:CODE_LIMIT]!=bytes(CODE_LIMIT-CODE_FILE):raise ValueError('map confirmation cave occupied')
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=CODE_FILE and CODE_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):raise ValueError('map confirmation cave not executable')
    regions=[(CODE_FILE,raw)];calls=set()
    expected_hooks=((0xA2B58,),(0xA2B7C,0xA2C00),(0xA2B98,))
    for e,target,expected in zip(entries,targets,expected_hooks):
        if tuple(int(h,16) for h in e['hooks'])!=expected:raise ValueError('unaudited map confirmation calls')
        for hook in expected:
            off=hook+128;calls.add(off)
            if source[off:off+8]!=original[off:off+8] or source[off:off+4]!=struct.pack('<I',r.j(3,0x9F7B0)):raise ValueError('map confirmation call differs')
            regions.append((off,struct.pack('<I',r.j(3,target))))
    seen=set()
    for off,info,seg in m.relocations(original):
        if any(lo<=off<lo+len(blob) for lo,blob in regions):
            if off not in calls or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected map confirmation relocation')
            seen.add(off)
    if seen!=calls:raise ValueError('missing map confirmation relocation')
    out=bytearray(source)
    for off,blob in regions:out[off:off+len(blob)]=blob
    return bytes(out),dict(records=3,catalog_sha256=r.sha256(CATALOG.read_bytes()),regions=[dict(offset=hex(o),size=len(b)) for o,b in regions],runtime_tested=False)
