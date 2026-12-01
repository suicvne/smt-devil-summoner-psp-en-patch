#!/usr/bin/env python3
"""Read-only dialogue pixel and storage audit using the measured Latin metrics."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import json
from pathlib import Path
import encode_english_eve as eve
import patch_dialogue_reroute as r
import patch_demon_name_reroute as names
import patch_eboot_fixed_messages as fixed


def audit(pixel_limit=320):
    # Player names can occupy eight native name-buffer slots. Use the widest
    # permitted Latin capital for a conservative user-editable-name bound.
    widest=max('ABCDEFGHIJKLMNOPQRSTUVWXYZ',key=lambda c:r.glyph_advance(eve.CHAR_TO_CODE[c]))
    demon=max((n['en_name'] or '??' for n in names.load_names()),
              key=lambda text:sum(r.glyph_advance(eve.CHAR_TO_CODE[c]) for c in text))
    insertions={0x8006:widest*8,0x8007:widest*8,0x8023:widest*8,
                0x8019:demon,0x801B:'Katsushika',0x801C:'Tokyo'}
    baseline=json.loads((r.REPO_ROOT/'artifacts/latin_spacing_audit.json').read_text())['glyphs']
    def old_advance(c):
        return baseline.get(c,{}).get('advance',4 if c in ".!,' :" and c!=' ' else 6 if c=='?' else 8)
    rows=[]
    def scan(path,entry,category):
        chars=[];dynamic=[];line=0
        def finish():
            nonlocal chars,dynamic,line
            text=''.join(chars)
            width=sum(r.glyph_advance(eve.CHAR_TO_CODE[c]) for c in chars)
            old=sum(old_advance(c) for c in chars)
            rows.append(dict(file=str(path),entry=entry.index,source_line=entry.start_line,
                logical_line=line,category=category,text=text,pixels=width,previous_pixels=old,
                pixel_limit=pixel_limit,pixel_overflow=max(0,width-pixel_limit),
                cells=len(chars),cell_limit=40,cell_overflow=max(0,len(chars)-40),
                dynamic_controls=list(dynamic)))
            chars=[];dynamic=[];line+=1
        for event in eve.tokenize(entry,path):
            if event.kind=='char':chars.append(str(event.value))
            elif int(event.value) in (0x8001,0x8002):finish()
            elif int(event.value) in insertions:
                chars.extend(insertions[int(event.value)])
                dynamic.append(eve.CONTROL_NAMES[int(event.value)])
        finish()
    for path in eve.catalog_paths(r.REPO_ROOT/'translated'):
        _,entries=eve.parse_source(path)
        for entry in entries:scan(path,entry,'dialogue')
    path=fixed.DEFAULT_INPUT
    for index,text in fixed.parse_translation_file(path).items():
        entry=eve.Entry(index,0,0,1,text,[1]*len(text.splitlines()))
        scan(path,entry,'fixed_message')
    violations=[row for row in rows if row['pixel_overflow'] or row['cell_overflow']]
    return dict(pixel_limit=pixel_limit,storage_cell_limit=40,
        pixel_limit_basis='320px conservative audit budget (40 legacy 8px advances); window-specific clipping requires PPSSPP.',
        insertion_bounds={eve.CONTROL_NAMES[k]:v for k,v in insertions.items()},
        summary={category:dict(rows=len(group),maximum_pixels=max(row['pixels'] for row in group),
            pixel_overflows=sum(row['pixel_overflow']>0 for row in group),
            static_pixel_overflows=sum(row['pixel_overflow']>0 and not row['dynamic_controls'] for row in group),
            new_pixel_overflows=sum(row['pixels']>pixel_limit>=row['previous_pixels'] for row in group),
            cell_overflows=sum(row['cell_overflow']>0 for row in group),maximum_cells=max(row['cells'] for row in group))
            for category in ('dialogue','fixed_message')
            for group in [[row for row in rows if row['category']==category]]},
        violations=violations,
        files=[dict(file=file,rows=len(group),maximum_pixels=max(row['pixels'] for row in group),
                    pixel_overflows=sum(row['pixel_overflow']>0 for row in group),
                    cell_overflows=sum(row['cell_overflow']>0 for row in group))
               for file in sorted({row['file'] for row in rows})
               for group in [[row for row in rows if row['file']==file]]])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--pixel-limit',type=int,default=320);args=parser.parse_args()
    result=audit(args.pixel_limit);args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result['summary'],indent=2))
