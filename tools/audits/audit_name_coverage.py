#!/usr/bin/env python3
"""Inventory every item/spell name and report translation and consumer gaps.

Generated output is a development report. Editable English remains in the
existing catalogs. This is not the user's final playthrough audit.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
from collections import Counter,defaultdict
import json,re,struct
from pathlib import Path
import extract_item_help as extract
import patch_shop_item_names as names

ROOT=names.r.REPO_ROOT
GLYPHS=ROOT/'translated/ui/native_name_glyphs.json'
RESERVED_ITEMS={227,228,253,254,268,269,270,271,282,283,284,285,286,287}
CONSUMERS=[
 dict(name='shop names',section=4,implemented=True,elf=['0x80034','0x92DC4'],evidence='CPU all catalog names; user confirms visible consumable list'),
 dict(name='inventory/equipment names',section=4,implemented=True,elf=['0x30BE8','0x39610','0x48518','0x2EF38'],evidence='CPU all catalog names; user confirms Randall Knife/Jambiya and equipped Randall Knife'),
 dict(name='analysis skill page and popup',section=5,implemented=True,elf=['0x2E884','0x2E998','0x337C8','0x33844'],evidence='offline traced name loops; actual native HP/MP reader and final vertices CPU-tested; gameplay pending'),
 dict(name='battle/menu spell selection',section=5,implemented=True,elf=['0x30420','0x314F0','0x39E60','0x3E2D0'],evidence='208 names; complete lists, native costs/filtering and glyph vertices CPU-tested; gameplay pending'),
 dict(name='battle/menu item selection',section=4,implemented=True,elf=['0x30BE8','0x30D40','0x39610','0x39A90'],evidence='264 names in enabled and dimmed rows; quantities, scrolling and native fallback CPU-tested; gameplay pending'),
 dict(name='battle reward item names',section=4,implemented=True,elf=['0x31C50'],evidence='catalog lookup in the native four-drop loop; quantities and uncatalogued fallback CPU-tested; gameplay pending'),
 dict(name='dynamic item insertions',section=4,implemented=False,elf=['0x73CF4','0x73E8C'],evidence='dialogue item insertion readers, not selection-list consumers'),
]


def audit(original,eboot=None,candidate_regdata=None):
    entries=extract.extract(original)['entries']
    import patch_demon_analysis as analysis
    spell_catalog=analysis.load_catalog(analysis.r.DEFAULT_INPUT.read_bytes(),original)
    spells={e['index']:e for e in spell_catalog['spells']}
    spell_storage=None
    if eboot is not None and candidate_regdata is not None:
        section=analysis.archive.aligned_sections(original)[5][0]
        checks=[]
        for e in spells.values():
            index=e['index'];group=struct.unpack_from('<H',eboot,analysis.ROOT_FILE+2*(index>>3))[0]
            offset=struct.unpack_from('<H',eboot,analysis.m.names.TABLE_FILE+group+2*(index&7))[0]
            raw=analysis.m.encode(e['display'])
            checks.append(candidate_regdata[section+offset:section+offset+len(raw)]==raw)
        spell_storage=all(checks)
    catalog=names.load_entries(original);translated={e['index']:e for e in catalog}
    glyphs=json.loads(GLYPHS.read_text())['glyphs']
    if any(len(v)!=1 for v in glyphs.values()):raise ValueError('glyph mappings must identify one character')
    help_entries=json.loads((ROOT/'translated/regdata/item_help.json').read_text())['entries']
    helps={(e['section'],e['index']) for e in help_entries}
    unknown=defaultdict(list);rows=[]
    integrated=None
    if eboot is not None:
        storage,_=names.build_storage(catalog)
        code,stubs=names.build_code(catalog)
        integrated=eboot[names.CODE_FILE:names.CODE_FILE+len(code)]==code and all(eboot[s:s+len(raw)]==raw for s,raw in storage)
        for hook,stub in zip(names.HOOKS,stubs):
            integrated=integrated and eboot[hook+128:hook+132]==names.r.j(2,names.r.LOAD_BASE+stub).to_bytes(4,'little')
    for e in entries:
        section,index=e['section'],e['index'];translation=translated.get(index) if section==4 else spells.get(index)
        reserved=(index in RESERVED_ITEMS if section==4 else e['name'] in ('リザーブ','ブランク'))
        resolved=re.sub(r'<0x([A-F0-9]+)>',lambda m:glyphs.get(m[1],m[0]),e['name'])
        missing=re.findall(r'<0x([A-F0-9]+)>',resolved)
        for code in missing:unknown[code].append(f'{section}:{index}')
        if reserved and translation:raise ValueError(f'reserved name translated: {section}:{index}')
        state='reserved' if reserved else 'translated' if translation else 'unresolved-glyph' if missing else 'untranslated'
        rows.append(dict(section=section,index=index,jp=e['name'],resolved_jp=resolved,en=translation['en'] if translation else '',status=state,source_offset=e['name_offset'],source_hex=e['name_hex'],unresolved_glyphs=missing,help_translated=(section,index) in helps,help_native_undecided=e['jp'].strip()=='ミテイ',implemented_consumers=[c['name'] for c in CONSUMERS if c['section']==section and c['implemented'] and translation],candidate_name_storage_verified=(integrated if section==4 else spell_storage) if translation else None))
    demons=json.loads((ROOT/'translated/regdata/demon_names.json').read_text())['names']
    return dict(format='rr-name-coverage-v1',scope='All 287 item/equipment and 255 spell/skill records. Not an exhaustive list of other UI labels or proof of visual rendering.',source_sha256=extract.r.sha256(original),glyph_mapping_sha256=extract.r.sha256(GLYPHS.read_bytes()),name_catalog_sha256=extract.r.sha256(names.CATALOG.read_bytes()),counts={str(section):dict(Counter(e['status'] for e in rows if e['section']==section)) for section in (4,5)},consumers=CONSUMERS,unresolved_glyphs=dict(sorted(unknown.items())),demon_names=dict(total=len(demons),translated=sum(bool(e['en_name']) for e in demons),dynamic_ids=[e['id'] for e in demons if e['lookup']=='dynamic-buffer'],reserved_ids=[e['id'] for e in demons if not e['en_name'] and e['lookup']!='dynamic-buffer']),records=rows)


def write_report(report,directory):
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'name_coverage.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    lines=['# Item, equipment and spell name coverage','',report['scope'],'','Generated development report; final gameplay acceptance belongs to the user.','', '| Table | Translated | Missing English | Unresolved glyph | Reserved |','| --- | ---: | ---: | ---: | ---: |']
    for section,label in (('4','Items/equipment'),('5','Spells/skills')):
        c=report['counts'][section];lines.append(f"| {label} | {c.get('translated',0)} | {c.get('untranslated',0)} | {c.get('unresolved-glyph',0)} | {c.get('reserved',0)} |")
    lines+=['','## Consumers','']
    for c in CONSUMERS:lines.append(f"- {c['name']}: {'implemented for catalog entries' if c['implemented'] else 'open'}; {c['evidence']}.")
    lines+=['','## Remaining non-reserved names','','| Table:ID | Japanese / resolved source | Reason |','| --- | --- | --- |']
    for e in report['records']:
        if e['status'] in ('translated','reserved'):continue
        lines.append(f"| {e['section']}:{e['index']} | {e['resolved_jp']} | {e['status']} |")
    lines+=['','## Other retained gaps','','RR12 dynamic IDs 256–260; reserved IDs 305/313–319. COMP body, location labels, service/config families, fusion-symbol explanations and dynamic help are separate work. A translated help description does not establish translated name coverage.','','## Unresolved glyph references','']
    for code,refs in report['unresolved_glyphs'].items():lines.append(f"- `0x{code}`: {', '.join(refs)}")
    (directory/'name_coverage.md').write_text('\n'.join(lines)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--candidate',type=Path);args=p.parse_args()
    original=(ROOT/'game-data/regdata.bin').read_bytes();image=None;candidate_regdata=None
    if args.candidate:
        import build_iso as b
        image=b.read_extent(args.candidate,b.EBOOT_OFFSET,b.EBOOT_SIZE)
        candidate_regdata=b.read_extent(args.candidate,b.REGDATA_OFFSET,b.REGDATA_SIZE)
    result=audit(original,image,candidate_regdata);write_report(result,args.output_dir);print(json.dumps(result['counts'],indent=2))

if __name__=='__main__':main()
