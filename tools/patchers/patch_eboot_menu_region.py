#!/usr/bin/env python3
"""Translate known menu pointers and replay Latin glyphs through the native queue.

The original JP strings and all their references stay byte-identical. Only
9F67C callers whose starting pointer occurs in the audited catalog are routed.
This layer requires the RR05 geometry/advance helpers and RR12 name table.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
from text_width_checks import check_width
import re
import struct
from pathlib import Path

import encode_english_eve as eve
import patch_dialogue_reroute as r
import patch_demon_name_reroute as names

CATALOG = r.REPO_ROOT / 'translated/eboot/menu_ui.json'
MAP_FILE, MAP_LIMIT = 0x13EA80, 0x13F0BC
TEXT_FILE, TEXT_LIMIT = 0x171C00, 0x1727C8
CODE_FILE, CODE_LIMIT = 0x140200, 0x140400
REPLAY_FILE, REPLAY_LIMIT = 0x140A00, 0x140A80
ENTRY_ELF, REPLAY_HOOK_ELF = 0x9F67C, 0x9F358
QUEUE_ELF, MAG_ELF = 0x9EEA8, 0x9F508
NAME_ID_VMA = r.LOAD_BASE + names.DATA_SEGMENT_ELF + 0x407080
QUEUE_TAG = 0x5252
TOKENS = {'\n': 0x80, '<MAG>': 0x81, '<DNAME>': 0x82}


def vma(file_offset):
    return r.LOAD_BASE + file_offset - r.FILE_BIAS


def encode(text):
    parts = re.split(r'(<[^>]*>|\n)', text)
    out = bytearray()
    for part in parts:
        if part in TOKENS:
            out.append(TOKENS[part])
        else:
            for char in part:
                if char not in eve.CHAR_TO_CODE:
                    raise ValueError(f'unsupported menu character/token: {part!r}')
                out.append(eve.CHAR_TO_CODE[char])
    return bytes(out) + b'\0'


def load_entries(original, path=CATALOG):
    catalog = json.loads(path.read_text())
    if catalog['source_sha256'] != r.sha256(original):
        raise ValueError('menu catalog source SHA mismatch')
    entries = catalog['entries']
    offsets = [int(e['source_offset'], 16) for e in entries]
    if offsets != sorted(set(offsets)) or not entries:
        raise ValueError('menu offsets must be unique and sorted')
    name_width = max(sum(r.glyph_advance(eve.CHAR_TO_CODE[c]) for c in e['en_name'] or '??')
                     for e in names.load_names())
    previous_end = 0
    for entry, start in zip(entries, offsets):
        end = int(entry['source_end'], 16)
        raw = bytes.fromhex(entry['source_hex'])
        if start < previous_end or not 0x1C13D8 <= start < end <= 0x1C3E5C or len(raw) != end-start:
            raise ValueError('invalid or overlapping menu source range')
        previous_end = end
        if original[start:end] != raw or len(raw) % 2:
            raise ValueError(f'menu source bytes differ at {start:#x}')
        words = struct.unpack('<'+'H'*(len(raw)//2), raw)
        if words[-1] not in (0xFFF2, 0x8000) or any(w in (0xFFF2, 0x8000) for w in words[:-1]):
            raise ValueError('menu source must be one complete native prompt')
        encoded = encode(entry['en'])
        if not entry['en'].strip() or len(encoded) > 256:
            raise ValueError('empty or oversized menu translation')
        for native, token in ((0xFFD2, 0x82), (0xFFD5, 0x81)):
            if words.count(native) != encoded.count(token):
                raise ValueError('dynamic menu insertion count changed')
        # These windows offer two lines; preserve their native line count.
        if sum(w in (0xFFF3, 0x8001) for w in words) != encoded.count(0x80):
            raise ValueError(f'line count changed at {start:#x}')
        widths, width = [], 0
        for code in encoded:
            if code in (0, 0x80):
                widths.append(width); width = 0
            elif code == 0x81:
                width += 8 * 15  # native MAG formatter: at most eight digits
            elif code == 0x82:
                width += name_width
            else:
                width += r.glyph_advance(code)
        check_width(max(widths), entry['max_line_pixels'],
                    f'menu {start:#x} {entry["en"]!r}')
    return entries


def build_data(entries):
    mapping, strings = bytearray(), bytearray()
    shared = {}
    for entry in entries:
        data = encode(entry['en'])
        if data not in shared:
            shared[data] = vma(TEXT_FILE) + len(strings)
            strings.extend(data)
        mapping.extend(struct.pack('<II', vma(int(entry['source_offset'],16)), shared[data]))
    if MAP_FILE + len(mapping) > MAP_LIMIT or TEXT_FILE + len(strings) > TEXT_LIMIT:
        raise ValueError('menu table exceeds its allocation')
    return bytes(mapping), bytes(strings)


class Assembly(r.Assembler):
    def op(self, fn, *args):
        self.emit(fn(*args), f'{fn.__name__} '+','.join(map(str,args)))
    def move(self, dst, src):
        self.op(r.addu, dst, src, 'zero')
    def addr(self, reg, value):
        self.op(r.lui, reg, value >> 16)
        self.op(r.ori, reg, reg, value & 0xFFFF)
    def branch(self, reg, label, nonzero=False):
        (self.bnez if nonzero else self.beqz)(reg, label, text=f'branch {reg} {label}')
        self.emit(r.nop(), 'nop', delay_slot=True)
    def jump(self, elf, link=False):
        self.emit(r.j(3 if link else 2, r.LOAD_BASE + elf), f'{"jal" if link else "j"} {elf:#x}', jump_target=elf)
        self.emit(r.nop(), 'nop', delay_slot=True)


def build_entry(count, include_labels=False):
    a = Assembly(CODE_FILE-r.FILE_BIAS)
    # Lookup uses only caller-scratch registers outside the six input args.
    a.addr('t3', vma(MAP_FILE))
    a.op(r.addiu, 't4', 'zero', count)
    a.label('lookup')
    a.op(r.lw, 't5', 0, 't3')
    a.op(r.subu, 't6', 'a0', 't5')
    a.branch('t6', 'found')
    a.op(r.addiu, 't3', 't3', 8)
    a.op(r.addiu, 't4', 't4', -1)
    a.branch('t4', 'lookup', True)
    # Displaced original prologue. No argument or saved-register changes.
    a.op(r.addiu, 'sp', 'sp', -0x30)
    a.op(r.sw, 's4', 0x20, 'sp')
    a.jump(ENTRY_ELF+8)
    a.label('found')
    a.op(r.lw, 't7', 4, 't3')
    a.op(r.addiu, 'sp', 'sp', -0x40)
    for i, reg in enumerate([f's{i}' for i in range(8)]+['ra']):
        a.op(r.sw, reg, 0x10+i*4, 'sp')
    a.move('s0','t7'); a.move('s1','a1'); a.move('s2','a2')
    a.move('s3','a1'); a.move('s4','t1'); a.move('s5','a3'); a.move('s6','t0')
    a.op(r.sw,'zero',8,'sp')  # resume pointer while inserting a name
    a.op(r.addiu,'t3','zero',512)
    a.op(r.sw,'t3',12,'sp')  # fail-closed bound, including a dynamic name
    a.label('loop')
    a.op(r.lw,'t3',12,'sp')
    a.branch('t3','done')
    a.op(r.addiu,'t3','t3',-1); a.op(r.sw,'t3',12,'sp')
    a.op(r.i,0x24,'s0','s7',0)
    a.op(r.addiu,'s0','s0',1)
    a.branch('s7','end_string')
    for code,label in ((0x80,'newline'),(0x81,'mag'),(0x82,'name')):
        a.op(r.xori,'t3','s7',code); a.branch('t3',label)
    a.op(r.sltiu,'t3','s7',97); a.branch('t3','done')
    a.op(r.xori,'t3','s7',96); a.branch('t3','advance')
    a.move('a0','s1'); a.move('a1','s2'); a.move('a2','s7')
    a.move('a3','s5'); a.move('t0','s6')
    a.op(r.addiu,'t1','zero',1); a.op(r.ori,'t2','zero',QUEUE_TAG)
    a.jump(QUEUE_ELF,True)
    a.label('advance')
    a.move('a3','s7'); a.jump(r.ADVANCE_HELPER_ELF,True)
    a.op(r.addu,'s1','s1','v0'); a.branch('zero','loop')
    a.label('newline')
    a.move('s1','s3'); a.op(r.addu,'s2','s2','s4'); a.branch('zero','loop')
    a.label('mag')
    a.op(r.sw,'s1',0,'sp'); a.op(r.sw,'s2',4,'sp')
    a.move('a0','sp'); a.op(r.addiu,'a1','sp',4)
    a.move('a2','s5'); a.move('a3','s6'); a.jump(MAG_ELF,True)
    a.op(r.lw,'s1',0,'sp'); a.op(r.lw,'s2',4,'sp'); a.branch('zero','loop')
    a.label('name')
    a.op(r.sw,'s0',8,'sp')
    a.addr('t3',NAME_ID_VMA); a.op(r.lhu,'t4',0,'t3')
    a.op(r.sltiu,'t5','t4',320); a.branch('t5','valid_id',True)
    a.move('t4','zero')
    a.label('valid_id')
    a.op(r.sll,'t4','t4',5); a.addr('s0',names.TABLE_VMA)
    a.op(r.addu,'s0','s0','t4'); a.branch('zero','loop')
    a.label('end_string')
    a.op(r.lw,'s0',8,'sp'); a.op(r.sw,'zero',8,'sp')
    a.branch('s0','loop',True)
    a.label('done')
    for i, reg in enumerate([f's{i}' for i in range(8)]+['ra']):
        a.op(r.lw,reg,0x10+i*4,'sp')
    a.op(r.addiu,'sp','sp',0x40)
    a.emit(r.jr('ra'),'jr ra'); a.emit(r.nop(),'nop',delay_slot=True)
    instructions=a.assemble()
    return (instructions,dict(a.labels)) if include_labels else instructions


def build_replay():
    a = Assembly(REPLAY_FILE-r.FILE_BIAS)
    a.op(r.xori,'t3','v0',QUEUE_TAG); a.branch('t3','english')
    # Displaced bnez v0,9F3C0 / move a0,sp.
    a.move('a0','sp'); a.branch('v0','native_atlas',True)
    a.jump(0x9F360)
    a.label('native_atlas'); a.jump(0x9F3C0)
    a.label('english')
    a.op(r.lw,'a0',0,'s0'); a.op(r.lw,'a1',4,'s0')
    # The queue has final screen coordinates; helper adds runtime offsets.
    a.addr('v1',r.LOAD_BASE+0xEC14C)
    for off,reg in ((0,'a0'),(4,'a1')):
        a.op(r.i,0x31,'v1','zero',off)  # lwc1 f0
        a.emit(0x46000024,'cvt.w.s f0,f0')
        a.emit((0x11<<26)|(r.REG['v0']<<16),'mfc1 v0,f0')
        a.op(r.subu,reg,reg,'v0')
    a.op(r.lw,'a2',8,'s0'); a.op(r.lw,'a3',0x18,'s0'); a.op(r.lw,'t0',0x1C,'s0')
    a.jump(r.WIDTH_WRAPPER_ELF,True)
    a.jump(0x9F398)
    return a.assemble()


def relocations(original):
    headers = r.program_headers(original)
    table = struct.unpack_from('<I',original,32)[0]
    for i in range(struct.unpack_from('<H',original,48)[0]):
        section = struct.unpack_from('<10I',original,table+i*40)
        if section[1] != 0x700000A0:
            continue
        for off in range(section[4],section[4]+section[5],8):
            relative,info = struct.unpack_from('<II',original,off)
            yield headers[(info>>8)&255]['offset']+relative, info, headers[(info>>16)&255]


def apply_patch(source, original):
    if r.sha256(original) != r.EXPECTED_SOURCE_SHA256 or len(source) != len(original):
        raise ValueError('unexpected source EBOOT')
    entries = load_entries(original)
    mapping, strings = build_data(entries)
    for start,code in ((r.WIDTH_WRAPPER_FILE,r.build_width_wrapper()),
                       (r.ADVANCE_HELPER_FILE,r.build_advance_helper())):
        expected = b''.join(i.little_endian for i in code)
        if source[start:start+len(expected)] != expected:
            raise ValueError('menu patch requires matching RR05 geometry and advance helpers')
    table = names.build_table(names.load_names())
    if source[names.TABLE_FILE:names.TABLE_FILE+len(table)] != table:
        raise ValueError('menu patch requires matching RR12 name table')
    code, replay = build_entry(len(entries)), build_replay()
    regions = [(MAP_FILE,mapping),(TEXT_FILE,strings),
               (CODE_FILE,b''.join(i.little_endian for i in code)),
               (REPLAY_FILE,b''.join(i.little_endian for i in replay))]
    for (start,blob),limit in zip(regions,(MAP_LIMIT,TEXT_LIMIT,CODE_LIMIT,REPLAY_LIMIT)):
        if start+len(blob)>limit or source[start:start+len(blob)] != bytes(len(blob)) or original[start:start+len(blob)] != bytes(len(blob)):
            raise ValueError(f'menu allocation occupied or oversized: {start:#x}')
        if not any(h['type']==1 and h['flags']&1 and h['offset']<=start and start+len(blob)<=h['offset']+h['filesz'] for h in r.program_headers(original)):
            raise ValueError('menu allocation outside executable load segment')
    expected_hooks = ((ENTRY_ELF, struct.pack('<II',r.addiu('sp','sp',-0x30),r.sw('s4',0x20,'sp')),CODE_FILE),
                      (REPLAY_HOOK_ELF,struct.pack('<II',r.bne('v0','zero',(0x9F3C0-(REPLAY_HOOK_ELF+4))//4),r.addu('a0','sp','zero')),REPLAY_FILE))
    for elf,old,target in expected_hooks:
        start=elf+r.FILE_BIAS
        if original[start:start+8]!=old or source[start:start+8]!=old:
            raise ValueError(f'unexpected menu hook at {elf:#x}')
        regions.append((start,struct.pack('<II',r.j(2,vma(target)),r.nop())))
    for location,info,target_segment in relocations(original):
        if any(start<=location<start+len(blob) for start,blob in regions):
            raise ValueError('loader relocation overlaps a menu patch region')
        if info&255 == 2:
            target=struct.unpack_from('<I',original,location)[0]+target_segment['vaddr']+r.FILE_BIAS
            if any(start<=target<start+len(blob) for start,blob in regions[:4]):
                raise ValueError('native relocated pointer targets a menu allocation')
    for instructions in (code,replay):
        for index,ins in enumerate(instructions):
            if ins.branch_target is not None or ins.jump_target is not None or ins.word == r.jr('ra'):
                if not instructions[index+1].delay_slot:
                    raise ValueError('missing branch delay slot')
            if ins.jump_target is not None and r.jump_target(r.LOAD_BASE+ins.address,ins.word)!=r.LOAD_BASE+ins.jump_target:
                raise ValueError('invalid menu jump target')
    output=bytearray(source)
    for start,blob in regions:
        output[start:start+len(blob)] = blob
    changed=[i for i,(x,y) in enumerate(zip(source,output)) if x!=y]
    if any(not any(start<=i<start+len(blob) for start,blob in regions) for i in changed):
        raise AssertionError('menu patch changed undeclared bytes')
    return bytes(output), dict(status='static-pass-runtime-pending',runtime_tested=False,
        entry_count=len(entries),catalog=str(CATALOG),catalog_sha256=r.sha256(CATALOG.read_bytes()),
        changed_byte_count=len(changed),original_menu_bytes_preserved=output[0x1C13D8:0x1C3E5C]==original[0x1C13D8:0x1C3E5C],
        regions=[dict(file_offset=hex(s),size=len(d),sha256=r.sha256(d)) for s,d in regions],
        output_eboot_sha256=r.sha256(bytes(output)),
        checks=['catalog source bytes, boundaries, controls and widths verified',
                'unknown pointers retain native setup; native text is unchanged',
                'native glyph queue retains its allocation and clearing behavior',
                'code/data allocations and loader relocation exclusions verified',
                'RR05 helpers and RR12 table dependencies verified'])
