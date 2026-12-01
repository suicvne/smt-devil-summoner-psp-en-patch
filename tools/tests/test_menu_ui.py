#!/usr/bin/env python3
"""Run real relocated MIPS menu setup, queue, numeric formatting and replay.

Only the final GPU-facing draw calls are intercepted. This verifies execution
and draw arguments, not PPSSPP visuals. Requires Unicorn in the test Python.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import json
from text_width_checks import report_pixel_overflows
import struct
import tempfile
import unittest
from pathlib import Path
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN, UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_0, UC_MIPS_REG_PC

import patch_eboot_menu_region as p
import patch_general_options_reroute as options

BASE = 0x08804000
DATA_BASE = BASE + 0x17A5C0
QUEUE = DATA_BASE + 0x407490
MAG = DATA_BASE + 0x409890
STOP, STACK = 0x08802000, 0x08FF0000


def relocate(image):
    """Independent PSP REL loader model: types 2/4/5/6 used by this ELF.

Relocations name source and target PT_LOAD indexes. HI16 adds the signed
following LO16 before applying the target base and the rounding carry.
"""
    image = bytes(image); out = bytearray(image)
    phoff=struct.unpack_from('<I',image,28)[0]
    ph=[struct.unpack_from('<8I',image,phoff+i*32) for i in range(struct.unpack_from('<H',image,44)[0])]
    shoff=struct.unpack_from('<I',image,32)[0]
    for i in range(struct.unpack_from('<H',image,48)[0]):
        sh=struct.unpack_from('<10I',image,shoff+i*40)
        if sh[1]!=0x700000A0: continue
        rels=[struct.unpack_from('<II',image,j) for j in range(sh[4],sh[4]+sh[5],8)]
        for n,(off,info) in enumerate(rels):
            loc=ph[(info>>8)&255][1]+off
            word=struct.unpack_from('<I',image,loc)[0]
            kind=info&255; target=(info>>16)&255
            base=BASE+ph[target][2]
            if kind==2: value=(word+base)&0xFFFFFFFF
            elif kind==4: value=(word&0xFC000000)|((((word&0x03FFFFFF)<<2)+base)>>2 & 0x03FFFFFF)
            elif kind==5:
                low=None
                for lo,li in rels[n+1:]:
                    if li&255==6 and (li>>16)&255==target:
                        lw=struct.unpack_from('<I',image,ph[(li>>8)&255][1]+lo)[0]
                        low=struct.unpack('<h',struct.pack('<H',lw&65535))[0];break
                if low is None: raise AssertionError('HI16 without LO16')
                value=(word&0xFFFF0000)|(((((word&65535)<<16)+low+base+0x8000)>>16)&65535)
            elif kind==6: value=(word&0xFFFF0000)|((word+base)&65535)
            else: raise AssertionError(f'unhandled relocation {kind}')
            struct.pack_into('<I',out,loc,value)
    return bytes(out), ph


def machine(image):
    relocated,ph=relocate(image)
    uc=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32|UC_MODE_LITTLE_ENDIAN)
    uc.mem_map(0x08800000,0x800000)
    for h in ph:
        if h[0]==1:uc.mem_write(BASE+h[2],relocated[h[1]:h[1]+h[4]])
    # Native legacy decoding expects the font archive pointer populated.
    uc.mem_write(DATA_BASE+0x3F6DF0,struct.pack('<I',0x08E80000))
    return uc


def reg(uc,index,value=None):
    if value is None:return uc.reg_read(UC_MIPS_REG_0+index)
    uc.reg_write(UC_MIPS_REG_0+index,value)


def run(uc,elf,args=()):
    for i,value in enumerate(args):reg(uc,4+i,value)
    reg(uc,29,STACK);reg(uc,31,STOP)
    uc.emu_start(BASE+elf,STOP,count=250000)
    assert uc.reg_read(UC_MIPS_REG_PC)==STOP,hex(uc.reg_read(UC_MIPS_REG_PC))


def clear_queue(uc):
    row=bytearray(36);struct.pack_into('<I',row,16,0xFFFFFFFF)
    uc.mem_write(QUEUE,bytes(row)*256)


def queued(uc):
    rows=struct.iter_unpack('<9I',uc.mem_read(QUEUE,256*36))
    return [row for row in rows if row[4]!=0xFFFFFFFF]


CODES={c:i+1 for i,c in enumerate('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz')}
CODES.update({c:i+63 for i,c in enumerate('.!,?\':-">()/')})
CODES[' ']=96
# Independent reference derived from measured atlas bounds, not the MIPS
# helper or the configured advance/offset fields.
BOUNDS={int(code):m['ink_bbox'] for code,m in json.loads(p.r.METRICS_PATH.read_text())['glyphs'].items()}
def advance(char):
    box=BOUNDS[CODES[char]]
    return box[2]-box[0]+1 if box else 8


def ink_right(code,pen):
    box=BOUNDS[code]
    return pen+1+box[2]-box[0] if box else pen


def expected_draws(text,names,demon_id=1,mag=12345,x=80,y=30,step=15,layer=6,color=0xFFEEDDCC):
    demon=names[demon_id-1]['en_name'] if 1<=demon_id<=319 else ''
    text=text.replace('<DNAME>',demon or '??')
    out=[];start=x
    # Keep the native MAG insertion's 15-pixel digit spacing and atlas mode.
    for part in __import__('re').split('(<MAG>)',text):
        if part=='<MAG>':
            digits=str(mag)[-8:] if mag else ''  # native zero formatter emits no digits
            for c in digits:
                out.append((x,y,layer,1,CODES[c],color));x+=15
        else:
            for c in part:
                if c=='\n':x=start;y+=step;continue
                if c!=' ':out.append((x,y,layer,0x5252,CODES[c],color))
                x+=advance(c)
    return out


class MenuTests(unittest.TestCase):
    @classmethod
    @report_pixel_overflows()  # exercise known-overflow test-candidate catalogs
    def setUpClass(cls):
        cls.original=p.r.DEFAULT_INPUT.read_bytes()
        base,_,_=options.apply_patch(cls.original)
        regdata=p.names.names.read_regdata(p.names.names.DEFAULT_ISO)
        cls.base,_=p.names.apply_patch(base,cls.original,regdata)
        cls.patched,cls.report=p.apply_patch(cls.base,cls.original)
        cls.entries=p.load_entries(cls.original)
        cls.names=p.names.load_names()
        cls.uc=machine(cls.patched)

    def setup_case(self,entry,demon_id=1,mag=12345,step=15):
        uc=self.uc;clear_queue(uc)
        uc.mem_write(DATA_BASE+0x407080,struct.pack('<H',demon_id))
        uc.mem_write(MAG,struct.pack('<I',mag))
        saved={i:0x11000000+i for i in range(16,24)}
        for i,v in saved.items():reg(uc,i,v)
        run(uc,p.ENTRY_ELF,(p.vma(int(entry['source_offset'],16)),80,30,6,0xFFEEDDCC,step))
        for i,v in saved.items():self.assertEqual(reg(uc,i),v)
        self.assertEqual(reg(uc,29),STACK)
        rows=queued(uc)
        actual=[(a[0],a[1],a[2],a[3],a[6],a[7]) for a in rows]
        self.assertEqual(actual,expected_draws(entry['en'],self.names,demon_id,mag,step=step))
        return rows

    def test_every_translation_queues_expected_letters(self):
        for entry in self.entries:
            with self.subTest(offset=entry['source_offset']):self.setup_case(entry)

    def test_dynamic_name_ids_and_mag_boundaries(self):
        name_entry=next(e for e in self.entries if '<DNAME>' in e['en'])
        for demon_id in list(range(321))+[65535]:
            with self.subTest(demon_id=demon_id):self.setup_case(name_entry,demon_id=demon_id)
        for e in self.entries:
            if '<MAG>' in e['en']:
                for amount in (0,1,9,10,99999999):
                    with self.subTest(mag=amount):self.setup_case(e,mag=amount,step=21)

    def test_native_misses_null_and_queue_lifecycle(self):
        native=machine(self.original)
        for pointer in (0,p.vma(0x1C1680),p.vma(0x1C13DA)):
            results=[]
            for uc in (native,self.uc):
                clear_queue(uc)
                run(uc,p.ENTRY_ELF,(pointer,80,30,6,0xFFEEDDCC,15))
                results.append(bytes(uc.mem_read(QUEUE,256*36)))
            self.assertEqual(*results)
        entry=self.entries[0];self.setup_case(entry)
        run(self.uc,0x9EFD0)  # original menu clear keeps slots 0/1 reserved
        self.assertTrue(all(r[4]==0xFFFFFFFF for r in struct.iter_unpack('<9I',self.uc.mem_read(QUEUE+72,254*36))))
        # Full native queue: allocator returns -1; the translated loop still terminates.
        self.uc.mem_write(QUEUE,bytes(256*36))
        before=bytes(self.uc.mem_read(QUEUE,256*36))
        run(self.uc,p.ENTRY_ELF,(p.vma(0x1C13D8),80,30,6,0xFFEEDDCC,15))
        self.assertEqual(bytes(self.uc.mem_read(QUEUE,256*36)),before)

    def test_replay_preserves_native_modes_and_screen_arguments(self):
        uc=self.uc;entry=self.entries[0];rows=self.setup_case(entry)
        uc.mem_write(BASE+0xEC14C,struct.pack('<ff',72.0,24.0))
        calls=[]
        def hook(uc,address,size,data):
            if address==BASE+p.r.WIDTH_WRAPPER_ELF:
                calls.append(tuple(reg(uc,i) for i in range(4,9)))
                reg(uc,2,0);uc.reg_write(UC_MIPS_REG_PC,reg(uc,31))
        handle=uc.hook_add(UC_HOOK_CODE,hook)
        run(uc,0x9F300)
        uc.hook_del(handle)
        self.assertEqual(calls,[(r[0]-72,r[1]-24,r[2],r[6],r[7]) for r in rows])
        self.assertEqual(reg(uc,29),STACK)
        # Compare the displaced branch with its native destination for modes 0/1.
        for mode,destination in ((0,0x9F360),(1,0x9F3C0)):
            reg(uc,2,mode);reg(uc,29,STACK)
            uc.emu_start(BASE+p.REPLAY_HOOK_ELF,BASE+destination,count=100)
            self.assertEqual(uc.reg_read(UC_MIPS_REG_PC),BASE+destination)
            self.assertEqual(reg(uc,4),STACK)

    def test_relocated_native_dname_load_matches_rr12(self):
        """Do not validate an injected constant merely against itself."""
        uc=self.uc
        handler=bytes(uc.mem_read(BASE+0x73EB8,12))
        hi,_,lo=struct.unpack('<III',handler)
        native_address=((hi&65535)<<16)+struct.unpack('<h',struct.pack('<H',lo&65535))[0]
        self.assertEqual(native_address,0x08D7489C)
        self.assertEqual(p.names.DEMON_ID_VMA,native_address)
        # Execute native lui and lhu (the latter was a jal delay slot).
        uc.mem_write(STOP,struct.pack('<III',hi,lo,0))
        uc.mem_write(native_address,struct.pack('<H',123))
        uc.emu_start(STOP,STOP+8,count=10)
        self.assertEqual(reg(uc,4),123)
        # Menu's distinct ID is also relocated against segment 1.
        high=struct.unpack('<I',uc.mem_read(BASE+0x9F5D4,4))[0]
        low=struct.unpack('<I',uc.mem_read(BASE+0x9F604,4))[0]
        address=((high&65535)<<16)+struct.unpack('<h',struct.pack('<H',low&65535))[0]
        self.assertEqual(address,0x08D85640)
        self.assertEqual(p.NAME_ID_VMA,address)

    def test_native_chart_title_selection_and_measured_width(self):
        uc=self.uc;choices=0x08EA0000
        uc.mem_write(DATA_BASE+0x3F6E10,struct.pack('<I',choices))
        for index in range(4):
            clear_queue(uc);uc.mem_write(choices+0x1E30,struct.pack('<h',index))
            reg(uc,29,STACK);reg(uc,31,STOP)
            uc.emu_start(BASE+0x88418,BASE+0x88448,count=20000)
            self.assertEqual(uc.reg_read(UC_MIPS_REG_PC),BASE+0x88448)
            rows=queued(uc)
            entry=next(e for e in self.entries if int(e['source_offset'],16)==0x1C1C1C+32*index)
            want=expected_draws(entry['en'],self.names,x=82,y=31,layer=6,color=0xFFFFFFFF)
            self.assertEqual([(a[0],a[1],a[2],a[3],a[6],a[7]) for a in rows],want)
            # Native blue title box is x=76, width=116; retain 4px right inset.
            right=max(ink_right(row[6],row[0]) for row in rows)
            self.assertEqual(right-82, [107,108,104,105][index])
            # The first two retain known 1/2px right-inset overflow in this
            # diagnostic candidate; verify it explicitly instead of hiding it.
            self.assertEqual(max(0,right-188), [1,2,0,0][index])
            self.assertEqual(reg(uc,29),STACK)

    def test_catalog_and_patch_reject_unsafe_input(self):
        catalog=json.loads(p.CATALOG.read_text())
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'bad.json'
            for mutation in ('source','token','width','duplicate'):
                bad=json.loads(json.dumps(catalog))
                if mutation=='source':bad['entries'][0]['source_hex']='ff'*22
                elif mutation=='token':bad['entries'][0]['en']='<DNAME>'
                elif mutation=='width':bad['entries'][0]['en']='W'*100
                else:bad['entries'].append(bad['entries'][0])
                path.write_text(json.dumps(bad))
                with self.subTest(mutation=mutation),self.assertRaises(ValueError):p.load_entries(self.original,path)
        for offset in (p.CODE_FILE,p.MAP_FILE,p.ENTRY_ELF+128,p.names.TABLE_FILE):
            bad=bytearray(self.base);bad[offset]^=1
            with report_pixel_overflows(), self.subTest(offset=offset), self.assertRaises(ValueError):
                p.apply_patch(bytes(bad),self.original)
        self.assertEqual(self.patched[0x1C13D8:0x1C3E5C],self.original[0x1C13D8:0x1C3E5C])


if __name__=='__main__':unittest.main(verbosity=2)
