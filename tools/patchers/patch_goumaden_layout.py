#!/usr/bin/env python3
"""Viewport-safe Goumaden panels, using scaled native background UV strips."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
import patch_selection_lists as selection
p=selection.analysis;r=p.r;m=p.m;Asm=p.Asm
# The special Guide branch splits an 80px panel into 64+40px pieces.
# All child menus now use one 140px panel; reclaim only that obsolete branch.
BLOCKS=((0x7D778,0x7D8F8),)
# Checked immediate coordinate edits. Texture coordinates and row heights stay native.
# Service menus live in the central x=72..408, y=24..248 viewport.
# Keep the main menu at its native origin; cascade the third panel below
# the second, so the full English labels do not need to be abbreviated.
PANEL_X=(76,200,244)
PANEL_WIDTH=(120,140,140)
TEXT_INSET=8
EDITS=[(0x7D008,'t0',80,84)]
EDITS += [(pc,'a3',160,200) for pc in (0x7D638,0x7D680,0x7D6CC)]
EDITS += [(0x7D72C,'t0',164,208),(0x7DDB4,'s4',244,244),
          (0x7DDFC,'v1',268,244),(0x7DED0,'s2',4,8)]


def build_code():
    a=Asm(0x7D778+128)
    # Called only by background queue replay. s0 is the native queue byte offset.
    a.addr('t3',r.LOAD_BASE+m.names.DATA_SEGMENT_ELF+0x3F6E10)
    a.op(r.lw,'t3',0,'t3');a.op(r.addu,'t3','t3','s0')
    a.op(r.lw,'t4',0x1400,'t3');a.op(r.addiu,'t4','t4',-1)
    a.op(r.sltiu,'t5','t4',3);a.branch('t5','native')
    a.op(r.lw,'t5',0x1404,'t3');a.op(r.xori,'t5','t5',0x45);a.branch('t5','native',True)
    a.op(r.addiu,'t5','zero',76);a.branch('t4','origin')
    a.op(r.addiu,'t5','zero',200);a.op(r.addiu,'t6','t4',-1);a.branch('t6','origin')
    a.op(r.addiu,'t5','zero',244)
    a.label('origin')
    a.op(r.lw,'t6',0x140C,'t3');a.op(r.subu,'t6','t6','t5');a.branch('t6','native',True)
    for off,value in ((0x1414,432),(0x141C,80)):
        a.op(r.lw,'t5',off,'t3');a.op(r.xori,'t5','t5',value);a.branch('t5','native',True)
    a.op(r.addiu,'t5','t4',-2);a.branch('t5','scale',True)
    # Third panel starts four pixels below its parent's bottom edge.
    a.op(r.subu,'t3','t3','s0');a.op(r.i,0x24,'t3','t5',0x1E25)
    a.op(r.sll,'t5','t5',4);a.op(r.addiu,'t5','t5',12)
    a.emit(0x448D0000,'mtc1 t5,f0');a.emit(0x46800020,'cvt.s.w f0,f0')
    a.emit(0x46006B40,'add.s f13,f13,f0')
    a.label('scale')
    # 62F4 scales around the source center: compensate (width-80)/2.
    a.op(r.lui,'t3',0x41F0);a.op(r.lui,'t5',0x3FE0) # 30, 1.75
    a.branch('t4','dimensions',True)
    a.op(r.lui,'t3',0x41A0);a.op(r.lui,'t5',0x3FC0) # 20, 1.5
    a.label('dimensions')
    a.emit(0x448B0000,'mtc1 t3,f0');a.emit(0x46006300,'add.s f12,f12,f0')
    a.emit(0x44807000,'mtc1 zero,f14 (rotation=0)')
    a.emit(0x448D7800,'mtc1 t5,f15 (x scale)')
    a.op(r.lui,'t3',0x3F80);a.emit(0x448B8000,'mtc1 t3,f16 (y scale=1)')
    a.jump(0x62F4)
    a.label('native');a.jump(0x6208)
    a.label('third_text')
    a.addr('t3',r.LOAD_BASE+m.names.DATA_SEGMENT_ELF+0x3F6E10)
    a.op(r.lw,'t3',0,'t3');a.op(r.i,0x24,'t3','t3',0x1E25)
    a.op(r.sll,'t3','t3',4);a.op(r.addiu,'t3','t3',12)
    a.op(r.addu,'t1','t1','t3');a.jump(0x79834)
    raw=a.raw()
    if len(raw)>0x7D8F8-0x7D778:raise ValueError('Goumaden adapter overflow')
    return raw,a.labels['third_text']


def apply_patch(source,original):
    raw,text_hook=build_code()
    out,report=selection.replace_blocks(source,original,BLOCKS,[(0x7D778+128,raw)])
    out=bytearray(out);regions=list(report['regions'])
    for pc,reg,before,after in EDITS:
        base='s4' if pc==0x7DED0 else 'zero'
        expected=struct.pack('<I',r.addiu(reg,base,before))
        if source[pc+128:pc+132]!=expected or original[pc+128:pc+132]!=expected:raise ValueError(f'Goumaden coordinate changed: {pc:#x}')
        struct.pack_into('<I',out,pc+128,r.addiu(reg,base,after));regions.append(dict(offset=hex(pc+128),size=4))
    # All widths now use the standard child path, including Guide.
    if source[0x7D61C+128:0x7D624+128]!=original[0x7D61C+128:0x7D624+128] or struct.unpack_from('<I',original,0x7D61C+128)[0]>>26!=4:raise ValueError('Goumaden special branch changed')
    out[0x7D61C+128:0x7D620+128]=bytes(4);regions.append(dict(offset=hex(0x7D61C+128),size=4))
    hook=0x79D7C
    if source[hook+128:hook+132]!=struct.pack('<I',r.j(3,0x6208)):raise ValueError('Goumaden queue replay hook changed')
    # Keep its JAL relocation: this is an ELF-relative target.
    struct.pack_into('<I',out,hook+128,r.j(3,0x7D778));regions.append(dict(offset=hex(hook+128),size=4))
    hook=0x7DF04
    if source[hook+128:hook+132]!=struct.pack('<I',r.j(3,0x79834)):raise ValueError('Goumaden third text hook changed')
    struct.pack_into('<I',out,hook+128,r.j(3,text_hook));regions.append(dict(offset=hex(hook+128),size=4))
    report.update(regions=regions,columns=[dict(x=x,width=w,text_x=x+TEXT_INSET) for x,w in zip(PANEL_X,PANEL_WIDTH)],
                  third_panel_y='84 + 16 * parent_row_count',viewport=[72,24,408,248],texture_uv_preserved=True)
    return bytes(out),report
