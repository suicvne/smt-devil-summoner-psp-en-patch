# Editorial and overflow pass — 2026-09-10

Compared with HEAD 181bf2c, including the user's latest shortening and punctuation edits. Entries below are zero-based.

## Results

- 250 edited entries across 19 banks: 143 layout-only and 107 wording/spacing edits.
- Overflow rows: 349 → 127. All 78 remaining overflow entries contain raw controls; their runtime display effects or substitutions are not fully measured by the preview.
- Wording flags: 79 → 64. Layout hints: 779 → 583. These are advisory counts, not a count of confirmed defects.
- Japanese, entry counts, metadata, and the exact sequence of all angle-bracket controls are unchanged. No new pages or pauses were inserted.
- loc_0000 is untouched. loc_0001 changes only one ellipsis; loc_0002 has one wording/punctuation correction and one word-preserving overflow rewrap.

## Validation

- All 10,204 entries encode and decode with identical semantic events; all 21 banks fit their allocated capacities.
- Every edited entry has no parser warning and fits three rows, 40 cells per row, and the 296-pixel text area with eight-W player-name substitutions. Demon, district, and city samples remain Pixie, Katsushika, and Tokyo.
- Existing preview regression suite: 21 tests passed.
- No ISO was built or run, and no in-game visual check was performed. Raw substitutions are not certified by these static checks.

## Review decisions

- Retain laughter, stuttering, timed dots, sleep sounds, repeated combat inputs, and repeated sample names. The scanner flags these because it flattens timing and substitutions.
- loc_0003:0100: the adjacent "is is" is grammatical ("what that something is / is the story's greatest mystery"). Retained.
- loc_0003:0197 and loc_0012:0209: punctuation closes actual quotations; retained.
- "Ding ding", distressed repetitions, and directional/button sequences are deliberate; retained.
- Remaining short-line/empty-row hints are advisory. Many span timing controls or raw controls, and the reference-bank layouts were kept. They were not mechanically flattened merely to reduce the count.

## Deferred wording and runtime cases

| Bank / entry | Reason for review |
| --- | --- |
| loc_0004:0055 | Quoted raw item insertion; check the rendered item message. |
| loc_0005:0504 | Broken wording around a recruitment message with raw race/name insertions; review together with its runtime display. |
| loc_0006:0170 | Raw styling/insertion controls and untranslated "tantei"; check the complete line in context. |
| loc_0006:0286 | "petty" should refer to a pet; raw styling controls surround the word. Check the full rendered exchange. |
| loc_0009:0441 | Repeated generic "As for me" replaced meaningful Japanese around raw race/name fields; needs a complete contextual repair. |
| loc_0012:0209–0212 | The alternative answer to one-plus-one is the kanji 田. The question and clear correct-answer reactions are repaired; the kanji-pun answer at 0211 still needs an English adaptation that matches the actual choices. |
| loc_0012:0217–0219 | "Are you" / ayu (fish) pun needs a coordinated English question, choices, and both outcomes. Left together for review. |

The 78 unresolved overflow entries, with full English and Japanese, are listed in [overflow manual review](../overflow-review/manual-review.md). Several contain broader pre-existing mistranslations or omitted phrases; fitting invisible raw controls in the preview would not establish that the dialogue is correct in game.

## Files

- [Exact edit log](edit-log.json)
- [Validation details](validation.json)
- [Latest scanner results](../awkwardness-review/results.json)
- [Remaining wording flags](../awkwardness-review/manual-review.md)
- [Remaining layout hints](../awkwardness-review/layout-review.md)
