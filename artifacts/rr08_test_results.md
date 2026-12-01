# RR08 — Full Test ISO Build and Verify

Date: 2026-06-18  
Status: static build pass; PPSSPP boot pass; runtime dialogue validation failed

## Result

The deterministic RR08 builder assembled `/tmp/test_rr08.iso` from the
confirmed JP base ISO and verified the three injected extents byte-for-byte.
All bytes outside the EBOOT, `eve_files.bin`, and `datapack.bin` extents remain
identical to the base ISO.

Tool: [`build_rr08_test_iso.py`](../tools/build_rr08_test_iso.py)  
Machine-readable report: [`verification.json`](tools/rr08_iso_build/verification.json)

```text
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py
```

| File | Size | SHA-256 |
|---|---:|---|
| Base JP ISO | 409,468,928 | `48e53b79dffc0ae4ed10a94328f6447278c1669d7acaa130f7b287fae86b6c9c` |
| `/tmp/test_rr08.iso` | 409,468,928 | `277f75e66795981f5855c7c2110317efa19d854466f414068090b4f5699c25a2` |
| RR05+RR06 EBOOT | 2,404,944 | `c815d1cf6c5474434567ed78b43d85a0ac4d9993d524ff88882a64ac9dce1a0e` |
| RR08 EVE archive | 2,830,640 | `120c66d79d8dcdc44e9561e551e688e245262c8ef975dea26e3beb35a02adf31` |
| RR04 datapack | 914,544 | `7927c71240987ffbeb47721c1341301861a94eb37600c5ad9bdd177e75aa2918` |

All 21 translation files were encoded: 10,204 entries and 501,204 bytes of
packed location payloads. Each location fit its fixed block. RR04 independently
reproduced its 499-pixel atlas delta, and RR05+RR06 independently reproduced
their combined static verification.

## EVE source policy

RR08 patches the EVE extent extracted directly from the base ISO at LBN
`0x5B50`, not `JPtoEN/extracted/tmp/eve_files.bin`. The latter differs from the
base ISO extent at 9,087 bytes between EVE offsets `0x5A17C` and `0x5C77B` and
therefore contains pre-existing changes outside RR08's translation writes.
Starting from the base extent avoids importing those unrelated changes. The
RR07 encoder and the same 21 validated translation sources are used unchanged.

claim: the base ISO EVE extent differs from the RR07 fixture.  
evidence: complete byte comparison; 9,087 differing offsets.  
source file: base ISO LBN `0x5B50` and `JPtoEN/extracted/tmp/eve_files.bin`.  
offset or address: EVE `0x5A17C..0x5C77B`.  
confidence: tool-derived.  
next verification: none required for build isolation.

## EBOOT format warning

The base ISO EBOOT extent begins with `7E 50 53 50` (`~PSP`), while the
packet-specified RR05+RR06 input/output begins with `7F 45 4C 46` (ELF). The
builder follows RR08's explicit raw extent replacement instruction, but static
verification cannot establish that this decrypted ELF replacement boots in
PPSSPP. This is the first required runtime observation.

claim: RR08 changes the executable container at ISO offset `0x28000`.  
evidence: four-byte magic comparison before and after injection.  
source file: base ISO and `/tmp/rr08_build/eboot_rr0506.bin`.  
offset or address: ISO `0x28000`.  
confidence: tool-derived container comparison plus human-observed PPSSPP boot.
next verification: boot risk confirmed for PPSSPP; broader compatibility remains untested.

## Runtime test matrix

The supplied human PPSSPP test confirms that `/tmp/test_rr08.iso` boots. This
is runtime evidence that PPSSPP starts the injected ELF despite the base ISO's
`~PSP` container and the static warning above; it does not establish general
hardware or emulator compatibility.

