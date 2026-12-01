#!/usr/bin/env python3
"""Audit final item/help coverage against original records and a baseline ISO."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import build_iso as build
import extract_item_help as extract
import patch_menu_help as help_patch
import patch_shop_item_names as names


def audit(candidate, baseline, build_report=None):
    original=extract.archive.read_regdata(build.BASE_ISO)
    source=extract.extract(original)['entries']
    actual=build.read_extent(candidate,build.REGDATA_OFFSET,build.REGDATA_SIZE)
    catalog=json.loads(help_patch.ITEM_CATALOG.read_text())
    translations={(e['section'],e['index']):e for e in catalog['entries']}
    shop={e['index']:e for e in names.load_entries(original)}
    rows=[]
    for e in source:
        key=e['section'],e['index'];translated=translations.get(key)
        reserved=e['name'] in ('リザーブ','ブランク') or e['name'].startswith('イベント')
        category='reserved' if reserved else 'source-undecided' if e['jp'].strip()=='ミテイ' else 'translated' if translated else 'untranslated'
        name_offset=int(e['name_offset'],16);off=int(e['source_offset'],16)
        assert actual[name_offset:name_offset+16]==bytes.fromhex(e['name_hex']),key
        if translated:
            assert not reserved,key
            assert actual[off:off+84]==help_patch.encoded_record(translated),key
        else:assert actual[off:off+84]==bytes.fromhex(e['source_hex']),key
        rows.append(dict(section=key[0],index=key[1],name=e['name'],help_status=category,shop_name_translated=key[0]==4 and key[1] in shop,inventory_equipment_name_translated=key[0]==4 and key[1] in shop,other_name_consumers='not-established',jp=e['jp']))
    old=baseline.read_bytes();new=candidate.read_bytes()
    assert len(old)==len(new)
    regions={}
    for name,off,size in [('eboot',build.EBOOT_OFFSET,build.EBOOT_SIZE),('regdata',build.REGDATA_OFFSET,build.REGDATA_SIZE),('eve',build.EVE_OFFSET,build.EVE_SIZE),('datapack',build.DATAPACK_OFFSET,build.DATAPACK_SIZE),('statusw',build.STATUSW_OFFSET,build.STATUSW_SIZE)]:
        regions[name]=sum(a!=b for a,b in zip(old[off:off+size],new[off:off+size]))
    assert sum(a!=b for a,b in zip(old,new))==sum(regions.values())
    sprite_changes=[]
    if any(regions[name] for name in ('eve','datapack','statusw')):
        if build_report is None:raise ValueError('archive changes require the candidate build report')
        report=json.loads(build_report.read_text())
        if report['output_iso_sha256']!=build.file_sha256(candidate):raise ValueError('build report does not match candidate')
        sprite_changes=report['sprites']['changed_assets']
        for name,archive,off,size in [('eve','eve_files',build.EVE_OFFSET,build.EVE_SIZE),('datapack','datapack',build.DATAPACK_OFFSET,build.DATAPACK_SIZE),('statusw','statusw',build.STATUSW_OFFSET,build.STATUSW_SIZE)]:
            allowed=set()
            for asset in sprite_changes:
                if asset['archive']!=archive:continue
                start=off+asset['offset'];end=start+asset['size']
                if not off<=start<end<=off+size:raise ValueError('sprite report outside archive')
                if build.sha256(old[start:end])!=asset['source_sha256'] or build.sha256(new[start:end])!=asset['output_sha256']:
                    raise ValueError('sprite section does not match baseline/build report')
                allowed.update(range(start,end))
            if any(old[i]!=new[i] and i not in allowed for i in range(off,off+size)):
                raise ValueError('archive change outside documented sprite sections')
    return dict(candidate=str(candidate),sha256=build.file_sha256(candidate),baseline=str(baseline),changed_bytes=regions,sprite_changes_verified=sprite_changes,counts=dict(Counter(r['help_status'] for r in rows)),native_names_preserved=True,untranslated_and_reserved_help_preserved=True,records=rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-report',type=Path);parser.add_argument('candidate',type=Path);parser.add_argument('--baseline',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=audit(args.candidate,args.baseline,args.build_report)
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='records'},indent=2))
