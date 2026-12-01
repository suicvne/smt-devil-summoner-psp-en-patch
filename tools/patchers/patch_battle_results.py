#!/usr/bin/env python3
"""Translate hardcoded battle-results labels in place; retain reward logic/art."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
import struct
import patch_inventory_names as inventory
m, r = inventory.m, inventory.r
CATALOG = r.REPO_ROOT/'translated/ui/battle_results.json'
REMOVED_CALLS = {0x31D78,0x31D90,0x31DD0,0x31DE8,0x32064,0x32080}


def apply_patch(source, original, regdata):
    inventory.names.grid.validate_base(source,original)
    items=inventory.names.load_entries(regdata)
    code,_,labels=inventory.build_code(items,include_labels=True)
    if source[inventory.CODE_FILE:inventory.CODE_FILE+len(code)]!=code:
        raise ValueError('battle results require matching inventory renderer')
    storage,locations=inventory.names.build_storage(items)
    if any(source[off:off+len(raw)]!=raw for off,raw in storage):
        raise ValueError('battle results require matching item strings')
    entries=json.loads(CATALOG.read_text())['entries']
    expected=[(0x31D68,0x31D98),(0x31DC0,0x31DF0),(0x32054,0x32088)]
    if [(int(e['start'],16),int(e['end'],16)) for e in entries]!=expected:
        raise ValueError('unaudited results code bounds')
    regions=[]
    for e,(start,end) in zip(entries,expected):
        off=start+r.FILE_BIAS
        if source[off:end+128]!=original[off:end+128] or bytes.fromhex(e['source_hex'])!=original[off:end+128]:
            raise ValueError('battle results source block mismatch')
        # Preserve the complete final glyph quad before the numeric column.
        codes=m.encode(e['en']);pen=right=0
        for c in codes[:-1]:
            if c!=96:right=max(right,pen+r.glyph_draw_offset(c)+16)
            pen+=r.glyph_advance(c)
        if e['item_id'] is not None and e['x']+72+right>338:
            raise ValueError('battle result label exceeds numeric clearance')
        a=m.Assembly(start)
        if e['item_id'] is not None:
            item=next(i for i in items if i['index']==e['item_id'])
            if item['en']!=e['en']:raise ValueError('result item differs from catalog')
            pointer=m.names.TABLE_VMA+locations[e['item_id']]
        else:
            pointer=r.LOAD_BASE+start+40-4 # renderer skips a four-byte record header
        a.addr('t3',pointer)
        if e['item_id'] is None:a.op(r.ori,'t0','t0',0xA0FF)
        else:a.move('t0','s1')
        a.op(r.addiu,'a0','zero',e['x']);a.op(r.addiu,'a1','zero',e['y'])
        a.op(r.addiu,'a2','zero',5);a.jump(labels['render'],True)
        raw=b''.join(i.little_endian for i in a.assemble())
        if e['item_id'] is None:
            raw+=struct.pack('<II',r.j(2,r.LOAD_BASE+0x32088),0)+codes
        if len(raw)>end-start:raise ValueError('battle results inline space exhausted')
        regions.append((off,raw.ljust(end-start,b'\0')))
    # The ITEM list uses the shared inventory renderer (native on a catalog miss). Move it
    # left 20px, leaving its full 121px span clear of the reward column.
    drop=0x31C44+128
    if source[drop:drop+4]!=struct.pack('<I',r.addiu('a0','a0',81)):
        raise ValueError('unexpected ITEM drop origin')
    regions.append((drop,struct.pack('<I',r.addiu('a0','a0',61))))
    # Keep item names below the ITEM artwork. Four rows still
    # fit inside the native panel; None remains beside the caption.
    row=0x31C48+128
    if source[row:row+4]!=struct.pack('<I',r.addiu('a1','s2',68)):
        raise ValueError('unexpected ITEM drop row')
    regions.append((row,struct.pack('<I',r.addiu('a1','s2',85))))
    out=bytearray(source)
    for off,raw in regions:out[off:off+len(raw)]=raw
    # Generated inline calls are already absolute. Remove only the six native
    # JAL relocations they replace. Compact within each existing relocation
    # section and reduce sh_size; file/segment sizes and other entries stay put.
    headers=r.program_headers(original);shoff=struct.unpack_from('<I',original,32)[0]
    removed=set()
    for n in range(struct.unpack_from('<H',original,48)[0]):
        pos=shoff+n*40;sh=struct.unpack_from('<10I',source,pos)
        if sh[1]!=0x700000A0:continue
        # Earlier retired-handler patches have already compacted this table.
        # Preserve their result and remove only this patch's six calls.
        kept=[]
        for rel in range(sh[4],sh[4]+sh[5],8):
            relative,info=struct.unpack_from('<II',source,rel)
            loc=headers[(info>>8)&255]['offset']+relative
            if loc-128 in REMOVED_CALLS:
                if info!=4:raise ValueError('unexpected result relocation type')
                removed.add(loc-128)
            else:
                if any(off<=loc<off+len(raw) for off,raw in regions):
                    raise ValueError('unexpected relocation inside result block')
                kept.append(source[rel:rel+8])
        raw=b''.join(kept)
        if len(raw)!=sh[5]:
            out[sh[4]:sh[4]+sh[5]]=raw.ljust(sh[5],b'\0')
            struct.pack_into('<I',out,pos+20,len(raw))
    if removed!=REMOVED_CALLS:raise ValueError('missing results relocation')
    return bytes(out),dict(labels=[e['en'] for e in entries],
        regions=[dict(offset=hex(off),size=len(raw)) for off,raw in regions],
        removed_native_relocations=sorted(map(hex,removed)),runtime_tested=False)
