#!/usr/bin/env python3
"""Overworld font-queue consumers; preserve native name buffers and sprite artwork."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json, struct
import patch_location_names as loc
m=loc.m;r=m.r;Asm=loc.Asm
CATALOG=r.REPO_ROOT/'translated/ui/overworld_names.json'
MAIN,MAIN_END=0x1737CC,0x173AE8
RENDER,RENDER_END=0x175508,0x17564C
DATA=0x13EA64
DYNAMIC,DYNAMIC_END=0x1771B0,0x177310
BACK,BACK_END=0x177B40,0x177CA4
CITY=m.vma(0x17A640+0x3F6D14)
DISTRICT=CITY+6
STATE=m.vma(0x17A640+0x4098E0)
TABLE=0x1786C4
AVAIL=0x17A640+0x4FC08
LIST_LEFT,LIST_RIGHT,LIST_WIDTH=300,404,104
DASH=0x83
TRANSIENT_QUEUE_FILE=0x73EF0  # retired FNAME handler: ELF 0x73E70..0x73E84

# The left bevel fades through u=31. Repeat only the flat u=32..63
# interior, preserving the original left section and final right edge.
BACKGROUND_TILES={
    'list':[(300,0,64),(364,32,32),(396,64,8)],
    'banner':[(76,0,64)]+[(x,32,32) for x in range(140,300,32)]+[(300,64,8)],
}

def encode(s):
    return b''.join(bytes([DASH]) if c=='—' else m.encode(c)[:-1] for c in s)+b'\0'

def span(s):
    pen=right=0
    for c in encode(s)[:-1]:
        if c!=96:right=max(right,pen+(15 if c==DASH else r.glyph_draw_offset(c)+16))
        pen+=15 if c==DASH else r.glyph_advance(c)
    return right

def load_entries(original,path=CATALOG):
    c=json.loads(path.read_text())
    if c['source_sha256']!=r.sha256(original):raise ValueError('overworld source hash mismatch')
    if bytes.fromhex(c['table_hex'])!=original[TABLE:TABLE+50]:raise ValueError('overworld name table mismatch')
    if bytes.fromhex(c['availability_hex'])!=original[AVAIL:AVAIL+252]:raise ValueError('overworld availability table mismatch')
    if [e['id'] for e in c['entries']]!=list(range(6)):raise ValueError('incomplete overworld catalog')
    for e in c['entries']:
        if not e['en'] or span(e['en'])>LIST_WIDTH-14:raise ValueError('overworld full quad exceeds list bounds')
        if span('Hirasaki City — '+e['en'])>320:raise ValueError('overworld full quad exceeds banner bounds')
    return c['entries']

DATA_CAVES=((0x13EA64,0x13EA80),(0x13F174,0x13F188),(0x13F210,0x13F240),
            (0x13F2EC,0x13F300),(0x13F664,0x13F680),
            (0x13F788,0x13F7A0),(0x13F7A8,0x13F800))

def build_data(entries):
    cursors=[lo for lo,_ in DATA_CAVES];regions=[];ptrs={}
    def alloc(blob,alignment=1):
        for i,(_,hi) in enumerate(DATA_CAVES):
            start=(cursors[i]+alignment-1)&-alignment
            if start+len(blob)<=hi:
                cursors[i]=start+len(blob);regions.append((start,blob));return m.vma(start)
        raise ValueError('overworld metadata exceeds safe cave capacity')
    if alloc(bytes(4),4)!=m.vma(DATA):raise AssertionError('overworld state allocation')
    ptrs['lookup']=alloc(bytes(40),4)
    for label,tiles in BACKGROUND_TILES.items():
        ptrs[label+'_tiles']=alloc(b''.join(struct.pack('<HBB',x,u,w) for x,u,w in tiles),4)
    for text in [e['en'] for e in entries]+['Hirasaki','Asahi',' City — ',' Ward','Full Map']:
        if text not in ptrs:ptrs[text]=alloc(encode(text))
    lookup=b''.join(struct.pack('<II',m.vma(TABLE+(e['id']-1)*10),ptrs[e['en']]) for e in entries[1:])
    regions=[(off,lookup if m.vma(off)==ptrs['lookup'] else blob) for off,blob in regions]
    return regions,ptrs

def build_render():
    a=Asm(RENDER);a.op(r.addiu,'sp','sp',-32)
    for i,reg in enumerate(('s0','s1','s2','s3','s4','ra')):a.op(r.sw,reg,i*4,'sp')
    for dst,src in [('s0','t3'),('s1','a0'),('s2','a1'),('s3','a2'),('s4','t0')]:a.move(dst,src)
    a.label('loop');a.op(r.i,0x24,'s0','t3',0);a.branch('t3','done');a.op(r.addiu,'s0','s0',1)
    a.op(r.sw,'t3',24,'sp');a.op(r.xori,'t4','t3',96);a.branch('t4','advance')
    a.move('a0','s1');a.move('a1','s2');a.move('a2','t3');a.move('a3','s3');a.move('t0','s4')
    a.op(r.addiu,'t1','zero',1);a.op(r.ori,'t2','zero',m.QUEUE_TAG)
    a.op(r.xori,'t4','t3',DASH);a.branch('t4','queue',True)
    a.op(r.addiu,'a2','zero',0x1C);a.move('t2','zero')
    a.label('queue');a.jump(TRANSIENT_QUEUE_FILE-128,True)
    a.label('advance');a.op(r.lw,'a3',24,'sp');a.op(r.xori,'t4','a3',DASH);a.op(r.addiu,'v0','zero',15);a.branch('t4','step')
    a.jump(r.ADVANCE_HELPER_ELF,True)
    a.label('step');a.op(r.addu,'s1','s1','v0');a.branch('zero','loop')
    a.label('done');a.move('v0','s1')
    for i,reg in enumerate(('s0','s1','s2','s3','s4','ra')):a.op(r.lw,reg,i*4,'sp')
    a.op(r.addiu,'sp','sp',32);a.ret();return a.raw()

def build_dynamic():
    # t3=three-word native buffer, t4=packed default first two words,
    # t5=default English pointer. Unknown custom names retain native glyphs.
    a=Asm(DYNAMIC);a.op(r.lhu,'t6',0,'t3');a.op(r.lhu,'t7',2,'t3');a.op(r.sll,'t7','t7',16);a.op(r.addu,'t6','t6','t7')
    a.op(r.subu,'t6','t6','t4');a.branch('t6','custom',True);a.op(r.lhu,'t6',4,'t3');a.branch('t6','custom',True)
    a.move('t3','t5');a.jump(RENDER-128)
    a.label('custom');a.op(r.addiu,'sp','sp',-32)
    for i,reg in enumerate(('s0','s1','s2','s3','s4','s5','ra')):a.op(r.sw,reg,i*4,'sp')
    for dst,src in [('s0','t3'),('s1','a0'),('s2','a1'),('s3','a2'),('s4','t0')]:a.move(dst,src)
    a.op(r.addiu,'s5','zero',3)
    a.label('loop');a.op(r.lhu,'a2',0,'s0');a.branch('a2','next');a.op(r.xori,'t3','a2',0x8000);a.branch('t3','next');a.op(r.xori,'t3','a2',0x8020);a.branch('t3','next')
    a.move('a0','s1');a.move('a1','s2');a.move('a3','s3');a.move('t0','s4');a.op(r.addiu,'t1','zero',1);a.move('t2','zero');a.jump(TRANSIENT_QUEUE_FILE-128,True);a.op(r.addiu,'s1','s1',15)
    a.label('next');a.op(r.addiu,'s0','s0',2);a.op(r.addiu,'s5','s5',-1);a.branch('s5','loop',True)
    a.move('v0','s1')
    for i,reg in enumerate(('s0','s1','s2','s3','s4','s5','ra')):a.op(r.lw,reg,i*4,'sp')
    a.op(r.addiu,'sp','sp',32);a.ret();return a.raw()

def build_main(entries,ptrs):
    a=Asm(MAIN)
    for mode,name in enumerate(('city','suffix','list','full')):
        a.label(name);a.op(r.addiu,'t6','zero',mode);a.branch('zero','common')
    a.label('common');a.op(r.addiu,'sp','sp',-32)
    for i,reg in enumerate(('s0','s1','s2','s3','s4','ra')):a.op(r.sw,reg,i*4,'sp')
    for dst,src in [('s0','a0'),('s1','a1'),('s2','a2'),('s3','t0'),('s4','t6')]:a.move(dst,src)
    a.op(r.xori,'t4','s4',3);a.branch('t4','prefix');a.branch('s4','prefix')
    a.op(r.xori,'t3','s4',2);a.branch('t3','list_x')
    a.addr('t3',m.vma(DATA));a.op(r.lw,'s1',0,'t3');a.branch('zero','resolve')
    a.label('list_x');a.op(r.addiu,'s1','zero',LIST_LEFT+7)
    a.label('resolve')
    a.addr('t4',ptrs['lookup']);a.op(r.addiu,'t5','zero',5)
    a.label('lookup');a.op(r.lw,'t3',0,'t4');a.op(r.subu,'t3','s0','t3');a.branch('t3','found')
    a.op(r.addiu,'t4','t4',8);a.op(r.addiu,'t5','t5',-1);a.branch('t5','lookup',True)
    a.addr('t3',DISTRICT);a.addr('t4',0x0DF10CE4);a.addr('t5',ptrs['Asahi']);a.call('dynamic')
    a.addr('t3',ptrs[' Ward']);a.move('s1','v0');a.call('text');a.branch('zero','done')
    a.label('found');a.op(r.lw,'t3',4,'t4');a.call('text');a.branch('zero','done')
    a.label('prefix');a.addr('t3',CITY);a.addr('t4',0x09770F2C);a.addr('t5',ptrs['Hirasaki']);a.call('dynamic')
    a.move('s1','v0');a.addr('t3',ptrs[' City — ']);a.call('text');a.move('s1','v0')
    a.addr('t3',m.vma(DATA));a.op(r.sw,'v0',0,'t3');a.branch('s4','full_text',True);a.branch('zero','done')
    a.label('full_text');a.addr('t3',ptrs['Full Map']);a.call('text')
    a.label('done')
    for i,reg in enumerate(('s0','s1','s2','s3','s4','ra')):a.op(r.lw,reg,i*4,'sp')
    a.op(r.addiu,'sp','sp',32);a.ret()
    a.label('dynamic');a.move('a0','s1');a.move('a1','s2');a.op(r.addiu,'a2','zero',9);a.move('t0','s3');a.jump(DYNAMIC-128)
    a.label('text');a.move('a0','s1');a.move('a1','s2');a.op(r.addiu,'a2','zero',9);a.move('t0','s3');a.jump(RENDER-128)
    return a.raw(),a.labels

def build_background(ptrs):
    # Sample the blank first row; never repeat its left bevel in the interior.
    a=Asm(BACK)
    for label,tiles in BACKGROUND_TILES.items():
        count=len(tiles)
        a.label(label);a.addr('t6',ptrs[label+'_tiles']);a.op(r.addiu,'t7','zero',count);a.branch('zero','common')
    a.label('common');a.op(r.addiu,'sp','sp',-48);a.op(r.sw,'ra',44,'sp');a.op(r.sw,'a1',24,'sp')
    a.op(r.sw,'t6',28,'sp');a.op(r.sw,'t7',32,'sp')
    for off in range(0,24,4):a.op(r.lw,'t3',off,'a0');a.op(r.sw,'t3',off,'sp')
    a.op(r.sw,'zero',12,'sp');a.emit(0xE7AD0024,'swc1 f13,36(sp)')
    a.label('tile');a.op(r.lw,'t6',28,'sp');a.op(r.lhu,'t3',0,'t6');a.emit(0x448B6000,'mtc1 t3,f12');a.emit(0x46806320,'cvt.s.w f12,f12')
    for src,dst in [(2,8),(3,16)]:
        a.op(r.i,0x24,'t6','t3',src);a.emit(0x448B0000,'mtc1 t3,f0');a.emit(0x46800020,'cvt.s.w f0,f0');a.emit(0xE7A00000|dst,'swc1 f0,slot(sp)')
    a.emit(0xC7AD0024,'lwc1 f13,36(sp)');a.move('a0','sp');a.op(r.lw,'a1',24,'sp');a.jump(0x6208,True)
    a.op(r.lw,'t6',28,'sp');a.op(r.addiu,'t6','t6',4);a.op(r.sw,'t6',28,'sp');a.op(r.lw,'t7',32,'sp');a.op(r.addiu,'t7','t7',-1);a.op(r.sw,'t7',32,'sp');a.branch('t7','tile',True)
    a.op(r.lw,'ra',44,'sp');a.op(r.addiu,'sp','sp',48);a.ret();return a.raw(),a.labels

# These are unused tails of established patch allocations, NOT zero map cells.
# Include terminal NOP delay slots in their owning routines, even though
# they are zero bytes. Logical assembly addresses are never written.
CODE_CAVES=((0x13EF68,0x13F0BC),(0x13F31C,0x13F340),(0x13F348,0x13F380),(0x13F484,0x13F500),
            (0x13FE88,0x13FF30),(0x140560,0x140600),(0x140978,0x140A00),
            (0x140C0C,0x140CB8))

def link_code(routines,labels):
    instructions=[]
    for start,blob in routines:
        instructions.extend((start+i,struct.unpack_from('<I',blob,i)[0]) for i in range(0,len(blob),4))
    # Fill unconditional jump delay slots with an untargeted preceding pure
    # register instruction. Never move branches, memory operations, or ra writes.
    targets={v+128 for v in labels.values()}|{start for start,_ in routines}
    for old,w in instructions:
        if w>>26 in (2,3):targets.add(((w&0x3ffffff)<<2)-r.LOAD_BASE+128)
        elif w>>26 in (1,4,5,6,7,20,21,22,23):targets.add(old+4+4*struct.unpack('<h',struct.pack('<H',w&65535))[0])
    compact=[];i=0
    while i<len(instructions):
        old,w=instructions[i]
        if w>>26 in (2,3) and compact and i+1<len(instructions) and instructions[i+1][1]==0:
            po,pw=compact[-1];op=pw>>26
            pure=op in (9,13,15) or (op==0 and pw&63==33)
            regs=((pw>>21)&31,(pw>>16)&31,(pw>>11)&31) if op==0 else ((pw>>21)&31,(pw>>16)&31)
            if pure and 31 not in regs and po not in targets and old not in targets and instructions[i+1][0] not in targets and (len(compact)<2 or compact[-2][1]>>26 not in (1,2,3,4,5,6,7,20,21,22,23)):
                compact.pop();compact.extend([(old,w),(instructions[i+1][0],pw)]);i+=2;continue
        compact.append((old,w));i+=1
    instructions=compact
    mapping={};chunks=[];index=0
    def delay(w):return w>>26 in (2,3,4,5,6,7,1,20,21,22,23) or (w>>26==0 and w&63 in (8,9))
    for lo,hi in CODE_CAVES:
        count=min((hi-lo)//4-2,len(instructions)-index)
        if count<=0:break
        if delay(instructions[index+count-1][1]):count-=1
        part=instructions[index:index+count];chunks.append((lo,part));index+=count
        for i,(old,_) in enumerate(part):mapping[old]=lo+i*4
        if index==len(instructions):break
    if index!=len(instructions):raise ValueError(f'overworld safe cave capacity exhausted: {index} / {len(instructions)} instructions')
    regions=[]
    for n,(lo,part) in enumerate(chunks):
        words=[]
        for i,(old,w) in enumerate(part):
            op=w>>26
            if op in (2,3):
                target=((w&0x3ffffff)<<2)-r.LOAD_BASE+128
                if target in mapping:w=r.j(op,m.vma(mapping[target]))
            elif op in (1,4,5,6,7,20,21,22,23):
                imm=struct.unpack('<h',struct.pack('<H',w&65535))[0];target=old+4+4*imm
                if target not in mapping:raise ValueError('unmapped generated branch')
                rel=(mapping[target]-(lo+i*4+4))//4
                if not -32768<=rel<32768:raise ValueError('linked branch range')
                w=(w&0xffff0000)|(rel&65535)
            words.append(w)
        if n+1<len(chunks):words.extend([r.j(2,m.vma(chunks[n+1][0])),0])
        regions.append((lo,struct.pack('<'+'I'*len(words),*words)))
    return regions,{k:mapping[v+128]-128 for k,v in labels.items()}

def validate_cave_boundaries(source):
    # Two caves follow counted pointer/metric tables, not instructions.
    # All remaining code caves follow executable routines. A zero word after
    # a branch/jump belongs to that routine and cannot be used as free space.
    for lo, _ in CODE_CAVES:
        if lo in (0x13EF68, 0x13F484):
            continue
        word = struct.unpack_from('<I', source, lo - 4)[0]
        op = word >> 26
        transfer = (op in (1, 2, 3, 4, 5, 6, 7, 20, 21, 22, 23)
                    or (op == 0 and word & 63 in (8, 9))
                    or (op == 17 and (word >> 21) & 31 == 8))
        if transfer:
            raise ValueError(f'overworld cave starts in an executable delay slot: {lo:#x}')


def apply_patch(source,original):
    validate_cave_boundaries(source)
    loc.grid.validate_base(source,original);entries=load_entries(original);data,ptrs=build_data(entries);main,labels=build_main(entries,ptrs)
    background,back=build_background(ptrs)
    regions,targets=link_code([(MAIN,main),(RENDER,build_render()),(DYNAMIC,build_dynamic()),(BACK,background)],dict(labels,**{'back_'+k:v for k,v in back.items()}))
    regions.extend(data)
    for off,blob in regions:
        if source[off:off+len(blob)]!=bytes(len(blob)) or original[off:off+len(blob)]!=bytes(len(blob)):raise ValueError('overworld cave occupied')
        if not any(h['type']==1 and h['flags']&1 and h['offset']<=off and off+len(blob)<=h['offset']+h['filesz'] for h in r.program_headers(original)):raise ValueError('overworld cave outside executable segment')
    labels=targets;back={k:targets['back_'+k] for k in back}
    hooks=[(0xA377C,labels['city'],0x9F7B0),(0xA3804,labels['suffix'],0x9F7B0),(0xA4300,labels['list'],0x9F7B0),(0xA44B8,labels['full'],0x9F7B0),(0xA4238,back['list'],0x6208),(0xA3700,back['banner'],0x6208),(0xA4418,back['banner'],0x6208)]
    for hook,target,old in hooks:
        off=hook+128
        if source[off:off+8]!=original[off:off+8] or source[off:off+4]!=struct.pack('<I',r.j(3,old)):raise ValueError('overworld call mismatch')
        regions.append((off,struct.pack('<I',r.j(3,target))))
    calls={h+128 for h,_,_ in hooks};seen=set()
    for off,info,seg in m.relocations(original):
        if any(lo<=off<lo+len(blob) for lo,blob in regions):
            if off not in calls or info!=4 or seg['vaddr']!=0:raise ValueError('unexpected overworld relocation')
            seen.add(off)
    if seen!=calls:raise ValueError('missing overworld relocation')
    # Ordinary clears skip persistent slots 0/1. Start transient allocations
    # at slot 2 even when a conversation has released a reserved slot.
    import retired_setup_storage
    out, relocation_regions = retired_setup_storage.claim(source, original,
        TRANSIENT_QUEUE_FILE-128, TRANSIENT_QUEUE_FILE-128+20,
        {r.FNAME_SETUP_TABLE_FILE: r.SETUP_SKIP_ELF})
    queue=m.vma(0x17A640+0x407490)
    a=Asm(TRANSIENT_QUEUE_FILE)
    a.op(r.lui,'v0',(queue+72+0x8000)>>16)
    a.op(r.addiu,'v1','v0',(queue+72)&0xffff)
    a.op(r.addiu,'t3','zero',2)
    a.jump(m.QUEUE_ELF+12)
    regions.append((TRANSIENT_QUEUE_FILE,a.raw()))
    for off,blob in regions:out[off:off+len(blob)]=blob
    return bytes(out),dict(relocation_regions=relocation_regions,names=6,availability_rows=7,list_bounds=[LIST_LEFT,LIST_RIGHT],regions=[dict(offset=hex(off),size=len(blob)) for off,blob in regions],catalog_sha256=r.sha256(CATALOG.read_bytes()),runtime_tested=False)
