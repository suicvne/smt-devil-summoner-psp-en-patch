#!/usr/bin/env python3
"""English spell selection, retaining native filtering, costs and row state.

Only complete name loops are displaced. Generated code occupies their old
instruction bytes; spell strings and the two-level lookup are owned by Analyse.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import patch_demon_analysis as analysis
r=analysis.r;m=analysis.m;Asm=analysis.Asm
# start, end, ID source, x source, row source, color. IDs are one-based.
SPELL_BLOCKS=(
    (0x30590,0x305C8,'s6+1','s0',('s3',75),0x80ffffff),
    (0x306DC,0x30710,'s6+1','s0',('s3',75),0xffffffff),
    (0x3164C,0x316A8,'*s2',148,('s1',61),0xffffffff),
    (0x31828,0x31884,'*s2',148,('s1',61),0xffffffff),
    (0x39FDC,0x3A02C,'s5+1','s1',('page',-14),0x80ffffff),
    (0x3A4AC,0x3A4F8,'s5+1','s1',('page',-14),0xffffffff),
    (0x3E428,0x3E45C,'s6+1','s2',('s3',75),0xffffffff),
    (0x3E528,0x3E560,'s6+1','s2',('s3',75),0x80ffffff),
)


def build_code(regdata):
    _,_,labels=analysis.inv.build_code(analysis.inv.names.load_entries(regdata),True)
    render=labels['render']+4
    a=Asm(0x150000)
    for n,(lo,hi,ident,x,y,color) in enumerate(SPELL_BLOCKS):
        a.label(f'spell{n}')
        if ident.startswith('*'):a.op(r.i,0x24,ident[1:],'t4',0)
        else:a.op(r.addiu,'t4',ident[:-2],1)
        if isinstance(x,int):a.op(r.addiu,'a0','zero',x)
        else:a.move('a0',x)
        if y[0]=='page':
            a.op(r.i,0x24,'s7','t3',(r.LOAD_BASE+m.names.DATA_SEGMENT_ELF+0x76B17)&0xffff)
            a.op(r.sll,'t3','t3',3);a.op(r.subu,'t3','s3','t3')
            a.op(r.sll,'a1','t3',4);a.op(r.addu,'a1','a1','t3');a.op(r.addu,'a1','a1','s4')
            a.op(r.addiu,'a1','a1',y[1])
        else:a.op(r.addiu,'a1',y[0],y[1])
        a.op(r.addiu,'a2','zero',5);a.addr('t0',color)
        a.call('spell_id');a.jump(hi)
    a.label('spell_id')
    a.op(r.srl,'t3','t4',3);a.op(r.sll,'t3','t3',1)
    a.addr('t5',m.vma(analysis.ROOT_FILE));a.op(r.addu,'t3','t3','t5')
    a.op(r.lhu,'t3',0,'t3');a.addr('t5',m.names.TABLE_VMA);a.op(r.addu,'t3','t3','t5')
    a.op(r.andi,'t4','t4',7);a.op(r.sll,'t4','t4',1);a.op(r.addu,'t3','t3','t4');a.op(r.lhu,'t3',0,'t3')
    a.addr('t5',r.LOAD_BASE+m.names.DATA_SEGMENT_ELF+0x2F853C+5*4)
    a.op(r.lw,'t5',0,'t5');a.op(r.addu,'t5','t5','t3');a.jump(render)
    old=analysis.linker.CODE_CAVES
    try:
        analysis.linker.CODE_CAVES=tuple((lo+136,hi+128) for lo,hi,*_ in SPELL_BLOCKS)
        regions,labels=analysis.linker.link_code([(0x150000,a.raw())],a.labels)
    finally:analysis.linker.CODE_CAVES=old
    regions += [(lo+128,struct.pack('<II',r.j(2,r.LOAD_BASE+labels[f'spell{n}']),0)) for n,(lo,*_) in enumerate(SPELL_BLOCKS)]
    return regions


def replace_blocks(source,original,blocks,regions):
    """Validate source ownership and remove only relocations in displaced code."""
    analysis.loc.grid.validate_base(source,original)
    for lo,hi,*_ in blocks:
        if source[lo+128:hi+128]!=original[lo+128:hi+128]:raise ValueError(f'selection block already modified: {lo:#x}')
    for pc in range(0,0xD0000,4):
        if any(lo<=pc<hi for lo,hi,*_ in blocks):continue
        w=struct.unpack_from('<I',original,pc+128)[0];op=w>>26;target=None
        if op in (2,3):target=(w&0x3ffffff)*4
        elif op in (1,4,5,6,7,20,21,22,23):target=pc+4+4*struct.unpack('<h',struct.pack('<H',w&65535))[0]
        if target is not None and any(lo<target<hi for lo,hi,*_ in blocks):raise ValueError(f'external selection entry {pc:#x} -> {target:#x}')
    ph=r.program_headers(original)
    for off,raw in regions:
        if not any(lo+128<=off and off+len(raw)<=hi+128 for lo,hi,*_ in blocks):raise ValueError('selection code outside displaced block')
        if not any(h['type']==1 and h['flags']&1 and h['offset']<=off and off+len(raw)<=h['offset']+h['filesz'] for h in ph):raise ValueError('selection code outside executable segment')
    intervals=sorted((off,off+len(raw)) for off,raw in regions)
    if any(b>c for (a,b),(c,d) in zip(intervals,intervals[1:])):raise ValueError('overlapping selection code')
    out=bytearray(source);removed=[];relocation_regions=[]
    shoff=struct.unpack_from('<I',original,32)[0]
    for n in range(struct.unpack_from('<H',original,48)[0]):
        sh=struct.unpack_from('<10I',source,shoff+n*40)
        if sh[1]!=0x700000A0:continue
        kept=[]
        for pos in range(sh[4],sh[4]+sh[5],8):
            off,info=struct.unpack_from('<II',source,pos);fileoff=ph[(info>>8)&255]['offset']+off
            if any(lo+128<=fileoff<hi+128 for lo,hi,*_ in blocks):
                if info not in (4,0x10005,0x10006):raise ValueError('unexpected selection relocation')
                removed.append(fileoff)
            else:kept.append(source[pos:pos+8])
        raw=b''.join(kept);out[sh[4]:sh[4]+sh[5]]=raw.ljust(sh[5],b'\0');struct.pack_into('<I',out,shoff+n*40+20,len(raw))
        relocation_regions.extend([dict(offset=hex(sh[4]),size=sh[5]),dict(offset=hex(shoff+n*40+20),size=4)])
    for off,raw in regions:out[off:off+len(raw)]=raw
    return bytes(out),dict(blocks=[dict(start=hex(lo),end=hex(hi)) for lo,hi,*_ in blocks],regions=[dict(offset=hex(off),size=len(raw)) for off,raw in regions],relocation_regions=relocation_regions,removed_relocations=len(removed),runtime_tested=False)


def apply_patch(source,original,regdata):
    raw,_,_=analysis.inv.build_code(analysis.inv.names.load_entries(regdata),True)
    if source[analysis.inv.CODE_FILE:analysis.inv.CODE_FILE+len(raw)]!=raw or not any(source[analysis.ROOT_FILE:analysis.ROOT_FILE+64]):raise ValueError('selection requires Analyse lookup and inventory renderer')
    out,report=replace_blocks(source,original,SPELL_BLOCKS,build_code(regdata))
    report['spell_names']=208
    return out,report
