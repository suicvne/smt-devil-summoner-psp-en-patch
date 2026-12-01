#!/usr/bin/env python3
"""Replace the equipment screen's copied six-glyph heading, retaining its source."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import patch_inventory_names as inventory
m=inventory.m;r=m.r
CODE_FILE,CODE_LIMIT=0x108900,0x108940
HOOK=0x2EFD8
SOURCE=0xEF9AC

def apply_patch(source,original,regdata):
    import patch_enemy_comp as comp
    if comp.CODE_FILE+len(comp.build_code()[0])>CODE_FILE:raise ValueError('COMP overlaps heading allocation')
    entries=inventory.names.load_entries(regdata)
    renderer,_,labels=inventory.build_code(entries,include_labels=True)
    if source[inventory.CODE_FILE:inventory.CODE_FILE+len(renderer)]!=renderer:raise ValueError('auto equip requires inventory renderer')
    if source[SOURCE:SOURCE+12]!=original[SOURCE:SOURCE+12]:raise ValueError('auto-equip heading source changed')
    a=m.Assembly(CODE_FILE-128)
    a.addr('t3',m.vma(CODE_FILE+24)-4)
    # The native JAL delay slot decremented s2 before entering this helper.
    # Finish the six-cell loop once, then tail-call the shared string renderer.
    a.op(r.addiu,'s2','zero',-1);a.jump(labels['render'])
    raw=b''.join(i.little_endian for i in a.assemble()).ljust(24,b'\0')+m.encode('Auto Equip')
    if CODE_FILE+len(raw)>CODE_LIMIT:raise ValueError('auto equip cave overflow')
    if source[CODE_FILE:CODE_LIMIT]!=bytes(CODE_LIMIT-CODE_FILE) or original[CODE_FILE:CODE_LIMIT]!=bytes(CODE_LIMIT-CODE_FILE):raise ValueError('auto equip cave occupied')
    off=HOOK+128
    if source[off:off+8]!=original[off:off+8] or source[off:off+4]!=struct.pack('<I',r.j(3,r.DRAW_ELF)):raise ValueError('auto equip call mismatch')
    regions=[(CODE_FILE,raw),(off,struct.pack('<I',r.j(3,CODE_FILE-128)))];seen=set()
    for loc,info,seg in m.relocations(original):
        if any(lo<=loc<lo+len(blob) for lo,blob in regions):
            if loc!=off or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected auto equip relocation')
            seen.add(loc)
    if seen!={off}:raise ValueError('auto equip relocation missing')
    out=bytearray(source)
    for start,blob in regions:out[start:start+len(blob)]=blob
    return bytes(out),dict(heading='Auto Equip',help_section=27,help_index=33,regions=[dict(offset=hex(o),size=len(b)) for o,b in regions],runtime_tested=False)
