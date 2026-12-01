#!/usr/bin/env python3
"""Rewrap overflowing dialogue without changing words or dialogue controls."""
import argparse
import json
import re
from pathlib import Path

import preview


def rewrap(source, renderer, substitutions):
    # Keep every control and all surrounding syntax intact. Name tokens remain
    # in prose and are measured with the same substitutions as the preview.
    blocks = re.split(r'((?:\s*<(?:PAUSE|CLEAR|DPAUSE|END)>\s*)+)', source)
    for index in range(0, len(blocks), 2):
        block = blocks[index]
        if not block.strip():
            continue
        words = block.split()
        rows, current = [], ''
        for word in words:
            candidate = (current + ' ' + word).strip()
            pages, warnings = renderer.pages(candidate, substitutions)
            if warnings or len(pages) != 1 or len(pages[0]) != 1:
                return source
            row = pages[0][0]
            fits = len(row) <= 40 and sum(renderer.advance(code) for code in row) <= 296
            if not fits:
                if not current:
                    return source
                rows.append(current)
                current = word
            else:
                current = candidate
        if current:
            rows.append(current)
        blocks[index] = '\n'.join(rows)
    return ''.join(blocks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    renderer = preview.DialogueRenderer(preview.Image.new('RGBA', (256, 256)))
    substitutions = {preview.eve.CONTROL_TOKENS[token]: value for token, value in
                     (('<FNAME>', 'RAIDOU'), ('<LNAME>', 'RAIDOU'), ('<NNAME>', 'RAIDOU'),
                      ('<DNAME>', 'Pixie'), ('<DISTRICT>', 'Katsushika'), ('<CITY>', 'Tokyo'))}
    wide = dict(substitutions)
    for token in ('<FNAME>', '<LNAME>', '<NNAME>'):
        wide[preview.eve.CONTROL_TOKENS[token]] = 'WWWWWWWW'
    options = dict(box_width=320, inset_x=12)
    edits, remaining = [], []
    before_count = after_count = 0
    for path in preview.eve.catalog_paths(preview.ROOT / 'translated'):
        document = preview.eve.load_catalog(path)
        _, entries = preview.eve.parse_source(path)
        dirty = False
        for entry in entries:
            original = renderer.scan_overflows([entry], substitutions, **options)
            before_count += len(original)
            if not original:
                continue
            # Unknown/raw controls may have display semantics beyond the preview.
            known = set(preview.eve.CONTROL_TOKENS)
            unsupported = any(token not in known for token in re.findall(r'<[^>]*>', entry.text))
            after = entry.text if unsupported else rewrap(entry.text, renderer, wide)
            candidate = renderer.scan_overflows([entry], substitutions, override_index=entry.index, override_text=after, **options)
            stress = renderer.scan_overflows([entry], wide, override_index=entry.index, override_text=after, **options)
            _, warnings = renderer.pages(after, substitutions)
            controls_ok = re.findall(r'<[^>]*>',entry.text) == re.findall(r'<[^>]*>',after)
            words_ok = entry.text.split() == after.split()
            if after != entry.text and not candidate and not stress and not warnings and controls_ok and words_ok:
                edits.append(dict(file=path.name, entry=entry.index, before=entry.text, after=after))
                if args.apply:
                    document['entries'][entry.index]['en'] = after
                    dirty = True
            else:
                after_count += len(original)
                remaining.append(dict(file=path.name, entry=entry.index, text=entry.text,
                                      jp=document['entries'][entry.index]['jp'],
                                      reason='Contains controls needing manual inspection.' if unsupported else 'Needs shortening, deliberate page breaks, or manual layout; word-preserving reflow did not fit.',
                                      overflows=original))
        if dirty:
            preview.eve.save_catalog(path, document)
    directory = preview.ROOT / 'artifacts' / 'overflow-review'
    directory.mkdir(parents=True, exist_ok=True)
    summary = dict(applied=args.apply, changed_entries=len(edits), overflow_rows_before=before_count,
                   overflow_rows_after=after_count, manual_entries=len(remaining))
    (directory/'results.json').write_text(json.dumps(dict(summary=summary, edits=edits, remaining=remaining), ensure_ascii=False, indent=2)+'\n')
    lines = ['# Overflow entries requiring manual review', '',
             'Entries are zero-based. These entries were left unchanged: fitting them needs wording or paging decisions. Japanese source is included for review.', '']
    for item in remaining:
        path = preview.ROOT/'translated'/'eve'/item['file']
        lines.extend([f"## [{item['file']}]({path}) — entry {item['entry']:04d}", '', item['reason'], '', '```text',item['text'],'```', '', 'Japanese:', '',item['jp'], ''])
    (directory/'manual-review.md').write_text('\n'.join(lines))
    print(json.dumps(summary,indent=2))


if __name__ == '__main__':
    main()
