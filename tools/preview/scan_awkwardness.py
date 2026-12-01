#!/usr/bin/env python3
"""Run the preview's awkwardness rules across dialogue banks with optional conservative mechanical cleanup."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import preview


def mechanical_cleanup(source, renderer):
    result = re.sub(r'\bartifical\b', 'artificial', source)
    result = re.sub(r"\b(He's still|She's still|He is still|She is still) unconsciousness\b",
                    r'\1 unconscious', result)
    # Preserve control tokens and avoid guessing the width of substitutions.
    parts = re.split(r'(<[^>]*>)', result)
    for part_index in range(0, len(parts), 2):
        rows = re.split(r'(\n+)', parts[part_index])
        index = 1
        while index < len(rows) - 1:
            left, separator, right = rows[index - 1:index + 2]
            joined = left.rstrip() + ' ' + right.lstrip()
            codes = [preview.eve.CHAR_TO_CODE.get(c) for c in joined]
            if (len(separator) <= 2 and left.strip() and right.strip()
                    and not re.search(r"[.!?:][\"']?\s*$", left)
                    and all(code is not None for code in codes)
                    and len(codes) <= renderer.max_columns
                    and sum(renderer.advance(code) for code in codes) <= 296):
                rows[index - 1:index + 2] = [joined]
            else:
                index += 2
        parts[part_index] = ''.join(rows)
    return ''.join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Save conservative reflow and clear typo corrections.')
    parser.add_argument('--translated', type=Path, default=preview.ROOT / 'translated')
    parser.add_argument('--report-dir', type=Path, default=preview.ROOT / 'artifacts' / 'awkwardness-review')
    args = parser.parse_args()
    # Analysis uses production glyph advances, not atlas pixels; no ISO is required.
    renderer = preview.DialogueRenderer(preview.Image.new('RGBA', (256, 256)))
    substitutions = {preview.eve.CONTROL_TOKENS[token]: value for token, value in
                     (('<FNAME>', 'RAIDOU'), ('<LNAME>', 'RAIDOU'), ('<NNAME>', 'RAIDOU'),
                      ('<DNAME>', 'Pixie'), ('<DISTRICT>', 'Katsushika'), ('<CITY>', 'Tokyo'))}
    options = dict(box_width=320, inset_x=12)
    expressive_words = set('ha heh ho keh hee gugge kuku la geh hmph ke pant sob hmm hyah ora dore bye okay yeah no oh'.split())
    findings, overflows, changes = [], [], []
    paths = preview.eve.catalog_paths(args.translated)
    if not paths:
        parser.error('No dialogue catalogs found.')
    total = 0
    for path in paths:
        _, entries = preview.eve.parse_source(path)
        total += len(entries)
        if args.apply:
            document = preview.eve.load_catalog(path)
            changed = False
            for entry in entries:
                before = entry.text
                after = mechanical_cleanup(before, renderer)
                if before == after:
                    continue
                original = renderer.scan_overflows([entry], substitutions, **options)
                candidate = renderer.scan_overflows([entry], substitutions, override_index=entry.index, override_text=after, **options)
                _, warnings = renderer.pages(after, substitutions)
                if (warnings or len(candidate) > len(original)
                        or re.findall(r'<[^>]*>', before) != re.findall(r'<[^>]*>', after)):
                    continue
                document['entries'][entry.index]['en'] = after
                changes.append(dict(file=path.name, entry=entry.index, before=before, after=after))
                changed = True
            if changed:
                preview.eve.save_catalog(path, document)
                _, entries = preview.eve.parse_source(path)
        context = {entry.index: entry.text for entry in entries}
        for finding in renderer.scan_awkwardness(entries, substitutions, **options):
            finding['file'] = path.name
            finding['priority'] = ('Review wording/punctuation' if any(word in finding['reason'] for word in
                                   ('Repeated', 'quotation', 'Two-dot', 'spelling', 'condition', 'Cannot scan')) else 'Review layout')
            if finding['reason'].startswith('Repeated adjacent') and (
                    finding['text'].split()[0].lower() in expressive_words
                    or finding['text'].lower() == 'raidou raidou'):
                finding['priority'] = 'Likely intentional repetition'
            finding['context'] = context[finding['entry']]
            findings.append(finding)
        for finding in renderer.scan_overflows(entries, substitutions, **options):
            overflows.append(dict(file=path.name, **finding))
    args.report_dir.mkdir(parents=True, exist_ok=True)
    manual = [f for f in findings if f['priority'] == 'Review wording/punctuation']
    expressive = [f for f in findings if f['priority'] == 'Likely intentional repetition']
    layout = [f for f in findings if f['priority'] == 'Review layout']
    summary = dict(changed_entries=len(changes), banks=len(paths), entries=total, wording_findings=len(manual), layout_findings=len(layout), likely_intentional=len(expressive), overflow_rows=len(overflows))
    if args.apply:
        (args.report_dir / 'edit-log.json').write_text(json.dumps(changes, indent=2, ensure_ascii=False) + '\n')
    (args.report_dir / 'results.json').write_text(json.dumps(dict(summary=summary, changes=changes, substitutions=substitutions, findings=findings, overflows=overflows), indent=2, ensure_ascii=False) + '\n')
    def report(items, title, filename):
        lines = [f'# {title}', '', f'{len(items)} findings. Entry numbers are zero-based, matching the preview. Box and row numbers are one-based.', '',
                 'Rule-based hints require human review. No broad semantic or translation-fidelity assessment was performed. This report describes the remaining findings after the run. See edit-log.json for edits from the last cleanup run, if present.', '',
                 'Name substitutions: RAIDOU / Pixie / Katsushika / Tokyo. Other name lengths can change wrapping.', '']
        grouped = {}
        for item in items:
            grouped.setdefault((item['file'], item['entry']), []).append(item)
        for (file, entry), group in grouped.items():
            source = (args.translated / 'eve' / file).resolve()
            lines.extend([f'## [{file}]({source}) — entry {entry:04d}', ''])
            for item in group:
                lines.append(f"- Box {item['box']}, row {item['row']}: {item['reason']}")
            lines.extend(['', '```text', group[0].get('context', '\n'.join(f['text'] for f in group)), '```', ''])
        (args.report_dir / filename).write_text('\n'.join(lines))
    report(manual, 'Manual wording and punctuation review', 'manual-review.md')
    report(expressive, 'Likely intentional repetitions', 'expressive-review.md')
    report(layout, 'Layout suggestions', 'layout-review.md')
    report(overflows, 'Hard display overflows', 'overflows.md')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
