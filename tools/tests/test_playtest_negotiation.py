"""Exercise the reported choices through the real negotiation dispatcher."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'lib'))
import toolpath
import struct
import unittest
from unicorn import UC_HOOK_CODE
import test_menu_ui as t
import encode_english_eve as eve
import patch_dialogue_reroute as r


class PlaytestNegotiationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=r.DEFAULT_INPUT.read_bytes()
        cls.patched,_,_=t.options.apply_patch(cls.original)
        cls.path=r.REPO_ROOT/'translated/eve/loc_0012.json'
        _,cls.entries,cls.encoded,_=eve.encode_file(cls.path)

    def choices(self,indices):
        uc=t.machine(self.patched);t.clear_queue(uc)
        offsets=[];body=b''
        for blob in self.encoded:
            offsets.append(len(body)//2);body+=blob
        uc.mem_write(0x08E00000,struct.pack('>'+str(len(offsets))+'H',*offsets))
        uc.mem_write(0x08E10000,body)
        uc.mem_write(0x08E90000,struct.pack('>'+str(len(indices))+'H',*indices))
        for off,value in [(0x3F6CE4,0x08E00000),(0x3F6210,0x08E10000),
                          (0x3F6218,0x08E90000),(0x3F6A18,len(indices)),(0x3F6A14,0)]:
            uc.mem_write(t.DATA_BASE+off,struct.pack('<I',value))
        uc.mem_write(t.DATA_BASE+0x3F6A1C,b'\xff'*(8*21*4))
        uc.mem_write(t.BASE+0xEC14C,struct.pack('<ff',72.,24.))
        draws=[];native=[]
        def hook(uc,address,size,data):
            if address in (t.BASE+0xc84,t.BASE+0xcb8):
                t.reg(uc,2,0);uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
            elif address==t.BASE+r.WIDTH_WRAPPER_ELF:
                draws.append(tuple(t.reg(uc,i) for i in range(4,9)))
                uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
            elif address==t.BASE+0xab3ac:native.append(address)
        uc.hook_add(UC_HOOK_CODE,hook);t.run(uc,0xab4b0)
        return draws,native

    def test_fixed_identity_uses_english_without_saved_name(self):
        draws,native=self.choices([13,14,15,16])
        # Only 0x8015 remains a dynamic native choice. The fixed identity
        # must render through RR06 without reading any saved player name.
        self.assertEqual(len(native),1)
        codes=[row[3] for row in draws if row[0]>=184 and row[1]==180]
        expected=[eve.CHAR_TO_CODE[c] for c in 'Kyouji Kuzunoha' if c!=' ']
        self.assertEqual(codes,expected)
        right=[x+72+r.glyph_draw_offset(c)+16 for x,y,_,c,_ in draws if x>=184 and y==180]
        self.assertLessEqual(max(right),408)

    def test_reported_right_column_reply_fits(self):
        draws,native=self.choices([38,39,40])
        self.assertEqual(native,[])
        right=[row for row in draws if row[0]>=184 and row[1]==180]
        self.assertEqual([row[3] for row in right],[eve.CHAR_TO_CODE[c] for c in 'How so?' if c!=' '])
        self.assertLessEqual(max(x+72+r.glyph_draw_offset(c)+16 for x,_,_,c,_ in right),408)


class PartyPanelTests(unittest.TestCase):
    def test_native_hp_mp_symbols_and_zero_mp_placeholder(self):
        original=r.DEFAULT_INPUT.read_bytes()
        patched,_,_=t.options.apply_patch(original)
        for max_mp in (0,20):
            outputs=[]
            for image in (original,patched):
                uc=t.machine(image);calls=[]
                # Execute the exact compact-panel HP/MP drawing block.
                uc.mem_write(t.STACK+0x1520,struct.pack('<hh',100,200))
                uc.mem_write(t.STACK+0x1574,struct.pack('<4I',79,79,12,max_mp))
                uc.mem_write(t.STACK+0x15A8,struct.pack('<I',t.STOP))
                for reg,value in [(16,t.STACK),(17,t.STACK+0x1520),
                                  (20,0xFFFFFFFF),(29,t.STACK)]:t.reg(uc,reg,value)
                def hook(uc,address,size,data):
                    if address in (t.BASE+0xc7e0,t.BASE+0xcca4):
                        calls.append((address-t.BASE,tuple(t.reg(uc,i) for i in range(4,10))))
                        uc.reg_write(t.UC_MIPS_REG_PC,t.reg(uc,31))
                uc.hook_add(UC_HOOK_CODE,hook)
                uc.emu_start(t.BASE+0x2ad50,t.STOP,count=1000)
                self.assertEqual(uc.reg_read(t.UC_MIPS_REG_PC),t.STOP)
                outputs.append(calls)
            self.assertEqual(*outputs)
            symbols=[args for pc,args in outputs[0] if pc==0xc7e0]
            self.assertEqual([args[3] for args in symbols],[12,13,11,11,11] if max_mp==0 else [12,13])
            self.assertEqual([args[0] for args in symbols],[106,166,172,178,184] if max_mp==0 else [106,166])
            self.assertTrue(all(args[1]==214 for args in symbols))


if __name__=='__main__':unittest.main()
