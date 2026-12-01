#!/usr/bin/env python3
"""Translate two audited shop item-name wrappers without changing native names."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
import struct
import patch_eboot_menu_region as m
import patch_native_grid as grid
import extract_item_help
r=m.r
CATALOG=r.REPO_ROOT/'translated/regdata/shop_item_names.json'
CODE_FILE,CODE_LIMIT=0x13FBA0,0x13FCB0
HOOKS=(0x80034,0x92DC4)


def load_entries(regdata):
    catalog=json.loads(CATALOG.read_text())
    if catalog['regdata_sha256']!=r.sha256(regdata):raise ValueError('shop name source hash mismatch')
    sources={e['index']:e for e in extract_item_help.extract(regdata)['entries'] if e['section']==4}
    entries=catalog['entries'];seen=set()
    for e in entries:
        i=e['index'];s=sources[i]
        if i in seen or e['source_hex']!=s['name_hex'] or e['source_offset']!=s['name_offset'] or e['jp']!=s['name']:
            raise ValueError('shop name source mismatch or duplicate')
        seen.add(i)
        if s['name'] in ('リザーブ','ブランク') or not s['jp']:raise ValueError('reserved shop name')
        data=m.encode(e['en'])
        if not e['en'] or any(c>96 for c in data):raise ValueError('invalid name')
        x=0
        for c in data[:-1]:
            # Conservatively include the whole 16px final glyph quad.
            if c!=96 and x+16>120:raise ValueError(f'shop name exceeds native 120px span: {e["en"]}')
            x+=r.glyph_advance(c)
    return entries


def build_storage(entries):
    """Pack linked name records strictly AFTER RR12's first NUL in each slot.

    RR12 and native menu DNAME readers stop at that NUL. No demon name byte,
    terminator, slot address, or runtime name buffer is changed.
    """
    table=m.names.build_table(m.names.load_names())
    free=[]
    for start in range(0,len(table),m.names.SLOT_BYTES):
        end=start+m.names.SLOT_BYTES
        tail=(start+table[start:end].index(0)+2)&~1
        if tail<end:free.append([tail,end])
    encoded={e['index']:m.encode(e['en']) for e in entries}
    locations={}
    for e in sorted(entries,key=lambda e:(-len(encoded[e['index']]),e['index'])):
        size=4+len(encoded[e['index']]);need=(size+1)&~1
        fits=[f for f in free if f[1]-f[0]>=need]
        if not fits:raise ValueError('item name padding pool exhausted')
        slot=min(fits,key=lambda f:(f[1]-f[0],f[0]))
        locations[e['index']]=slot[0];slot[0]+=need
    regions=[]
    for n,e in enumerate(entries):
        offset=locations[e['index']]
        nxt=locations[entries[n+1]['index']] if n+1<len(entries) else 0
        raw=struct.pack('<HH',e['index'],nxt)+encoded[e['index']]
        if table[offset:offset+len(raw)]!=bytes(len(raw)):
            raise ValueError('item storage overlaps demon text')
        regions.append((m.names.TABLE_FILE+offset,raw))
    return regions,locations


def build_code(entries):
    # Each original wrapper's displaced prologue is replayed only on fallback.
    a=m.Assembly(CODE_FILE-r.FILE_BIAS)
    stubs=[]
    for n,hook in enumerate(HOOKS):
        stubs.append(a.pc)
        a.addr('t7',r.LOAD_BASE+hook+8)
        if n==0:
            a.op(r.andi,'a1','a1',65535);a.op(r.andi,'a2','a2',65535)
        a.branch('zero','lookup_start')
    a.label('lookup_start')
    a.op(r.andi,'a0','a0',65535)
    # Linked records live only in audited post-terminator RR12 slot padding.
    _,locations=build_storage(entries)
    a.addr('t3',m.names.TABLE_VMA+locations[entries[0]['index']]);a.op(r.addiu,'t4','zero',len(entries))
    a.label('lookup')
    a.op(r.lhu,'t5',0,'t3');a.op(r.subu,'t5','t5','a0');a.branch('t5','found')
    a.op(r.lhu,'t3',2,'t3');a.addr('t6',m.names.TABLE_VMA);a.op(r.addu,'t3','t3','t6');a.op(r.addiu,'t4','t4',-1);a.branch('t4','lookup',True)
    a.op(r.addiu,'sp','sp',-0x40)
    a.emit(r.jr('t7'),'native continuation');a.emit(r.nop(),'nop',delay_slot=True)
    a.label('found')
    a.op(r.addiu,'t5','t3',4)
    a.op(r.addiu,'sp','sp',-0x20)
    for off,reg in ((0,'s0'),(4,'s1'),(8,'s2'),(12,'s3'),(16,'ra')):a.op(r.sw,reg,off,'sp')
    a.move('s0','t5');a.move('s1','a1');a.move('s2','a2')
    a.label('loop')
    a.op(r.i,0x24,'s0','s3',0);a.op(r.addiu,'s0','s0',1);a.branch('s3','done')
    a.op(r.xori,'t3','s3',96);a.branch('t3','advance')
    a.move('a0','s1');a.move('a1','s2');a.move('a2','s3')
    a.op(r.addiu,'a3','zero',6);a.op(r.addiu,'t0','zero',-1)
    a.op(r.addiu,'t1','zero',1);a.op(r.ori,'t2','zero',m.QUEUE_TAG);a.jump(m.QUEUE_ELF,True)
    a.label('advance');a.move('a3','s3');a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.addu,'s1','s1','v0');a.branch('zero','loop')
    a.label('done')
    for off,reg in ((0,'s0'),(4,'s1'),(8,'s2'),(12,'s3'),(16,'ra')):a.op(r.lw,reg,off,'sp')
    a.op(r.addiu,'sp','sp',0x20);a.emit(r.jr('ra'),'return');a.emit(r.nop(),'nop',delay_slot=True)
    code=b''.join(i.little_endian for i in a.assemble())
    if len(code)>0x200:raise ValueError('shop code overflow')
    return code,stubs


def apply_patch(source,original,regdata):
    grid.validate_base(source,original)
    entries=load_entries(regdata)
    table=m.names.build_table(m.names.load_names())
    if source[m.names.TABLE_FILE:m.names.TABLE_FILE+len(table)]!=table:
        raise ValueError('matching unmodified RR12 name slots required')
    code,stubs=build_code(entries)
    if CODE_FILE+len(code)>CODE_LIMIT:raise ValueError('shop allocation overflow')
    storage,_=build_storage(entries)
    regions=[(CODE_FILE,code),*storage]
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=CODE_FILE and CODE_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):raise ValueError('shop cave not executable')
    for start,raw in regions:
        if source[start:start+len(raw)]!=bytes(len(raw)):raise ValueError('shop allocation occupied')
    for hook,stub in zip(HOOKS,stubs):
        start=hook+r.FILE_BIAS
        expected=struct.pack('<II',r.addiu('sp','sp',-0x40),r.andi('a0','a0',65535))
        if source[start:start+8]!=expected:raise ValueError('shop wrapper prologue mismatch')
        regions.append((start,struct.pack('<II',r.j(2,r.LOAD_BASE+stub),0)))
    for loc,_,_ in m.relocations(original):
        if any(s<=loc<s+len(raw) for s,raw in regions):raise ValueError('unexpected shop relocation')
    out=bytearray(source)
    for start,raw in regions:out[start:start+len(raw)]=raw
    return bytes(out),dict(records=len(entries),catalog_sha256=r.sha256(CATALOG.read_bytes()),regions=[dict(offset=hex(s),size=len(raw)) for s,raw in regions],runtime_tested=False)
