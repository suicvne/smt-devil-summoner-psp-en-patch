#!/usr/bin/env python3
"""Add tagged Latin text to regdata help and native persistent shop choices.

Preserve 84-byte/32-byte records and native control flow. Only 0x1001..0x1060
use Latin helpers; all other glyphs retain their original renderer. The three
existing JAL relocations stay in place and receive unrelocated ELF targets.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
from text_width_checks import check_width
import struct
import re
import patch_eboot_menu_region as menu
import extract_demon_names as archive

r = menu.r
CATALOG = r.REPO_ROOT / 'translated/regdata/menu_help.json'
SERVICE_CATALOG = r.REPO_ROOT / 'translated/regdata/service_help.json'
ITEM_CATALOG = r.REPO_ROOT / 'translated/regdata/item_help.json'
BUTTONS = {'<TRIANGLE>': 0x0671}
CODE_FILE, CODE_LIMIT = 0x140400, 0x140600
TAG = 0x1000
HELP_CALL = 0x3D6E8
EXTRA_CODE_FILE, EXTRA_CODE_LIMIT = 0x13FF30, 0x140000
QUEUED_CALL = 0x9F940
INVENTORY_HELP_CALL = 0x3EBF8
SECTION27_CALL = 0x3ECC8
TITLE_CALLS = (0x13CC4, 0x13FC8)
SHOP_HOOK = 0x79AC4


def text_codes(text):
    codes=[]
    for part in re.split(r'(<[^>]*>)',text):
        if part in BUTTONS:codes.append(BUTTONS[part])
        else:
            for char in part:
                if char=='\n':codes.append(0x8001)
                elif char in menu.eve.CHAR_TO_CODE:codes.append(TAG | menu.eve.CHAR_TO_CODE[char])
                else:raise ValueError(f'unsupported character or token {part!r}')
    return codes


def encoded_record(entry):
    codes = text_codes(entry['en'])
    size = 84 if entry['storage'] == 'regdata' else entry.get('record_bytes',32)
    if not codes or len(codes) >= size//2:
        raise ValueError(f'text exceeds record at {entry["source_offset"]}')
    width=0
    widths=[]
    for code in codes:
        if code==0x8001:widths.append(width);width=0;continue
        width += r.glyph_advance(code&255) if TAG<code<=TAG+96 else 16
    check_width(max([*widths, width]), entry['max_line_pixels'],
                f'help {entry["source_offset"]} {entry["en"]!r}')
    codes += [0x8000] * (size//2-len(codes))
    return struct.pack(('>' if entry['storage']=='regdata' else '<')+f'{len(codes)}H', *codes)


def load_entries(original, regdata, path=CATALOG):
    catalog = json.loads(path.read_text())
    if catalog['eboot_sha256'] != r.sha256(original) or catalog['regdata_sha256'] != r.sha256(regdata):
        raise ValueError('menu help source SHA mismatch')
    service = json.loads(SERVICE_CATALOG.read_text())
    if service['eboot_sha256'] != r.sha256(original):raise ValueError('service source SHA mismatch')
    races=service['races']
    if [race['id'] for race in races]!=list(range(43)) or len({race['abbreviation'] for race in races})!=43:
        raise ValueError('fusion race key must contain 43 unique abbreviations')
    readme=(r.REPO_ROOT/'distribution/README.md').read_text()
    for race in races:
        abbreviation=race['abbreviation']
        if not re.fullmatch('[A-Z]{2}',abbreviation):
            raise ValueError('fusion race codes must be two English capitals')
        if f"| {abbreviation} | {race['en']} | {race['jp']} |" not in readme:
            raise ValueError('distribution README fusion key differs from catalog')
        for base in (0x1C0CB8,0x1C0E48):
            matches=[e for e in service['entries'] if int(e['source_offset'],16)==base+8*race['id']]
            if len(matches)!=1 or matches[0]['en']!=abbreviation:
                raise ValueError('fusion heading/result abbreviation differs from key')
    catalog['entries'].extend(service['entries'])
    items=json.loads(ITEM_CATALOG.read_text())
    if items['regdata_sha256']!=r.sha256(regdata):raise ValueError('item source SHA mismatch')
    catalog['entries'].extend(items['entries'])
    catalog['deferred'].extend(items['deferred'])
    sections = archive.aligned_sections(regdata)
    seen = set()
    for entry in catalog['entries']:
        start = int(entry['source_offset'],16)
        if entry['storage']=='regdata':
            section,index = entry['section'],entry['index']
            if section in (14,30) or (section==27 and index in (32,33,38)):
                valid=0<=index<len(sections[section][1])//84 and start==sections[section][0]+84*index
            elif section in (4,5):
                valid=1<=index<=len(sections[section][1])//104 and start==sections[section][0]+104*(index-1)+20
            else:valid=False
            if not valid:raise ValueError('invalid help section or record')
            size,source = 84,regdata
            words=struct.unpack('>42H',source[start:start+84])
            if any(w in (0x8002,0x8004) for w in words):
                raise ValueError('dynamic insertion requires a separate handler')
            for button in BUTTONS.values():
                if words.count(button)!=text_codes(entry['en']).count(button):raise ValueError('native button glyph count changed')
            if words.count(0x8001) != entry['en'].count('\n'):
                raise ValueError('native help line count changed')
        elif entry['storage']=='eboot':
            size=entry.get('record_bytes',32)
            allowed = ({0x1C36FC+i*32 for i in range(4)} | {0x1C37FC+i*32 for i in range(3)} | {0x1C04B8+i*32 for i in range(64)}) if size==32 else {base+i*8 for base in (0x1C0CB8,0x1C0E48) for i in range(43)} if size==8 else set()
            if start not in allowed:
                raise ValueError('unaudited shop choice offset')
            source=original
            if '\n' in entry['en']: raise ValueError('shop choices must have one line')
        else: raise ValueError('unknown storage')
        key=entry['storage'],start
        if key in seen: raise ValueError('duplicate record')
        seen.add(key)
        if bytes.fromhex(entry['source_hex']) != source[start:start+size]:
            raise ValueError('menu help source bytes differ')
        encoded_record(entry)
    resolved={(e.get('section'),e.get('index')) for e in catalog['entries'] if e['storage']=='regdata'}
    catalog['deferred']=[d for d in catalog['deferred'] if (d.get('section'),d.get('index')) not in resolved]
    return catalog


def tagged_guard(a, reg, fallback):
    a.op(r.addiu,'t3',reg,-TAG-1)
    a.op(r.sltiu,'t3','t3',96)
    a.branch('t3',fallback)


def direct_helper(start, cursor, native_advance):
    a=menu.Assembly(start-r.FILE_BIAS)
    tagged_guard(a,'a3','native')
    a.op(r.andi,'a3','a3',0xFF)
    a.op(r.addiu,'sp','sp',-0x20)
    a.op(r.sw,'ra',0x1C,'sp');a.op(r.sw,'a3',0x18,'sp')
    a.op(r.xori,'t3','a3',96);a.branch('t3','advance')
    # Native title/help callers already supply coordinates relative to C998.
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('advance')
    a.op(r.lw,'a3',0x18,'sp');a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.addiu,'v0','v0',-native_advance)
    a.op(r.addu,cursor,cursor,'v0')  # caller applies its native advance next
    a.op(r.lw,'ra',0x1C,'sp');a.op(r.addiu,'sp','sp',0x20)
    a.emit(r.jr('ra'),'jr ra');a.emit(r.nop(),'nop',delay_slot=True)
    a.label('native');a.jump(r.DRAW_ELF)
    return a.assemble()


def shop_helper(start):
    a=menu.Assembly(start-r.FILE_BIAS)
    tagged_guard(a,'v1','native')
    a.op(r.addiu,'sp','sp',-0x20)
    a.op(r.sw,'ra',0x1C,'sp')
    a.op(r.andi,'a3','v1',0xFF);a.op(r.sw,'a3',0x18,'sp')
    a.op(r.xori,'t3','a3',96);a.branch('t3','advance')
    a.op(r.lhu,'a0',0xC,'s2');a.op(r.addu,'a0','a0','s1')
    a.op(r.lhu,'a1',0xE,'s2')
    a.addr('v1',r.LOAD_BASE+0xEC14C)
    for off,reg in ((0,'a0'),(4,'a1')):
        a.op(r.i,0x31,'v1','zero',off)
        a.emit(0x46000024,'cvt.w.s f0,f0')
        a.emit((0x11<<26)|(r.REG['v0']<<16),'mfc1 v0,f0')
        a.op(r.subu,reg,reg,'v0')
    a.op(r.addiu,'a2','zero',6);a.op(r.lw,'t0',0x10,'s2')
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.label('advance')
    a.op(r.lw,'a3',0x18,'sp');a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.addu,'s1','s1','v0')
    a.op(r.lw,'ra',0x1C,'sp');a.op(r.addiu,'sp','sp',0x20)
    a.jump(0x79B14)
    a.label('native')
    a.op(r.lhu,'v1',0xE,'s2');a.op(r.lhu,'v0',0xC,'s2')
    a.jump(SHOP_HOOK+8)
    return a.assemble()


def queued_help_helper(start):
    # 9F89C has already advanced s2 by 15 in the JAL delay slot.
    a=menu.Assembly(start-r.FILE_BIAS)
    tagged_guard(a,'a2','native')
    a.op(r.addiu,'sp','sp',-0x20)
    a.op(r.sw,'ra',0x1C,'sp')
    a.op(r.andi,'a2','a2',255);a.op(r.sw,'a2',0x18,'sp')
    a.op(r.ori,'t2','zero',menu.QUEUE_TAG)
    a.op(r.xori,'t3','a2',96);a.branch('t3','advance')
    a.jump(menu.QUEUE_ELF,True)
    a.label('advance')
    a.op(r.lw,'a3',0x18,'sp');a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.addiu,'v0','v0',-15);a.op(r.addu,'s2','s2','v0')
    a.op(r.lw,'ra',0x1C,'sp');a.op(r.addiu,'sp','sp',0x20)
    a.emit(r.jr('ra'),'jr ra');a.emit(r.nop(),'nop',delay_slot=True)
    a.label('native');a.jump(menu.QUEUE_ELF)
    return a.assemble()


def build_extra_code():
    first=queued_help_helper(EXTRA_CODE_FILE)
    raw=b''.join(i.little_endian for i in first)
    direct=EXTRA_CODE_FILE+len(raw)
    raw+=b''.join(i.little_endian for i in direct_helper(direct,'s2',16))
    if EXTRA_CODE_FILE+len(raw)>EXTRA_CODE_LIMIT:raise ValueError('extra help cave overflow')
    return raw,direct


def build_code():
    result=bytearray();starts=[]
    for fn,args in ((direct_helper,('s3',16)),(direct_helper,('s1',15)),(shop_helper,())):
        start=CODE_FILE+len(result);starts.append(start)
        result.extend(b''.join(i.little_endian for i in fn(start,*args)))
    if CODE_FILE+len(result)>CODE_LIMIT: raise ValueError('help cave exceeds allocation')
    return bytes(result),starts


def apply_patch(source, original, regdata):
    if r.sha256(original)!=r.EXPECTED_SOURCE_SHA256 or len(source)!=len(original):
        raise ValueError('unexpected EBOOT')
    catalog=load_entries(original,regdata)
    for start,code in ((r.WIDTH_WRAPPER_FILE,r.build_width_wrapper()),(r.ADVANCE_HELPER_FILE,r.build_advance_helper())):
        raw=b''.join(i.little_endian for i in code)
        if source[start:start+len(raw)]!=raw: raise ValueError('matching RR05 helpers required')
    code,starts=build_code();extra,direct=build_extra_code()
    regions=[(CODE_FILE,code),(EXTRA_CODE_FILE,extra)]
    if source[EXTRA_CODE_FILE:EXTRA_CODE_FILE+len(extra)]!=bytes(len(extra)) or original[EXTRA_CODE_FILE:EXTRA_CODE_FILE+len(extra)]!=bytes(len(extra)):
        raise ValueError("extra help cave occupied")
    if not any(h["type"]==1 and h["flags"]&1 and h["offset"]<=EXTRA_CODE_FILE and EXTRA_CODE_LIMIT<=h["offset"]+h["filesz"] for h in r.program_headers(original)):
        raise ValueError("extra help cave outside executable segment")
    if source[CODE_FILE:CODE_FILE+len(code)]!=bytes(len(code)) or original[CODE_FILE:CODE_FILE+len(code)]!=bytes(len(code)):
        raise ValueError('menu help cave occupied')
    if not any(h['type']==1 and h['flags']&1 and h['offset']<=CODE_FILE and CODE_LIMIT<=h['offset']+h['filesz'] for h in r.program_headers(original)):
        raise ValueError('help cave outside executable segment')
    relocated_calls=set()
    for elf,target in ((HELP_CALL,starts[0]),(SECTION27_CALL,starts[0]),(INVENTORY_HELP_CALL,direct),(QUEUED_CALL,EXTRA_CODE_FILE),*((c,starts[1]) for c in TITLE_CALLS)):
        off=elf+r.FILE_BIAS
        if source[off:off+4]!=struct.pack('<I',r.j(3,menu.QUEUE_ELF if elf==QUEUED_CALL else r.DRAW_ELF)):
            raise ValueError(f'unexpected native glyph call {elf:#x}')
        # Existing R_MIPS26 adds LOAD_BASE: do not pre-add it here.
        regions.append((off,struct.pack('<I',r.j(3,target-r.FILE_BIAS))))
        relocated_calls.add(off)
    off=SHOP_HOOK+r.FILE_BIAS
    expected=struct.pack('<II',r.lhu('v1',0xE,'s2'),r.lhu('v0',0xC,'s2'))
    if source[off:off+8]!=expected: raise ValueError('unexpected shop hook')
    regions.append((off,struct.pack('<II',r.j(2,menu.vma(starts[2])),r.nop())))
    patched_reg=bytearray(regdata)
    for entry in catalog['entries']:
        start=int(entry['source_offset'],16);raw=encoded_record(entry)
        if entry['storage']=='eboot':
            if source[start:start+len(raw)]!=original[start:start+len(raw)]: raise ValueError('shop source already modified')
            regions.append((start,raw))
        else: patched_reg[start:start+len(raw)]=raw
    seen_calls=set()
    for location,info,target_segment in menu.relocations(original):
        if any(start<=location<start+len(raw) for start,raw in regions):
            if location not in relocated_calls or info!=4 or target_segment['vaddr']!=0:
                raise ValueError(f'unexpected relocation in help patch {location:#x}')
            seen_calls.add(location)
    if seen_calls!=relocated_calls: raise ValueError('expected glyph-call relocation absent')
    patched=bytearray(source)
    for start,raw in regions: patched[start:start+len(raw)]=raw
    return bytes(patched),bytes(patched_reg),dict(status='static-pass-runtime-pending',entries=len(catalog['entries']),regdata_records=sum(e['storage']=='regdata' for e in catalog['entries']),shop_choices=sum(e['storage']=='eboot' for e in catalog['entries']),catalog=str(CATALOG),catalog_sha256=r.sha256(CATALOG.read_bytes()),catalogs={str(path.relative_to(r.REPO_ROOT)):r.sha256(path.read_bytes()) for path in (CATALOG,SERVICE_CATALOG,ITEM_CATALOG)},code_start=hex(CODE_FILE),code_size=len(code),helpers=list(map(hex,starts)),eboot_regions=[dict(offset=hex(s),size=len(b)) for s,b in regions],deferred=catalog['deferred'],regdata_sha256=r.sha256(patched_reg))
