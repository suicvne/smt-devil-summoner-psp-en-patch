#!/usr/bin/env python3
"""Measure the patched type-11 atlas and audit individual metrics (no kerning)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import json
import tempfile
from pathlib import Path
import inject_type11_glyphs as font
import patch_dialogue_reroute as r
import encode_english_eve as eve
from build_iso import BASE_ISO,DATAPACK_OFFSET,DATAPACK_SIZE,read_extent

PHRASES=('Formation','Form','Buy items','Start Button','2-Demon Fusion','Normal',
         'Illi WMW iii lll', 'Repel Magic', 'L Button', 'MG UM WO HU',
         '.,!?\':-">()/')


def atlas(iso):
    datapack=read_extent(iso,DATAPACK_OFFSET,DATAPACK_SIZE)
    with tempfile.TemporaryDirectory(prefix='rr_font_audit_') as tmp:
        root=Path(tmp);src=root/'datapack.bin';src.write_bytes(datapack)
        font.archive.extract(src,root/'sections')
        section=(root/'sections/section_0009.mig').read_bytes()
    return datapack,section,font.mig.decode(section)


def measure(tex):
    glyphs={};masks={}
    for char,code in eve.CHAR_TO_CODE.items():
        u=(code%16)*16;v=(code//16)*16
        pixels=set() if char==' ' else {(x,y) for y in range(16) for x in range(16)
            if tex['palette'][tex['indices'][(v+y)*tex['stride']+u+x]][3]>=32}
        masks[char]=pixels
        box=[min(x for x,y in pixels),min(y for x,y in pixels),max(x for x,y in pixels)+1,max(y for x,y in pixels)+1] if pixels else None
        glyphs[char]=dict(code=code,advance=r.glyph_advance(code),
                          draw_offset_x=r.glyph_draw_offset(code),ink_bbox=box)
    return glyphs,masks


def pair_result(left,right,glyphs,masks):
    lm,rm=glyphs[left],glyphs[right]
    shift=lm['advance']+rm['draw_offset_x']-lm['draw_offset_x']
    overlap=masks[left]&{(x+shift,y) for x,y in masks[right]}
    gap=rm['ink_bbox'][0]+shift-lm['ink_bbox'][2]
    return dict(pair=left+right,bbox_gap=gap,overlapping_ink_pixels=len(overlap))


def preview(tex,glyphs,path):
    """Render measured source pixels, without modifying the atlas artwork."""
    from PIL import Image,ImageDraw
    baseline=json.loads((r.REPO_ROOT/'artifacts/latin_spacing_audit.json').read_text())['glyphs']
    canvas=Image.new('RGBA',(560,len(PHRASES)*50+30),(20,26,35,255));draw=ImageDraw.Draw(canvas)
    draw.text((8,8),'Previous advances / Measured bearings + advances',fill='white')
    for row,text in enumerate(PHRASES):
        y=30+row*50
        for line,new in enumerate((False,True)):
            pen=16
            for char in text:
                m=glyphs[char];code=m['code']
                if char!=' ':
                    u=code%16*16;v=code//16*16
                    cell=Image.new('RGBA',(16,16));cell.putdata([tuple(tex['palette'][tex['indices'][(v+yy)*tex['stride']+u+xx]]) for yy in range(16) for xx in range(16)])
                    canvas.alpha_composite(cell,(pen+(m['draw_offset_x'] if new else 0),y+line*20))
                old=baseline.get(char,{}).get('advance',4 if char in ".!,' :" else 6 if char=='?' else 8)
                pen+=m['advance'] if new else old
    path.parent.mkdir(parents=True,exist_ok=True)
    canvas.convert('RGB').resize((1120,canvas.height*2),Image.Resampling.NEAREST).save(path)


def audit(iso,preview_path=None):
    datapack,section,tex=atlas(iso);glyphs,masks=measure(tex)
    mismatches=[char for char,m in glyphs.items() if m['ink_bbox']!=r.GLYPH_METRICS[m['code']]['ink_bbox']]
    pairs=[pair_result(l,rr,glyphs,masks) for l in glyphs for rr in glyphs if masks[l] and masks[rr]]
    phrases=[]
    for text in PHRASES:
        phrases.append(dict(text=text,cursor_advance=sum(glyphs[c]['advance'] for c in text),
            pairs=[pair_result(l,rr,glyphs,masks) for l,rr in zip(text,text[1:]) if masks[l] and masks[rr]]))
    if preview_path:preview(tex,glyphs,preview_path)
    return dict(iso=str(iso),datapack_sha256=r.sha256(datapack),section9_sha256=r.sha256(section),
        measured_atlas_matches=r.sha256(section)==r.METRICS_SOURCE['section9_sha256'],
        metric_bbox_mismatches=mismatches,alpha_threshold=32,glyphs=glyphs,phrases=phrases,
        all_pairs=dict(count=len(pairs),colliding_pairs=sum(p['overlapping_ink_pixels']>0 for p in pairs),
                       minimum_gap=min(p['bbox_gap'] for p in pairs),maximum_gap=max(p['bbox_gap'] for p in pairs)),
        interpretation='Offsets move full 16x16 cells. Source-pixel audit at alpha >=32; GPU filtering and runtime clipping require visual checks.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iso',type=Path,default=BASE_ISO)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--preview',type=Path)
    args=parser.parse_args();result=audit(args.iso,args.preview)
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(output=str(args.output),Formation=result['phrases'][0],all_pairs=result['all_pairs'])))
    if not result['measured_atlas_matches'] or result['metric_bbox_mismatches'] or result['all_pairs']['colliding_pairs']:
        raise SystemExit('atlas/metric audit failed (use a patched candidate ISO)')
