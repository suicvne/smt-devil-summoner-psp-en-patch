#!/usr/bin/env python3
"""Extract source-only item/spell names and help; never generate translations."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import json
import struct
from pathlib import Path
import extract_demon_names as archive
import patch_dialogue_reroute as r


def extract(source):
    if r.sha256(source)!='d9916886ea6bffe13e1eeeaf3558d5602f8b2b2a9f1987acc45a766511cc0bd2':raise ValueError('unexpected original regdata')
    sections=archive.aligned_sections(source);chars=archive.character_table(source)
    def decode(raw):
        text=''
        for code in struct.unpack('>'+str(len(raw)//2)+'H',raw):
            if code==0x8000:break
            text+='\n' if code==0x8001 else chars[code] if code<len(chars) else f'<0x{code:04X}>'
        return text.rstrip(" \u3000")
    entries=[]
    for section in (4,5):
        start,raw=sections[section]
        if len(raw)%104:raise ValueError('unexpected record stride')
        for index in range(len(raw)//104):
            record=raw[index*104:(index+1)*104];off=start+104*index
            entries.append(dict(section=section,index=index+1,name_offset=hex(off+4),name_hex=record[4:20].hex(),name=decode(record[4:20]),source_offset=hex(off+20),source_hex=record[20:].hex(),jp=decode(record[20:])))
    return dict(regdata_sha256=r.sha256(source),notes='Native help modes 2 (items) and 1 (spells) use one-based IDs. Unmapped glyphs retain numeric tokens. Names are eight native cells and remain untranslated by the help patch.',entries=entries)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=extract(archive.read_regdata(archive.DEFAULT_ISO))
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(f"Extracted {len(result['entries'])} source records to {args.output}")
