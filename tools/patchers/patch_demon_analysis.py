#!/usr/bin/env python3
"""Offline, bounded analysis-screen routes using existing proportional glyphs.

Native loops are replaced as complete blocks. Their former instruction space
holds the generated code; only those blocks' original relocations are removed.
Text storage uses post-terminator RR12 padding, excluding every shop allocation.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json,re,struct
from pathlib import Path
import extract_demon_names as archive
import patch_inventory_names as inv
import patch_location_names as loc
import patch_overworld_names as linker
m=inv.m;r=m.r;Asm=loc.Asm
CATALOG=r.REPO_ROOT/'translated/ui/demon_analysis.json'
COMPENDIUM_CATALOG=r.REPO_ROOT/'translated/ui/compendium_status.json'
SUMMON_STUB,SUMMON_TEXT=0x87040,0x8705C
ROOT_FILE=0x16F394
RACE_FILE=0x190CAC
AFF_FILE=0x19117C
# (start,end,kind,native pointer register,counter, x,y). Full native loops.
BLOCKS=[
 (0x2CE4C,0x2CE78,'name','s2',None,82,8),
 (0x2D3D0,0x2D3FC,'name','s2',None,82,8),
 (0x34DBC,0x34DF4,'name','v0',None,82,8),
 (0x35178,0x351B0,'name','v0',None,82,8),
 (0x33450,0x33488,'name','s0',None,111,23),
 (0x33E44,0x33E80,'name','s2',None,92,('s1',75)),
 (0x2CEA8,0x2CED0,'race','s0',None,8,8),
 (0x2D42C,0x2D454,'race','s0',None,8,8),
 (0x34E0C,0x34E3C,'race','s0',None,8,8),
 (0x351C8,0x351F8,'race','s0',None,8,8),
 (0x334AC,0x334EC,'race_index','s0',None,37,23),
 (0x33E98,0x33EDC,'race_index','s2',None,21,('s1',75)),
 (0x2D4AC,0x2D4DC,'aff','s0',None,8,42),
 (0x2D4F4,0x2D524,'aff2','s0',None,8,60),
 (0x3523C,0x3526C,'aff','s0',None,8,42),
 (0x35284,0x352B4,'aff2','s0',None,8,60),
 (0x33660,0x336A4,'aff_index','s0',None,37,128),
 (0x336B4,0x336F8,'aff_index2','s0',None,37,144),
 (0x86948,0x86978,'aff','s1',None,8,42),
 (0x86990,0x869C0,'aff2','s1',None,8,60),
 (0x2E844,0x2E8A0,'spell','s2',None,11,('s1',99)),
 (0x2E958,0x2E9B4,'spell','s2',None,11,('s1',99)),
 (0x33788,0x337E4,'spell','s1',None,173,('s3',49)),
 (0x33804,0x33860,'spell','s1',None,173,('s3',49)),
]

# Shared detail pages used by COMP/Goumaden menus: stats (page 0),
# affinities/skills (page 1). The skill branches select MP vs HP costs.
# Keep distant consumers out of the shared resolver's branch-linked cave pool.
# The header uses the same 74px race column as COMP analysis.
EXTRA_BLOCKS=[
 (0x868BC,0x868E8,'name','s2',None,82,8),
 (0x86C44,0x86C70,'name','s2',None,82,8),
 (0x87020,0x8707C,'spell','s2',None,11,('s1',99)),
 (0x87134,0x87190,'spell','s2',None,11,('s1',99)),
 # Native helper 0x8A328 is shared by all four race-header/list callers.
 # Preserve its source resolver, unknown-ID fallback, position, layer/color
 # and epilogue. Its table is already byte-encoded English, not halfwords.
 (0x8A378,0x8A3BC,'race_shared','s2',None,None,None),
 (0x8A488,0x8A4B4,'name_shared','s2',None,None,None),
 (0x8AA48,0x8AA50,'summon_call',None,None,None,None),
]

# The other race-helper callers also need room for full English race names.
# These are immediate coordinate loads, including the second call's delay slot.
LAYOUT_EDITS=((0x8A844,0x8A,0xAA),(0x8B728,0x1A,0x15),(0x8B748,0x4A,0x5C),(0x8AA3C,340,330))
ICON_EDITS=((0x8AA70,321,311),(0x8AA9C,321,311))

def build_extra_code(name_target,spell_target,render,styled_name,summon,header_head,list_head):
    regions=[]
    for lo,hi,kind,ptr,_,x,y in EXTRA_BLOCKS:
        a=Asm((0x87158 if kind=='name_shared' else lo)+r.FILE_BIAS)
        if kind=='summon_call':
            a.jump(SUMMON_STUB,True)
            a.items[-1]=(r.addiu('t0','zero',-1),'native white color',True,None)
        elif kind=='race_shared':
            a.move('a0','s2');a.jump(0x2CB48,True)
            a.op(r.sll,'t5','v0',3);a.op(r.addu,'t5','s6','t5')
            for dst,src in (('a0','s0'),('a1','s3'),('a2','s5'),('t0','s4')):a.move(dst,src)
            a.jump(render,True)
        elif kind=='name_shared':
            # The narrow list caller uses x=92, matching COMP analysis's
            # 110-pixel variants. The other caller at x=170 gets full names.
            a.move('t5','s2');a.op(r.i,0x0E,'s0','t6',92);a.op(r.sltiu,'t6','t6',1);a.op(r.subu,'t6','zero','t6');a.op(r.andi,'t6','t6',list_head)
            a.move('a0','s0');a.move('a1','s4')
            a.op(r.addiu,'a2','zero',6)
            a.jump(styled_name,True);a.items[-1]=(r.addu('t0','s3','zero'),'caller color',True,None)
        else:
            a.move('t5',ptr)
            a.op(r.addiu,'a0','zero',x)
            if isinstance(y,tuple):a.op(r.addiu,'a1',y[0],y[1])
            else:a.op(r.addiu,'a1','zero',y)
            if kind=='name':a.op(r.addiu,'t6','zero',header_head)
            a.jump(name_target if kind=='name' else spell_target,True)
        if kind!='summon_call':a.jump(hi)
        raw=b''.join(i.little_endian for i in a.assemble())
        if kind=='name_shared':
            if len(raw)>0x87190-0x87158:raise ValueError('shared name stub overflow')
            regions.append((0x87158+128,raw))
            raw=struct.pack('<II',r.j(2,r.LOAD_BASE+0x87158),0)
        if len(raw)>hi-lo:raise ValueError(f'compendium trampoline overflow at {lo:#x}')
        regions.append((lo+r.FILE_BIAS,raw))
    # Use unreachable space inside an already displaced skill loop. The
    # source Summon string is stack-copied; do not mutate its six-byte record.
    a=Asm(SUMMON_STUB+r.FILE_BIAS)
    a.addr('t5',r.LOAD_BASE+SUMMON_TEXT)
    a.op(r.addiu,'a0','a1',-72);a.op(r.addiu,'a1','a2',-24)
    a.move('a2','a3');a.jump(render)
    raw=b''.join(i.little_endian for i in a.assemble())
    if SUMMON_STUB+len(raw)!=SUMMON_TEXT or SUMMON_TEXT+len(summon)>0x8707C:
        raise ValueError('Summon stub/text exceeds displaced skill loop')
    regions.append((SUMMON_STUB+r.FILE_BIAS,raw+summon))
    return regions

# Summoning list 0x89D44 uses sprite-text helpers, not the detail helpers.
# Keep native race abbreviations: the name column is only 90 pixels wide.
LIST_BLOCKS=[(0x89EF8,0x89F08,'summoning_name'),
             (0x89E04,0x89E38,'sort_label'),(0x89F9C,0x89FC4,'registration_label')]
LIST_FILE,LIST_LIMIT=0x172C80,0x172CB8  # bounded tail after location floor helper

def build_list_code(source,original,styled_name,render,header_head,comp):
    if any(source[LIST_FILE:LIST_LIMIT]) or any(original[LIST_FILE:LIST_LIMIT]):
        raise ValueError('compendium list code storage occupied')
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=LIST_FILE and LIST_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):
        raise ValueError('compendium list storage is not executable')
    entries=comp['list_labels'];regions=[]
    if len(entries)!=7:raise ValueError('compendium list requires six sort modes and one rate label')
    text_file=0x1C1D14  # 16-byte tails AFTER each native sort-label terminator
    for n,e in enumerate(entries):
        off=int(e['source_offset'],16);raw=bytes.fromhex(e['source_hex'])
        if original[off:off+len(raw)]!=raw or source[off:off+len(raw)]!=raw:
            raise ValueError('compendium list label source changed')
        encoded=m.encode(e['en'])
        if len(encoded)>32 or span(e['en'])>e['max_pixels']:
            raise ValueError('compendium list label exceeds column')
        if n<6:
            # A second, native compendium screen also reads the sort labels.
            # Retain its halfword text and terminator; use only the zero tail.
            if off+16 != text_file+n*32 or b'\x00\x80' not in raw[:16] or any(raw[16:]) or len(encoded)>16:
                raise ValueError('compendium label tail overflow')
            regions.append((off+16,encoded.ljust(16,b'\0')))
        else:
            if off!=0x1C1DC4 or len(encoded)>len(raw):raise ValueError('Registry slot overflow')
            regions.append((off,encoded.ljust(len(raw),b'\0')))
    # Called from the original row loop with the native demon ID in s1.
    a=Asm(LIST_FILE)
    a.move('a0','s1');a.jump(0x74360,True)
    a.move('t5','v0');a.op(r.addiu,'t6','zero',header_head)
    a.op(r.addiu,'a0','zero',139);a.op(r.addiu,'a1','s0',-24)
    a.op(r.addiu,'a2','zero',6);a.op(r.addiu,'t0','zero',-1)
    a.jump(styled_name,True);a.jump(0x89F08)
    raw=a.raw()
    if LIST_FILE+len(raw)>LIST_LIMIT:raise ValueError('compendium list name stub overflow')
    regions.append((LIST_FILE,raw))
    regions.append((0x89EF8+128,struct.pack('<II',r.j(2,m.vma(LIST_FILE)),0)))
    for lo,hi,kind in LIST_BLOCKS[1:]:
        a=Asm(lo+128)
        if kind=='sort_label':
            # s7 retains the native relocated high half; encode its relocated low half.
            state_lo=(r.LOAD_BASE+m.names.DATA_SEGMENT_ELF+0x3F6E10)&0xffff
            a.op(r.lw,'t3',state_lo if state_lo<0x8000 else state_lo-0x10000,'s7');a.op(r.lhu,'t3',0x30C0,'t3')
            a.op(r.sll,'t3','t3',5);a.addr('t5',m.vma(text_file));a.op(r.addu,'t5','t5','t3')
            a.op(r.addiu,'a0','zero',143);a.op(r.addiu,'a1','zero',21)
            a.op(r.addiu,'t0','zero',-1)
        else:
            a.addr('t5',m.vma(0x1C1DC4))
            a.op(r.addiu,'a0','zero',9);a.op(r.addiu,'a1','zero',146)
            a.addr('t0',0xFFBAFF00)
        a.op(r.addiu,'a2','zero',6);a.jump(render,True)
        raw=a.raw()
        if len(raw)>hi-lo:raise ValueError('compendium list label trampoline overflow')
        regions.append((lo+128,raw.ljust(hi-lo,b'\0')))
    return regions

def span(text):
    x=hi=0
    for c in m.encode(text)[:-1]:
        if c!=96:hi=max(hi,x+r.glyph_draw_offset(c)+16)
        x+=r.glyph_advance(c)
    return hi

def load_catalog(original,regdata):
    c=json.loads(CATALOG.read_text())
    if c['source_sha256']!=r.sha256(original) or c['regdata_sha256']!=r.sha256(regdata):raise ValueError('analysis source hash mismatch')
    path=r.REPO_ROOT/c['spell_catalog']
    if c['spell_catalog_sha256']!=r.sha256(path.read_bytes()):raise ValueError('analysis spell catalog changed; re-audit mapping')
    compact={e['index']:e['en'] for e in json.loads(path.read_text())['entries']}
    for e in c['spells']:
        off=int(e['source_offset'],16)
        if regdata[off:off+16]!=bytes.fromhex(e['source_hex']):raise ValueError('spell source mismatch')
        if e['catalog_index'] is not None and e['catalog_index']!=e['index']+47:raise ValueError('spell compact mapping mismatch')
        if e['catalog_index'] is not None and e['index'] not in (142,143,223) and e['en']!=compact[e['catalog_index']]:raise ValueError('existing English spelling changed without an explicit override')
        if not e['display'] or span(e['display'])>120:raise ValueError(f'spell width {e["index"]}: {e["display"]}')
    if len(c['spells'])!=208 or len(c['races'])!=42 or len(c['affinities'])!=96:raise ValueError('analysis coverage mismatch')
    import extract_item_help
    expected={e['index'] for e in extract_item_help.extract(regdata)['entries'] if e['section']==5 and e['name'] not in ('リザーブ','ブランク')}
    if {e['index'] for e in c['spells']}!=expected:raise ValueError('spell ID coverage mismatch')
    for key,text in c['demon_list_variants'].items():
        if not 1<=int(key)<=319 or span(text)>110:raise ValueError('demon list variant exceeds name column')
    glossary=json.loads((r.REPO_ROOT/'translated/regdata/service_help.json').read_text())['races'][:42]
    if c['races']!=glossary:raise ValueError('race glossary mismatch')
    for e in c['races']:
        if len(m.encode(e['en']))>8 or span(e['en'])>68:raise ValueError('race width')
    for e in c['affinities']:
        off=int(e['source_offset'],16)
        if off!=AFF_FILE+e['index']*34 or original[off:off+34]!=bytes.fromhex(e['source_hex']):raise ValueError('affinity source mismatch')
        for line in e['lines']:
            if len(m.encode(line))>17 or span(line)>114:raise ValueError(f'affinity width {e["index"]}: {line}')
    return c

def storage(source,original,c,regdata,source_regdata):
    table=m.names.build_table(m.names.load_names());start=m.names.TABLE_FILE
    occupied=bytearray(len(table))
    # Only bytes after RR12's own NUL are eligible. Reserve exact shop records,
    # including internal zeros, and all already-used bytes of the composed image.
    for off in range(0,len(table),32):
        end=off+table[off:off+32].index(0)+1;occupied[off:end]=b'\1'*(end-off)
    shops,_=inv.names.build_storage(inv.names.load_entries((r.REPO_ROOT/'game-data/regdata.bin').read_bytes()))
    for off,raw in shops:occupied[off-start:off-start+len(raw)]=b'\1'*len(raw)
    free=[]
    for slot in range(0,len(table),32):
        for match in re.finditer(b'\0+',bytes(occupied[slot:slot+32])):
            lo,hi=slot+match.start(),slot+match.end()
            if any(source[start+lo:start+hi]):raise ValueError('analysis post-terminator storage already occupied')
            free.append([lo,hi])
    regions=[]
    def alloc(raw,align=1):
        fits=[f for f in free if ((f[0]+align-1)&-align)+len(raw)<=f[1]]
        if not fits:raise ValueError(f'analysis text pool exhausted ({len(raw)} bytes, {sum(b-a for a,b in free)} free)')
        f=min(fits,key=lambda f:(f[1]-f[0],f[0]));off=(f[0]+align-1)&-align;f[0]=off+len(raw)
        regions.append((start+off,raw));return off
    variants=c['demon_list_variants']
    headers=json.loads(COMPENDIUM_CATALOG.read_text())['header_variants']
    for e in m.names.load_names():
        if span(headers.get(str(e['id']),e['en_name'] or '??'))>90:raise ValueError('header name reaches LV')
    all_texts=set(variants.values())|set(headers.values())|{'??'}
    # Native help readers stop at big-endian 8000. Store display names only
    # after BOTH original and translated terminators, in source-zero padding.
    section=archive.aligned_sections(source_regdata)[5][0]
    free_help=[]
    for i in range(255):
        lo=section+i*104+20;hi=lo+84
        ends=[]
        for image in (regdata,source_regdata):
            terms=[j for j in range(lo,hi,2) if image[j:j+2]==b'\x80\x00']
            if not terms:break
            ends.append(terms[0]+2)
        if len(ends)==2 and not any(regdata[max(ends):hi]) and not any(source_regdata[max(ends):hi]):free_help.append([max(ends),hi])
    help_regions=[];spelltexts={}
    for text in sorted({e['display'] for e in c['spells']}|{'??'},key=lambda s:(-len(m.encode(s)),s)):
        raw=m.encode(text);fits=[f for f in free_help if f[1]-f[0]>=len(raw)]
        if not fits:raise ValueError('analysis post-help-terminator pool exhausted')
        f=min(fits,key=lambda f:(f[1]-f[0],f[0]));off=f[0];f[0]+=len(raw)
        spelltexts[text]=off-section;help_regions.append((off,raw))
    blobs={('text',s):m.encode(s) for s in all_texts}
    blobs.update({('group',i):bytes(16) for i in range(32)})
    blobs.update({('variant',int(i)):bytes(6) for i in variants})
    blobs.update({('header',int(i)):bytes(6) for i in headers})
    addresses={key:alloc(raw,2 if key[0]!='text' else 1)
               for key,raw in sorted(blobs.items(),key=lambda item:(-len(item[1]),str(item[0])))}
    texts={s:addresses['text',s] for s in all_texts}
    ids={e['index']:spelltexts[e['display']] for e in c['spells']}
    roots=[addresses['group',i] for i in range(32)]
    replacements={start+roots[group]:struct.pack('<8H',*[ids.get(group*8+i,spelltexts['??']) for i in range(8)]) for group in range(32)}
    head=0
    for i,text in sorted(variants.items(),key=lambda p:int(p[0]),reverse=True):
        off=addresses['variant',int(i)]
        replacements[start+off]=struct.pack('<HHH',int(i),head,texts[text]);head=off
    header_head=0
    for i,text in sorted(headers.items(),key=lambda p:int(p[0]),reverse=True):
        off=addresses['header',int(i)]
        replacements[start+off]=struct.pack('<HHH',int(i),header_head,texts[text]);header_head=off
    regions=[(off,replacements.get(off,raw)) for off,raw in regions]
    root=struct.pack('<32H',*roots)
    if original[ROOT_FILE-12:ROOT_FILE-2]!=b'PSPCHECK\r\n' or source[ROOT_FILE:ROOT_FILE+len(root)]!=bytes(len(root)):raise ValueError('analysis root footer/padding mismatch')
    regions.append((ROOT_FILE,root))
    return regions,head,help_regions,header_head

def build_code(c,variant_head,render):
    # Logical layout is linked into the replaced loops. No map/sprite zero cells.
    a=Asm(0x150000)
    for n,(lo,hi,kind,ptr,_,x,y) in enumerate(BLOCKS):
        a.label(f'block{n}')
        a.move('t5',ptr)
        if kind=='race_index':
            a.op(r.sll,'t5','t5',1);a.addr('t3',m.vma(RACE_FILE));a.op(r.addu,'t5','t5','t3')
        elif kind.startswith('aff_index'):
            a.op(r.sll,'t5','t5',1);a.addr('t3',m.vma(AFF_FILE)+(17 if kind.endswith('2') else 0));a.op(r.addu,'t5','t5','t3')
        elif kind=='aff2':a.op(r.addiu,'t5','t5',1)
        a.op(r.addiu,'a0','zero',x)
        if isinstance(y,tuple):a.op(r.addiu,'a1',y[0],y[1])
        else:a.op(r.addiu,'a1','zero',y)
        if kind=='name':
            a.op(r.addiu,'t6','zero',variant_head if n==5 else 0);a.call('name')
        elif kind=='spell':a.call('spell')
        else:a.call('text')
        a.jump(hi)
    a.label('spell')
    a.op(r.i,0x24,'t5','t4',0)
    a.op(r.srl,'t3','t4',3);a.op(r.sll,'t3','t3',1);a.addr('t5',m.vma(ROOT_FILE));a.op(r.addu,'t3','t3','t5')
    a.op(r.lhu,'t3',0,'t3');a.addr('t5',m.names.TABLE_VMA);a.op(r.addu,'t3','t3','t5')
    a.op(r.andi,'t4','t4',7);a.op(r.sll,'t4','t4',1);a.op(r.addu,'t3','t3','t4');a.op(r.lhu,'t3',0,'t3');a.addr('t5',r.LOAD_BASE+m.names.DATA_SEGMENT_ELF+0x2F853C+5*4);a.op(r.lw,'t5',0,'t5');a.op(r.addu,'t5','t5','t3');a.branch('zero','text')
    a.label('name');a.op(r.addiu,'a2','zero',5);a.op(r.addiu,'t0','zero',-1)
    a.label('styled_name')
    a.addr('t3',r.LOAD_BASE+m.names.DATA_SEGMENT_ELF+0x2F853C+6*4);a.op(r.lw,'t3',0,'t3')
    a.op(r.subu,'t3','t5','t3');a.op(r.sltiu,'t4','t3',319*8)
    a.beqz('t4','native_name',text='dynamic name');a.emit(r.srl('t3','t3',3),'name index',delay_slot=True)
    a.op(r.addiu,'t3','t3',1)
    a.addr('t5',m.names.TABLE_VMA);a.move('t4','t6');a.branch('t6','full_name')
    a.label('variant');a.branch('t4','full_name');a.op(r.addu,'t6','t5','t4');a.op(r.lhu,'t7',0,'t6');a.op(r.subu,'t7','t7','t3');a.branch('t7','variant_found')
    a.op(r.lhu,'t4',2,'t6');a.branch('zero','variant')
    a.label('variant_found');a.op(r.lhu,'t4',4,'t6');a.beqz('zero','name_text',text='render name');a.emit(r.addu('t5','t5','t4'),'variant pointer',delay_slot=True)
    a.label('full_name');a.op(r.sll,'t3','t3',5);a.beqz('zero','name_text',text='render name');a.emit(r.addu('t5','t5','t3'),'full name pointer',delay_slot=True)
    # Dynamic custom names use the original eight-byte native glyph buffer.
    a.label('native_name');a.op(r.addiu,'sp','sp',-32)
    for i,reg in enumerate(('s0','s1','s2','s3','ra')):a.op(r.sw,reg,4*i,'sp')
    a.op(r.sw,'a2',20,'sp');a.op(r.sw,'t0',24,'sp');a.move('s0','t5');a.move('s1','a0');a.move('s2','a1');a.op(r.addiu,'s3','zero',8)
    a.label('native_loop');a.move('a0','s1');a.move('a1','s2');a.op(r.lw,'a2',20,'sp');a.op(r.i,0x24,'s0','a3',0);a.op(r.lw,'t0',24,'sp');a.jump(r.DRAW_ELF,True)
    a.op(r.addiu,'s0','s0',1);a.op(r.addiu,'s3','s3',-1)
    a.op(r.lw,'t3',20,'sp');a.op(r.addu,'s1','s1','t3')
    a.bnez('s3','native_loop',text='next native glyph');a.emit(r.addiu('s1','s1',9),'native stride: layer 5 = 14, layer 6 = 15',delay_slot=True)
    for i,reg in enumerate(('s0','s1','s2','s3','ra')):a.op(r.lw,reg,4*i,'sp')
    a.emit(r.jr('ra'),'return');a.emit(r.addiu('sp','sp',32),'restore stack',delay_slot=True)
    a.label('text');a.op(r.addiu,'a2','zero',5);a.op(r.addiu,'t0','zero',-1)
    a.label('name_text');a.jump(render)
    old=linker.CODE_CAVES
    try:
        linker.CODE_CAVES=tuple((lo+128+8,hi+128) for lo,hi,*_ in BLOCKS)
        regions,labels=linker.link_code([(0x150000,a.raw())],a.labels)
    finally:linker.CODE_CAVES=old
    regions += [(lo+128,struct.pack('<II',r.j(2,r.LOAD_BASE+labels[f'block{n}']),0)) for n,(lo,*_) in enumerate(BLOCKS)]
    return regions,labels

def apply_patch(source,original,regdata,source_regdata):
    loc.grid.validate_base(source,original);c=load_catalog(original,source_regdata)
    invcode,_,labels=inv.build_code(inv.names.load_entries(source_regdata),True)
    if source[inv.CODE_FILE:inv.CODE_FILE+len(invcode)]!=invcode:raise ValueError('analysis needs existing inventory renderer')
    data,head,help_regions,header_head=storage(source,original,c,regdata,source_regdata)
    comp=json.loads(COMPENDIUM_CATALOG.read_text());entry=comp['summon']
    if comp['source_sha256']!=r.sha256(original) or int(entry['source_offset'],16)!=0x10D3BC or entry['source_hex']!='a90a06070080' or int(entry['hook'],16)!=0x8AA48:
        raise ValueError('compendium Summon source identity changed')
    if original[0x10D3BC:0x10D3C2]!=bytes.fromhex(entry['source_hex']) or source[0x10D3BC:0x10D3C2]!=original[0x10D3BC:0x10D3C2]:
        raise ValueError('compendium Summon source changed')
    if not entry['en'] or span(entry['en'])>min(entry["max_pixels"],68):raise ValueError('Summon label exceeds button')
    summon=m.encode(entry['en'])
    render=labels['render']+4
    code,labels=build_code(c,head,render)
    extra=build_extra_code(labels['name'],labels['spell'],render,labels['styled_name'],summon,header_head,head)
    regions=code+data+extra+build_list_code(source,original,labels['styled_name'],render,header_head,comp)
    for pc,before,after in LAYOUT_EDITS:
        expected=struct.pack('<I',r.addiu('a1','zero',before))
        if original[pc+128:pc+132]!=expected or source[pc+128:pc+132]!=expected:
            raise ValueError('shared race/name layout instruction changed')
        regions.append((pc+128,struct.pack('<I',r.addiu('a1','zero',after))))
    for pc,before,after in ICON_EDITS:
        expected=struct.pack('<I',r.addiu('a3','zero',before))
        if original[pc+128:pc+132]!=expected or source[pc+128:pc+132]!=expected:raise ValueError('Triangle coordinate source changed')
        regions.append((pc+128,struct.pack('<I',r.addiu('a3','zero',after))))
    all_blocks=BLOCKS+EXTRA_BLOCKS+LIST_BLOCKS
    # All consumers of these exact fixed source arrays are included above.
    for e in c['races']:regions.append((RACE_FILE+8*e['id'],m.encode(e['en']).ljust(8,b'\0')))
    for e in c['affinities']:regions.append((AFF_FILE+34*e['index'],b''.join(m.encode(s).ljust(17,b'\0') for s in e['lines'])))
    for lo,hi,*_ in all_blocks:
        if source[lo+128:hi+128]!=original[lo+128:hi+128]:raise ValueError('analysis native block already patched')
    for off,blob in data:
        if original[off:off+len(blob)]!=bytes(len(blob)):raise ValueError('analysis storage not source-zero')
    # No branch elsewhere may enter the displaced loops' interiors.
    for pc in range(0,0xD0000,4):
        if any(lo<=pc<hi for lo,hi,*_ in all_blocks):continue
        w=struct.unpack_from('<I',original,pc+128)[0];op=w>>26;target=None
        if op in (2,3):target=(w&0x3ffffff)*4
        elif op in (1,4,5,6,7,20,21,22,23):target=pc+4+4*struct.unpack('<h',struct.pack('<H',w&65535))[0]
        if target is not None and any(lo<target<hi for lo,hi,*_ in all_blocks):raise ValueError(f'external entry {pc:#x} -> {target:#x}')
    for off,raw in regions:
        if not any(h['type']==1 and h['offset']<=off and off+len(raw)<=h['offset']+h['filesz'] for h in r.program_headers(original)):raise ValueError('analysis region outside loaded segment')
    for lo,hi in ((RACE_FILE,RACE_FILE+42*8),(AFF_FILE,AFF_FILE+96*34)):
        if source[lo:hi]!=original[lo:hi]:raise ValueError('analysis source text already changed')
    intervals=sorted((off,off+len(raw)) for off,raw in regions)
    if any(b>c for (a,b),(c,d) in zip(intervals,intervals[1:])):raise ValueError('analysis overlapping allocations')
    out=bytearray(source);removed=[];relocation_regions=[]
    # Iterate relocation metadata directly so changed instructions receive no
    # old HI16/LO16/JAL relocations. All generated addresses are already VMAs.
    shoff=struct.unpack_from('<I',original,32)[0]
    ph=r.program_headers(original)
    for n in range(struct.unpack_from('<H',original,48)[0]):
        sh=struct.unpack_from('<10I',original,shoff+n*40)
        if sh[1]!=0x700000A0:continue
        current=struct.unpack_from('<10I',source,shoff+n*40)
        kept=[]
        for pos in range(current[4],current[4]+current[5],8):
            off,info=struct.unpack_from('<II',source,pos);fileoff=ph[(info>>8)&255]['offset']+off
            if any(lo+128<=fileoff<hi+128 for lo,hi,*_ in all_blocks):
                allowed=(4,0x10005,0x10006) if any(lo+128<=fileoff<hi+128 for lo,hi,*_ in LIST_BLOCKS) else (4,)
                if info not in allowed:raise ValueError('unexpected displaced analysis relocation')
                removed.append(fileoff)
            else:kept.append(source[pos:pos+8])
        raw=b''.join(kept);out[current[4]:current[4]+current[5]]=raw.ljust(current[5],b'\0');struct.pack_into('<I',out,shoff+n*40+20,len(raw))
        relocation_regions.extend([dict(offset=hex(current[4]),size=current[5]),dict(offset=hex(shoff+n*40+20),size=4)])
    for off,raw in regions:out[off:off+len(raw)]=raw
    out_regdata=bytearray(regdata)
    for off,raw in help_regions:out_regdata[off:off+len(raw)]=raw
    return bytes(out),bytes(out_regdata),dict(relocation_regions=relocation_regions,help_padding_regions=[dict(offset=hex(off),size=len(raw)) for off,raw in help_regions],spells=208,reused_spell_catalog_records=199,new_spell_records=9,races=42,affinity_records=96,blocks=[dict(start=hex(lo),end=hex(hi),kind=k) for lo,hi,k,*_ in all_blocks],regions=[dict(offset=hex(off),size=len(raw)) for off,raw in regions],removed_relocations=len(removed),catalog_sha256=r.sha256(CATALOG.read_bytes()),compendium_catalog_sha256=r.sha256(COMPENDIUM_CATALOG.read_bytes()),runtime_tested=False)
