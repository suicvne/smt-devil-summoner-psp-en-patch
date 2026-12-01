#!/usr/bin/env python3
"""Route inventory/equipment, battle selection and reward names through the catalog.

Names remain native in regdata. Each hook replaces a glyph call, preserves its
arguments on fallback, and finishes the eight-cell loop after drawing English.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import patch_shop_item_names as names
m=names.m
r=m.r
CODE_FILE,CODE_LIMIT=0x140A80,0x140C0C
# RR12 replaces DNAME and RR11 replaces DISTRICT/CITY dispatch entries.
# Their entire original handlers (including delay slots) are unreachable.
# Never allocate in zero-valued overworld map cells.
SUBMENU_FILE,SUBMENU_LIMIT=0x73F38,0x73F88  # ELF 0x73EB8..0x73F08 + file bias
# 30D40/39A90 are enabled rows; 31C50 is the four-item battle reward loop.
HOOKS=(0x30BE8,0x39610,0x48518,0x2EF38,0x2F270,0x2F5B0,0x30D40,0x39A90,0x31C50)


def build_code(entries, include_labels=False):
    a=m.Assembly(CODE_FILE-r.FILE_BIAS);stubs=[]
    # Fill branch delay slots to keep the reward stub inside the existing cave.
    for n in range(5):
        stubs.append(a.pc)
        if n==0:a.op(r.lw,'t5',8,'sp');a.op(r.addiu,'t5','t5',1)
        elif n==1:
            a.op(r.addiu,'t5','s6',1);a.op(r.addiu,'t8','zero',-1)
        elif n==2:a.op(r.lw,'t5',0x54,'sp');a.op(r.addiu,'t5','t5',1)
        elif n==3:a.op(r.lhu,'t5',0x50,'s1')
        else:
            # Results: item ID is one-based; s0 counts upward through 8 cells.
            a.op(r.lhu,'t5',0x10,'s3');a.op(r.addiu,'t8','zero',7)
        a.beqz('zero','lookup_start',text='shared lookup')
        a.emit(r.addiu('t6','zero',1 if n==4 else n),'loop kind',delay_slot=True)
    a.label('lookup_start')
    _,locations=names.build_storage(entries)
    a.addr('t3',m.names.TABLE_VMA+locations[entries[0]['index']]);a.op(r.addiu,'t4','zero',len(entries))
    a.label('lookup')
    a.op(r.lhu,'t7',0,'t3');a.op(r.subu,'t7','t7','t5');a.branch('t7','found')
    a.op(r.lhu,'t3',2,'t3');a.addr('t7',m.names.TABLE_VMA);a.op(r.addu,'t3','t3','t7');a.op(r.addiu,'t4','t4',-1);a.branch('t4','lookup',True)
    a.jump(r.DRAW_ELF)
    a.label('found')
    # Stop the corresponding native loop; all its other state remains native.
    for n in range(3):
        a.op(r.xori,'t7','t6',n);a.branch('t7',f'counter{n}')
    a.op(r.addiu,'s2','zero',8);a.branch('zero','render')
    for n,reg,value in ((0,'s1',-1),(1,'s0',-1),(2,'s1',8)):
        a.label(f'counter{n}');a.beqz('zero','render',text='render catalog name')
        word=r.addu(reg,'t8','zero') if n==1 else r.addiu(reg,'zero',value)
        a.emit(word,'finish native loop',delay_slot=True)
    a.label('render')
    a.op(r.addiu,'t5','t3',4)
    a.op(r.addiu,'sp','sp',-0x20)
    for i,reg in enumerate(('s0','s1','s2','s3','s4','s5','ra')):a.op(r.sw,reg,i*4,'sp')
    a.move('s0','t5');a.move('s1','a0');a.move('s2','a1');a.move('s4','a2');a.move('s5','t0')
    a.label('loop')
    a.op(r.i,0x24,'s0','s3',0);a.op(r.addiu,'s0','s0',1);a.branch('s3','done')
    a.op(r.xori,'t3','s3',96);a.branch('t3','advance')
    a.move('a0','s1');a.move('a1','s2');a.move('a2','s4');a.move('a3','s3');a.move('t0','s5')
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('advance');a.move('a3','s3');a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.addu,'s1','s1','v0');a.branch('zero','loop')
    a.label('done')
    for i,reg in enumerate(('s0','s1','s2','s3','s4','s5','ra')):a.op(r.lw,reg,i*4,'sp')
    a.op(r.addiu,'sp','sp',0x20);a.emit(r.jr('ra'),'return');a.emit(0,'nop',delay_slot=True)
    raw=b''.join(i.little_endian for i in a.assemble())
    if CODE_FILE+len(raw)>CODE_LIMIT:raise ValueError('inventory cave overflow')
    return (raw,stubs,dict(a.labels)) if include_labels else (raw,stubs)


def build_submenu_code(entries):
    _,_,labels=build_code(entries,include_labels=True)
    a=m.Assembly(SUBMENU_FILE-r.FILE_BIAS);stubs=[a.pc]
    # Native list index = page * 8 + visible row. Keep the original loop
    # and its glyph arguments intact on a catalog miss.
    a.op(r.i,0x24,'s7','t5',0x7C);a.op(r.sll,'t5','t5',3)
    a.op(r.addu,'t5','t5','s6');a.op(r.sll,'t5','t5',1)
    a.op(r.addu,'t5','t5','s7');a.op(r.lhu,'t5',0,'t5')
    a.op(r.addiu,'t6','zero',3);a.jump(labels['lookup_start'])
    stubs.append(a.pc)
    a.op(r.addiu,'s2','zero',-1)
    a.addr('t3',m.vma(SUBMENU_LIMIT-16)-4);a.jump(labels['render'])
    raw=b''.join(i.little_endian for i in a.assemble())
    if len(raw)>SUBMENU_LIMIT-16-SUBMENU_FILE:raise ValueError('submenu code overflow')
    raw=raw.ljust(SUBMENU_LIMIT-16-SUBMENU_FILE,b'\0')+m.encode("Don't equip")
    return raw,stubs


def apply_patch(source,original,regdata):
    entries=names.load_entries(regdata)
    raw,stubs=build_code(entries)
    extra,extra_stubs=build_submenu_code(entries)
    stubs=stubs[:4]+extra_stubs+[stubs[0],stubs[1],stubs[4]]
    import retired_setup_storage
    out, relocation_regions = retired_setup_storage.claim(source, original,
        SUBMENU_FILE-r.FILE_BIAS, SUBMENU_LIMIT-r.FILE_BIAS,
        {m.names.DNAME_SLOT_FILE: m.names.CAVE_ELF,
         r.DISTRICT_SETUP_TABLE_FILE: r.SETUP_SKIP_ELF,
         r.CITY_SETUP_TABLE_FILE: r.SETUP_SKIP_ELF})
    if source[CODE_FILE:CODE_FILE+len(raw)]!=bytes(len(raw)) or original[CODE_FILE:CODE_FILE+len(raw)]!=bytes(len(raw)):
        raise ValueError('inventory cave occupied')
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=CODE_FILE and CODE_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):
        raise ValueError('inventory cave not executable')
    # Verify that the exact shared name map/strings are installed.
    code,_=names.build_code(entries)
    storage,_=names.build_storage(entries)
    if source[names.CODE_FILE:names.CODE_FILE+len(code)]!=code or any(source[start:start+len(raw)]!=raw for start,raw in storage):
        raise ValueError('inventory names require matching shop map')
    regions=[(CODE_FILE,raw),(SUBMENU_FILE,extra)];seen=set()
    for hook,stub in zip(HOOKS,stubs):
        off=hook+r.FILE_BIAS
        if source[off:off+8]!=original[off:off+8] or source[off:off+4]!=struct.pack('<I',r.j(3,r.DRAW_ELF)):
            raise ValueError('inventory glyph call mismatch')
        regions.append((off,struct.pack('<I',r.j(3,stub))))
    calls={h+r.FILE_BIAS for h in HOOKS}
    for loc,info,seg in m.relocations(original):
        if any(s<=loc<s+len(raw) for s,raw in regions):
            if SUBMENU_FILE<=loc<SUBMENU_LIMIT:continue
            if loc not in calls or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected inventory relocation')
            seen.add(loc)
    if seen!=calls:raise ValueError('missing inventory relocation')
    for s,raw in regions:out[s:s+len(raw)]=raw
    return bytes(out),dict(relocation_regions=relocation_regions,records=len(entries),hooks=[hex(h) for h in HOOKS],regions=[dict(offset=hex(s),size=len(raw)) for s,raw in regions],runtime_tested=False)
