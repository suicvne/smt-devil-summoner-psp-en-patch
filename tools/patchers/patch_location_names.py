#!/usr/bin/env python3
"""Native-signature lookup for compass and map title; no native text mutation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
import struct
import patch_eboot_menu_region as m
import patch_native_grid as grid
r=m.r
CATALOG=r.REPO_ROOT/'translated/ui/location_names.json'
CODE_FILE,CODE_LIMIT=0x13FCB0,0x13FF30
DATA_FILE,DATA_LIMIT=0x1727C8,0x172B80
BACK_FILE,BACK_LIMIT=0x1400B0,0x140200
FLOOR_FILE,FLOOR_LIMIT=0x172B80,0x172C80  # tail belongs to compendium list helper
HOOKS=(0x16784,0x48CBC)
BACKGROUND_HOOKS=(0x16548,0x165B0,0x16644,0x166AC)
POSITION_FILE=0x1905F0
RIGHT_HOOKS=(0x16578,0x165CC,0x1665C,0x166C4)
FLOOR_VMA=m.vma(0x17A640+0x367C36)
LABEL_VMA=m.vma(0x17A640+0x378704)
BUDGET=128


def load_entries(original,path=CATALOG):
    catalog=json.loads(path.read_text())
    if catalog['source_sha256']!=r.sha256(original):raise ValueError('location source hash mismatch')
    entries=catalog['entries'];seen=set();keys=set()
    for e in entries:
        key=bytes.fromhex(e['source_hex'])
        if len(key)!=8 or key in keys:raise ValueError('invalid location key')
        keys.add(key)
        for value in e['source_offsets']:
            off=int(value,16)
            if off in seen or not 0x17D902<=off<0x17EB00 or (off-0x17D902)%32 or original[off:off+8]!=key:
                raise ValueError('location source record mismatch')
            seen.add(off)
        codes=m.encode(e['en'])
        if len(codes)<2 or any(c>96 for c in codes):raise ValueError('invalid location English')
        x=0
        for c in codes[:-1]:
            if c!=96 and x+16>BUDGET:raise ValueError('location full quad exceeds layout')
            x+=r.glyph_advance(c)
    if seen!=set(range(0x17D902,0x17EB00,32)):raise ValueError('incomplete location table')
    return entries

def span(text):
    pen=right=0
    for code in m.encode(text)[:-1]:
        if code!=96:right=max(right,pen+16)
        pen+=r.glyph_advance(code)
    return right


def layout(entry,floor):
    text=entry['en']
    if not floor and span(text)>64:
        choices=[text[:i]+'\n'+text[i+1:] for i,c in enumerate(text) if c==' ']
        if choices:text=min(choices,key=lambda s:max(map(span,s.split('\n'))))
    width=max(64,(max(map(span,text.split('\n')))+7)//8*8)
    if width>128:raise ValueError('compact location overflow')
    return text,width


def build_data(entries):
    table=bytearray();strings=bytearray();shared={}
    def pointer(text):
        if text not in shared:
            shared[text]=m.vma(DATA_FILE+8+16*len(entries)+len(strings));strings.extend(m.encode(text))
        return shared[text]
    for e in entries:
        compact,width=layout(e,0);full,fw=layout(e,1)
        fullptr=pointer(full);smallptr=pointer(compact)
        table+=bytes.fromhex(e['source_hex'])+struct.pack('<IHBB',fullptr,smallptr-m.vma(DATA_FILE),width-64,fw-64)
    raw=bytes(8)+bytes(table+strings)
    if DATA_FILE+len(raw)>DATA_LIMIT:raise ValueError('location data overflow')
    return raw


class Asm(m.Assembly):
    def __init__(self,file):super().__init__(file-r.FILE_BIAS);self.links=[]
    def call(self,label):
        self.links.append((len(self.items),label));self.emit(0,'local call');self.emit(0,'nop',delay_slot=True)
    def ret(self):self.emit(r.jr('ra'),'return');self.emit(0,'nop',delay_slot=True)
    def raw(self):
        for i,label in self.links:self.items[i]=(r.j(3,r.LOAD_BASE+self.labels[label]),'local call',False,self.labels[label])
        return b''.join(i.little_endian for i in self.assemble())


def build_main(entries):
    a=Asm(CODE_FILE)
    a.label('lookup');a.addr('v0',m.vma(DATA_FILE+8));a.op(r.addiu,'t5','zero',len(entries))
    a.label('find')
    for off in range(0,8,2):
        a.op(r.lhu,'t7',off,'t3');a.op(r.lhu,'t8',off,'v0');a.op(r.subu,'t7','t7','t8');a.branch('t7','next',True)
    a.ret()
    a.label('next');a.op(r.addiu,'v0','v0',16);a.op(r.addiu,'t5','t5',-1);a.branch('t5','find',True)
    a.move('v0','zero');a.ret()
    # Shared string renderer: t3=pointer, a0/a1=pen, a2=layer, t0=color.
    a.label('render');a.op(r.addiu,'sp','sp',-32)
    regs=('s0','s1','s2','s3','s4','s5','s6','ra')
    for i,reg in enumerate(regs):a.op(r.sw,reg,i*4,'sp')
    for dst,src in (('s0','t3'),('s1','a0'),('s6','a0'),('s2','a1'),('s4','a2'),('s5','t0')):a.move(dst,src)
    a.label('loop');a.op(r.i,0x24,'s0','s3',0);a.op(r.addiu,'s0','s0',1);a.branch('s3','done')
    a.op(r.xori,'t3','s3',128);a.branch('t3','newline')
    a.op(r.xori,'t3','s3',96);a.branch('t3','advance')
    for dst,src in (('a0','s1'),('a1','s2'),('a2','s4'),('a3','s3'),('t0','s5')):a.move(dst,src)
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('advance');a.move('a3','s3');a.jump(r.ADVANCE_HELPER_ELF,True);a.op(r.addu,'s1','s1','v0');a.branch('zero','loop')
    a.label('newline');a.move('s1','s6');a.op(r.addiu,'s2','s2',16);a.branch('zero','loop')
    a.label('done')
    for i,reg in enumerate(regs):a.op(r.lw,reg,i*4,'sp')
    a.op(r.addiu,'sp','sp',32);a.ret()
    for n,label in enumerate(('compass','title')):
        a.label(label)
        if n==0:a.move('t3','s3')
        else:a.op(r.addiu,'t3','v0',2)
        a.op(r.addiu,'t6','zero',n);a.branch('zero','name')
    a.label('name');a.op(r.addiu,'sp','sp',-16);a.op(r.sw,'ra',12,'sp');a.call('lookup')
    a.op(r.lw,'ra',12,'sp');a.op(r.addiu,'sp','sp',16);a.branch('v0','native')
    a.op(r.addiu,'s0','t6',3);a.op(r.lw,'t3',8,'v0');a.branch('t6','name_draw',True)
    a.addr('t4',FLOOR_VMA);a.op(r.i,0x24,'t4','t4',0);a.branch('t4','name_draw',True)
    a.op(r.lhu,'t3',12,'v0');a.addr('t4',m.vma(DATA_FILE));a.op(r.addu,'t3','t3','t4')
    a.label('name_draw');a.jump(a.labels['render'])
    a.label('native');a.jump(r.DRAW_ELF)
    return a.raw(),a.labels


def build_background(labels):
    a=Asm(BACK_FILE)
    a.label('prepare');a.op(r.addiu,'sp','sp',-16);a.op(r.sw,'ra',12,'sp')
    a.addr('t3',LABEL_VMA);a.jump(labels['lookup'],True);a.move('t3','zero');a.branch('v0','width_ready')
    a.addr('t4',FLOOR_VMA);a.op(r.i,0x24,'t4','t4',0);a.branch('t4','no_floor')
    a.op(r.addiu,'v0','v0',1)
    a.label('no_floor');a.op(r.i,0x24,'v0','t3',14)
    a.label('width_ready');a.addr('t4',m.vma(DATA_FILE));a.op(r.sw,'t3',0,'t4')
    a.emit(0x448B0000,'mtc1 t3,f0');a.emit(0x46800020,'cvt.s.w f0,f0');a.emit(0xE5800004,'swc1 f0,4(t4)')
    a.op(r.srl,'t3','t3',3);a.op(r.addiu,'t5','zero',31);a.op(r.subu,'t3','t5','t3');a.addr('t4',m.vma(POSITION_FILE))
    for off in (0,4,8):a.op(r.i,0x28,'t4','t3',off)
    a.op(r.lw,'ra',12,'sp');a.op(r.addiu,'sp','sp',16);a.jump(0x16450)
    a.label('right');a.addr('t3',m.vma(DATA_FILE));a.emit(0xC5600004,'lwc1 f0,4(t3)');a.emit(0x46006300,'add.s f12,f12,f0');a.jump(0x6208)
    a.label('left');a.op(r.addiu,'sp','sp',-48);a.op(r.sw,'ra',44,'sp');a.op(r.sw,'a1',24,'sp')
    for off in range(0,24,4):a.op(r.lw,'t3',off,'a0');a.op(r.sw,'t3',off,'sp')
    a.emit(0xE7AC0020,'swc1 f12,32(sp)');a.emit(0xE7AD0024,'swc1 f13,36(sp)');a.jump(0x6208,True)
    a.addr('t3',m.vma(DATA_FILE));a.op(r.lw,'t4',0,'t3');a.branch('t4','left_done')
    a.op(r.lw,'t4',4,'t3');a.op(r.sw,'t4',16,'sp')
    a.op(r.lui,'t3',0x4100);a.op(r.sw,'t3',8,'sp');a.op(r.lui,'t3',0x4290);a.op(r.sw,'t3',28,'sp')
    a.emit(0xC7A0001C,'lwc1 f0,28(sp)');a.emit(0xC7AC0020,'lwc1 f12,32(sp)');a.emit(0x46006300,'add.s f12,f12,f0');a.emit(0xC7AD0024,'lwc1 f13,36(sp)')
    a.move('a0','sp');a.op(r.lw,'a1',24,'sp');a.jump(0x6208,True)
    a.label('left_done');a.op(r.lw,'ra',44,'sp');a.op(r.addiu,'sp','sp',48);a.ret()
    return a.raw(),a.labels


def build_floor(labels):
    a=Asm(FLOOR_FILE);a.label('floor');a.branch('a0','empty')
    a.op(r.addiu,'sp','sp',-32);a.op(r.sw,'ra',28,'sp');a.move('t3','sp')
    a.op(r.i,0x0A,'a0','t4',0);a.branch('t4','positive')
    a.op(r.addiu,'t4','zero',m.eve.CHAR_TO_CODE['B']);a.op(r.i,0x28,'t3','t4',0);a.op(r.addiu,'t3','t3',1);a.op(r.subu,'a0','zero','a0')
    a.label('positive');a.move('t6','zero');a.op(r.sltiu,'t4','a0',100);a.branch('t4','tens',True)
    a.op(r.addiu,'t4','zero',2);a.op(r.i,0x28,'t3','t4',0);a.op(r.addiu,'t3','t3',1);a.op(r.addiu,'a0','a0',-100);a.op(r.addiu,'t6','zero',1)
    a.label('tens');a.op(r.addiu,'t5','zero',1)
    a.label('subtract');a.op(r.sltiu,'t4','a0',10);a.branch('t4','digits',True)
    a.op(r.addiu,'a0','a0',-10);a.op(r.addiu,'t5','t5',1);a.branch('zero','subtract')
    a.label('digits');a.op(r.xori,'t4','t5',1);a.op(r.addu,'t4','t4','t6');a.branch('t4','units')
    a.op(r.i,0x28,'t3','t5',0);a.op(r.addiu,'t3','t3',1)
    a.label('units');a.op(r.addiu,'a0','a0',1);a.op(r.i,0x28,'t3','a0',0)
    a.op(r.addiu,'t4','zero',m.eve.CHAR_TO_CODE['F']);a.op(r.i,0x28,'t3','t4',1);a.op(r.i,0x28,'t3','zero',2)
    a.addr('t3',m.vma(POSITION_FILE+12));a.op(r.lw,'t3',0,'t3');a.op(r.i,0x24,'t3','t3',0);a.op(r.sll,'t3','t3',2)
    a.addr('t4',m.vma(POSITION_FILE));a.op(r.addu,'t3','t3','t4')
    a.op(r.i,0x24,'t3','a0',0);a.op(r.i,0x24,'t3','a1',2)
    a.op(r.sll,'a0','a0',3);a.op(r.addiu,'a0','a0',14);a.op(r.sll,'a1','a1',3);a.op(r.addiu,'a1','a1',40)
    a.move('t3','sp');a.op(r.addiu,'a2','zero',4);a.op(r.addiu,'t0','zero',-1);a.jump(labels['render'],True)
    a.op(r.lw,'ra',28,'sp');a.op(r.addiu,'sp','sp',32)
    a.label('empty');a.ret();return a.raw(),a.labels


def apply_patch(source,original):
    grid.validate_base(source,original);entries=load_entries(original)
    main,labels=build_main(entries);background,back=build_background(labels);floor,fl=build_floor(labels)
    regions=[(CODE_FILE,main),(BACK_FILE,background),(FLOOR_FILE,floor),(DATA_FILE,build_data(entries))]
    for (off,data),limit in zip(regions,(CODE_LIMIT,BACK_LIMIT,FLOOR_LIMIT,DATA_LIMIT)):
        if off+len(data)>limit:raise ValueError(f'location allocation overflow {off:#x}: {len(data)} > {limit-off}')
        if source[off:off+len(data)]!=bytes(len(data)) or original[off:off+len(data)]!=bytes(len(data)):raise ValueError('location cave occupied')
        if not any(h['type']==1 and h['flags']&1 and h['offset']<=off and off+len(data)<=h['offset']+h['filesz'] for h in r.program_headers(original)):raise ValueError('location cave outside executable segment')
    hooks=[(HOOKS[0],labels['compass'],r.DRAW_ELF),(HOOKS[1],labels['title'],r.DRAW_ELF),
           (0x1641C,back['prepare'],0x16450),(0x16440,fl['floor'],0x167BC)]
    hooks += [(h,back['left'],0x6208) for h in BACKGROUND_HOOKS]
    hooks += [(h,back['right'],0x6208) for h in RIGHT_HOOKS]
    for hook,target,expected in hooks:
        off=hook+r.FILE_BIAS
        if source[off:off+8]!=original[off:off+8] or source[off:off+4]!=struct.pack('<I',r.j(3,expected)):raise ValueError('location call mismatch')
        regions.append((off,struct.pack('<I',r.j(3,target))))
    off=0x48D44+r.FILE_BIAS
    if source[off:off+4]!=struct.pack('<I',r.addiu('s1','zero',176)):raise ValueError('title layout mismatch')
    regions.append((off,struct.pack('<I',r.addiu('s1','zero',240))))
    seen=set();calls={h+r.FILE_BIAS for h,_,_ in hooks}
    for loc,info,seg in m.relocations(original):
        if any(off<=loc<off+len(data) for off,data in regions):
            if loc not in calls or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected location relocation')
            seen.add(loc)
    if seen!=calls:raise ValueError('missing location relocation')
    out=bytearray(source)
    for off,data in regions:out[off:off+len(data)]=data
    if out[0x17D900:0x17EB00]!=original[0x17D900:0x17EB00]:raise ValueError('native location records changed')
    return bytes(out),dict(names=len(entries),records=144,full_quad_limit=BUDGET,hooks=[hex(h) for h,_,_ in hooks],regions=[dict(offset=hex(off),size=len(data)) for off,data in regions],layouts=[dict(en=e['en'],no_floor=layout(e,0),with_floor=layout(e,1)) for e in entries],runtime_tested=False)
