# Separate map confirmation and ITEM spacing — 2026-09-09

Candidate: `/private/tmp/test_rr_map_confirmation_results_20260909.iso`

SHA-256: `714ae1da5e9b09187321b37f8a1cc674be5624e319034ac9b349ef86f6cbbdf3`

## User evidence and correction to the earlier diagnosis

The 17:23:51 screenshot shows the Japanese confirmation on the overhead map;
the 17:24:29 screenshot shows the English confirmation in a first-person scene.
The user confirmed a fresh ISO boot and in-game save. The native map prompt is
a separate stored copy, exactly as the user said. Reading the already-translated
source did not identify this screen's source and did not contradict the report.

Earlier live PPSSPP debugger requests triggered repeated crashes reported by
the user. Those requests were stopped. **All work for this correction is offline;
do not resume live PPSSPP debugger access.** No emulator state, process or
settings were changed by this correction.

The prior screenshots also confirm the visible Auto Equip heading and help,
English equipped names and AA, plus the shown enemy COMP lines (“Ah! Coward!...”
and “Go away! Shoo!”). They confirm Life Stone/Bead placement and their active/
dimmed colors for counts 1/0. They do not prove every message, timing mode or
navigation flow. None overlapping the ITEM artwork was a real remaining defect.

## Two distinct sources and renderers

| Screen path | EBOOT file source | Encoding and consumer |
| --- | --- | --- |
| Working first-person prompt | `0x1908A4` | Native regdata-atlas glyph IDs; fixed grid via `0x2A39C -> 0x15BCC -> 0x155BC` |
| Previously untranslated overhead-map prompt | `0x178674` | Shift-JIS-index game codes, FFF2 terminator; stack copy then `0x9F7B0 -> 0x9F67C` |
| Map Yes / No | `0x178694` / `0x17869C` | Same separate encoding and stack-copy path |

The map bytes decode with the repository's `text_encoding.build_sjis_mapping`
to `＞誰かいる。話しかけますか？`, `ＹＥＳ`, and `ＮＯ`. The earlier native-atlas
byte search missed these differently encoded copies.

Native code beginning at ELF `0xA2A0C` copies 30 prompt bytes to stack+0x20,
eight Yes bytes to stack+0x40, and six No bytes to stack+0x50. Consequently, a
static source-pointer map alone would also miss the runtime stack pointers.
The four corrected JALs are `0xA2B58` (prompt), `0xA2B7C` and `0xA2C00` (Yes,
both selection branches), and `0xA2B98` (No, shared continuation).

`patch_map_confirmation.py` routes these exact calls to the existing English
menu queue renderer, with “Someone is here. Talk?”, “Yes”, and “No”. Original
source bytes and stack copies remain intact. Original coordinates, layer 9,
selection colors, input handling, clear behavior and native call delay slots
are preserved. The already-working grid prompt is untouched.

Stubs, three renderer records and short strings use guarded embedded-archive
alignment padding at file `0x108940..0x1089B2` (exclusive end), below debug strings at
`0x1089C4`. This does not overlap the prior COMP or auto-equip allocations.
Source hash/bytes, cave occupancy, executable segment, complete glyph spans,
expected hooks and native JAL relocations are checked. Exposing the existing
menu renderer's assembly labels does not change its generated instructions.

## Results caption spacing

None returns to its original logical x=81, with its first full glyph quad at
screen x=150. The preceding x=61 put that quad at x=130, overlapping ITEM.
Life Stone, Bead and the counts remain at their now-visually-confirmed positions.

Actual item-drop names retain the left column's x=61 but begin one row below
the ITEM caption (logical y=85 instead of 68). This keeps long native names
clear of both the caption and fixed reward labels. Four rows end at screen
bottom y=176, within the native panel's y=183 boundary. None is still shown
only for an empty drop list. Rewards, item IDs, numeric formatting and colors
remain unchanged. No artwork was edited or moved.

## Offline verification

- The new CPU test executes the actual map source copies and draw branches.
  Its baseline reproduces the native map glyph sequence; the correction queues
  English and replays it through the existing renderer.
- Both Yes/No selection states, selection toggling, confirm/cancel outcomes,
  source preservation, queue clear, and the working prompt are regression-checked.
- Results tests check complete glyph/digit vertices, reproduce the old overlap,
  verify corrected None clearance, and cover four nonempty drop rows, counts,
  active/dimmed colors and None visibility.
- 83 full regression tests and 58 final-ISO functional tests pass. Logs are
  saved with the evidence.
- All 21 prior pixel-width exceptions match exactly; no new exception.
- Full ISO comparison against the prior results/COMP/auto-equip candidate finds
  only 98 changed EBOOT bytes within these fixes. All regdata, EVE, datapack,
  fonts, statusw and other ISO bytes are identical.
- The eight edited statusw sheets (2/4/6/7/8/9/14/19) decode from the candidate
  to the current user PNG pixels exactly. Current dialogue source hashes match.
  User edits, sprite untracking and concurrent commits/staging were preserved.

Build command:

```sh
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py \
  --output /tmp/test_rr_map_confirmation_results_20260909.iso \
  --work-dir /tmp/rr_map_confirmation_results_20260909 \
  --report /tmp/rr_map_confirmation_results_20260909/verification.json \
  --pixel-overflow-baseline /tmp/rr_results_comp_autoequip_20260909/verification.json
```

Evidence: `/tmp/rr_map_confirmation_results_20260909/` and
`artifacts/tools/map_confirmation_results_20260909/`.

New in-game verification remains: the overhead-map prompt and both choices,
confirm/cancel behavior, and None/item-drop spacing during ordinary play.
No new PPSSPP acceptance is claimed. Prior broader translation gaps remain open.


### 2026-09-09 17:33:53 — Map confirmation visually accepted

The user reports “Looks good” and supplies an overhead-map screenshot showing
“Someone is here. Talk?” with readable Yes/No choices, white Yes and selected
yellow No. The text fits the existing panels with no visible clipping. This
confirms the corrected overhead-map prompt and this visible selection state.
Confirm/cancel outcomes and revised None/nonempty ITEM-drop spacing remain
unverified in gameplay; existing offline tests still pass. No code, sprite,
ISO, emulator state or settings changed for this feedback update.