| Category | Status | Font and positioning | Garbled/missing characters | Crash state | Evidence |
|---|---|---|---|---|---|
| Main NPC dialogue | fail | Intended font cannot be validated because the text is corrupted; dialogue remains in the main bottom box | Heavily garbled/unreadable glyphs | No category crash was reported; not independently established | [`rr08_main_npc_dialogue_garbled.png`](tools/screenshots/rr08_main_npc_dialogue_garbled.png) |
| Battle dialogue | fail | Visible text is rendered in the upper-left corner instead of the intended dialogue position; the visible Latin glyphs are readable, but the screenshot does not independently identify the font implementation | No garbling is visible in the captured text; missing characters were not established | No category crash was reported; not independently established | [`rr08_battle_dialogue_corner.png`](tools/screenshots/rr08_battle_dialogue_corner.png) |
| Demon negotiation speech | fail | No speech text appeared, so font and position could not be evaluated | Entire speech text is absent | No category crash was reported; not independently established | No speech frame was available to capture; the negotiation-state screenshot is included with the choices evidence below |
| Demon negotiation choices | fail | Choices appear, but character advance/spacing is visibly excessive and the rendering is incorrect; selection color works on the items that appear | The screenshot does not establish which specific glyphs, if any, are missing | No category crash was reported; not independently established | [`rr08_demon_negotiation_choices.png`](tools/screenshots/rr08_demon_negotiation_choices.png) |

The runtime validation therefore fails RR08: boot succeeds, but none of the
four required dialogue categories passes. The screenshots record only the
frames supplied by the human tester; no unobserved runtime behavior is claimed.

## Suspected control-code failure

The human tester additionally observed that text associated with control codes
appears to disappear completely. This is consistent with the absent demon
negotiation speech and may also contribute to the other dialogue failures, but
the present runtime evidence does not identify a specific control code or prove
that control-code handling is the cause.

At the initial living-room prompt, `What will you do` did render, but far to
the right and below its intended position. Before the choices appeared, all of
that prompt text was cleared; the subsequent choices then rendered garbled.
This establishes that at least some pre-choice text reaches the renderer. It
does not establish whether clearing the prompt is itself incorrect, because the
expected lifetime of that prompt has not yet been compared against the JP
baseline. The sequence does show that misplaced prompt rendering and garbled
choice rendering are separate observable failure states.

claim: control-code handling may suppress complete text runs at runtime.
evidence: human observation that affected text disappears rather than rendering.
source file: not isolated.
offset or address: not isolated.
confidence: suspected; runtime correlation only. The living-room prompt proves
that control-bearing sequences do not universally suppress all text.
next verification: compare the living-room sequence against the JP baseline,
then reduce a failing dialogue entry to controlled variants with and without
each embedded control code and compare PPSSPP rendering.

## Status and next work

RR08 remains open as a failed runtime-validation build. The next implementation
cycle must address the NPC glyph corruption, battle-dialogue coordinates,
missing negotiation speech, and negotiation-choice rendering/advance before
rebuilding and repeating this matrix. Control-code isolation should precede
font debugging where an entire text run is absent.

## Separate diagnostic profiles prepared

Ten fixed-width profiles now isolate plain `AB`, odd `A`, newline, pause,
clear, end, and the four name-insertion controls. Each profile replaces all six
exact prompt targets with a 20-byte entry and uses repeated end terminators as
unreachable padding. Static readback, deterministic rebuild hashes, width, and
full-ISO difference scope pass for every profile. No new PPSSPP test was
performed. Exact sequences and expected cave words are in
[`rr08_runtime_diagnostics.md`](rr08_runtime_diagnostics.md); the new static-only
report is
[`static_verification.json`](tools/rr08_diagnostic_iso/static_verification.json).

An initial test thought to exercise the fixture was later shown to hit a
different identical prompt than the single entry patched by the first build:
RR05 cave hits contained `0x5722` (`>W`) and `0x2D26` (`ha`), while the
fixture begins `0x0C0D` (`AB`). The trace confirms the intended packed
high-byte/low-byte order at RR05 for those full-corpus words. The builder now
patches every exact match.

The corrected fixture subsequently reached RR05 and visibly rendered its first
packed word as `AB`. This is a runtime pass for plain two-character extraction
and drawing in that scene. The prompt disappeared during subsequent debugger
progression. After many `Next` actions, the separate option entries appeared
with the same corruption as before. Since the prompt fixture combines odd `A`,
newline, pause, clear, and name controls, no individual control is identified
as the cause. The option entries were not replaced by this fixture.
