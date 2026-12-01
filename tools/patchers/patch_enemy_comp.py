#!/usr/bin/env python3
"""Packed English for section-19 enemy escape responses, native controls intact."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json,re,struct
import patch_menu_help as help_patch
m=help_patch.menu;r=m.r
CATALOG=r.REPO_ROOT/'translated/ui/enemy_comp.json'
# Alignment padding after an embedded archive's PSPCHECK footer and before
# debug strings. Never use the zero cells inside native map/sprite tables.
CODE_FILE,CODE_LIMIT=0x1087B0,0x108900
# Later allocations: Auto Equip at 0x108900, equipment choices at 0x108940.
QUEUE=0x6BFD4
DATA_BASE=r.LOAD_BASE+0x17A5C0
COUNT=DATA_BASE+0x76DF8
BUFFER=DATA_BASE+0x3EC0A0


def words(text):
    result=[]
    for part in re.split('(<WAIT>|\n)',text):
        if part=='<WAIT>':result.append(0x8010)
        elif part=='\n':result.append(0x8001)
        else:
            codes=m.encode(part)[:-1]
            for i in range(0,len(codes),2):
                result.append(0x8000|(codes[i]<<7)|(codes[i+1] if i+1<len(codes) else 0))
    return result+[0x8000]


def translated_regdata(source,original):
    catalog=json.loads(CATALOG.read_text())
    if r.sha256(original)!=catalog['regdata_sha256']:raise ValueError('COMP source hash mismatch')
    entries=catalog['entries']
    if [e['index'] for e in entries]!=list(range(252,360)):raise ValueError('incomplete enemy COMP catalog')
    section=help_patch.archive.aligned_sections(original)[19][0]
    lo,hi=0x2EA58,0x2F2AA;payload=bytearray();out=bytearray(source)
    if source[lo:hi]!=original[lo:hi]:raise ValueError('enemy COMP bodies already modified')
    for e in entries:
        start=int(e['source_offset'],16);raw=bytes.fromhex(e['source_hex'])
        if original[start:start+len(raw)]!=raw:raise ValueError('COMP source bytes differ')
        old=list(struct.unpack('>'+str(len(raw)//2)+'H',raw));new=words(e['en'])
        if [w for w in old if w>=0x8000]!=[w for w in new if w in (0x8000,0x8001,0x8010)]:raise ValueError('COMP controls changed')
        pen=right=chars=0
        for part in re.split('(<WAIT>|\n)',e['en']):
            if part=='<WAIT>':continue
            if part=='\n':pen=0;continue
            for c in m.encode(part)[:-1]:
                if c!=96:right=max(right,pen+r.glyph_draw_offset(c)+16)
                pen+=r.glyph_advance(c);chars+=1
        if right>176 or chars>64:raise ValueError(f'COMP panel/queue overflow {e["index"]}: {right}, {chars}')
        pointer=section+2*e['index']
        if source[pointer:pointer+2]!=original[pointer:pointer+2]:raise ValueError('COMP pointer already modified')
        struct.pack_into('>H',out,pointer,(lo+len(payload)-section-0x400)//2)
        payload.extend(struct.pack('>'+str(len(new))+'H',*new))
    if len(payload)>hi-lo:raise ValueError('enemy COMP storage overflow')
    out[lo:hi]=payload+b'\x80\x00'*((hi-lo-len(payload))//2)
    return bytes(out),dict(records=len(entries),nonempty=sum(bool(e['en']) for e in entries),body_bytes=len(payload),capacity=hi-lo,catalog_sha256=r.sha256(CATALOG.read_bytes()))


def build_code():
    a=m.Assembly(CODE_FILE-128)
    a.label('queue');a.op(r.andi,'t3','a2',0x8000);a.branch('t3','native')
    a.op(r.addiu,'sp','sp',-32)
    regs=('s0','s1','s2','s3','s4','ra')
    for i,reg in enumerate(regs):a.op(r.sw,reg,i*4,'sp')
    a.move('s0','a2');a.op(r.addiu,'s1','zero',154);a.move('s2','a1');a.move('s3','a3');a.op(r.addiu,'s4','zero',2)
    # Continue the last tagged cell's pixel cursor across timed calls. Native
    # line changes use a new y and therefore reset to the original left edge.
    a.addr('t3',COUNT);a.op(r.i,0x24,'t3','t4',0);a.branch('t4','loop')
    a.op(r.addiu,'t4','t4',-1);a.op(r.sll,'t4','t4',3);a.addr('t3',BUFFER);a.op(r.addu,'t3','t3','t4')
    a.op(r.lhu,'t4',2,'t3');a.op(r.subu,'t4','t4','s2');a.branch('t4','loop',True)
    a.op(r.lhu,'a3',4,'t3');a.op(r.addiu,'t4','a3',-0x1001);a.op(r.sltiu,'t4','t4',96);a.branch('t4','loop')
    a.op(r.lhu,'s1',0,'t3');a.op(r.andi,'a3','a3',127);a.jump(r.ADVANCE_HELPER_ELF,True);a.op(r.addu,'s1','s1','v0')
    a.label('loop');a.op(r.srl,'a2','s0',7);a.op(r.andi,'a2','a2',127);a.branch('a2','next')
    a.op(r.sw,'a2',24,'sp');a.op(r.ori,'a2','a2',0x1000)
    a.move('a0','s1');a.move('a1','s2');a.move('a3','s3');a.jump(QUEUE,True)
    a.op(r.lw,'a3',24,'sp');a.jump(r.ADVANCE_HELPER_ELF,True);a.op(r.addu,'s1','s1','v0')
    a.label('next');a.op(r.sll,'s0','s0',7);a.op(r.addiu,'s4','s4',-1);a.branch('s4','loop',True)
    for i,reg in enumerate(regs):a.op(r.lw,reg,i*4,'sp')
    a.op(r.addiu,'sp','sp',32);a.emit(r.jr('ra'),'return');a.emit(0,'nop',delay_slot=True)
    a.label('native');a.jump(QUEUE)
    a.label('replay');help_patch.tagged_guard(a,'a3','native_draw');a.op(r.andi,'a3','a3',127);a.op(r.xori,'t3','a3',96);a.branch('t3','space')
    a.jump(r.WIDTH_WRAPPER_ELF)
    a.label('space');a.emit(r.jr('ra'),'return');a.emit(0,'nop',delay_slot=True)
    a.label('native_draw');a.jump(r.DRAW_ELF)
    raw=b''.join(i.little_endian for i in a.assemble())
    if CODE_FILE+len(raw)>CODE_LIMIT:raise ValueError('COMP code overflow')
    return raw,a.labels


def apply_patch(source,original,regdata,original_regdata):
    if r.sha256(original)!=r.EXPECTED_SOURCE_SHA256:raise ValueError('unexpected EBOOT')
    raw,labels=build_code();out=bytearray(source)
    if original[CODE_FILE-12:CODE_FILE]!=b'PSPCHECK\r\n\0\0':raise ValueError('COMP padding footer mismatch')
    if source[CODE_FILE:CODE_LIMIT]!=bytes(CODE_LIMIT-CODE_FILE) or original[CODE_FILE:CODE_LIMIT]!=bytes(CODE_LIMIT-CODE_FILE):raise ValueError('COMP padding occupied')
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=CODE_FILE and CODE_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):raise ValueError('COMP cave not executable')
    regions=[(CODE_FILE,raw)]
    for hook,target,native in [(0x6C33C,labels['queue'],QUEUE),(0x6C080,labels['replay'],r.DRAW_ELF)]:
        off=hook+128
        if source[off:off+8]!=original[off:off+8] or source[off:off+4]!=struct.pack('<I',r.j(3,native)):raise ValueError('COMP call mismatch')
        regions.append((off,struct.pack('<I',r.j(3,target))))
    calls={0x6C33C+128,0x6C080+128};seen=set()
    for off,info,seg in m.relocations(original):
        if any(lo<=off<lo+len(blob) for lo,blob in regions):
            if off not in calls or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected COMP relocation')
            seen.add(off)
    if seen!=calls:raise ValueError('missing COMP relocation')
    for off,blob in regions:out[off:off+len(blob)]=blob
    regdata,report=translated_regdata(regdata,original_regdata)
    report.update(regions=[dict(offset=hex(off),size=len(blob)) for off,blob in regions],runtime_tested=False)
    return bytes(out),regdata,report
