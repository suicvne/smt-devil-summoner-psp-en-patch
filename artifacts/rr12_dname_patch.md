# RR12 — Demon names: static lookup resolved, runtime candidate

Date: 2026-09-08. Runtime rendering has **not** been confirmed.

**Correction from the menu integration:** the initial candidate omitted the
data-segment relocation base in its ID address. The corrected combined ISO
is `/private/tmp/test_rr_menu_ui.iso`; see `menu_ui_integration.md`. Historical
ISO hashes below describe the earlier candidate and are superseded.

## The missing setter

The static search was looking for a direct store to one global. The writer
is a loop at ELF `0x14B98..0x14BC0`, inside the loader at `0x14AFC`:

1. The loader opens `regdata.bin` (filename at ELF `0xEC674`).
2. `s4 = 0x2F853C`, `s1 = s4`, and `s0 = 0`.
3. It calls archive accessor `0x2220` with section index `s0`.
4. At `0x14BB8`, `sw v0,0(s1)` stores the section pointer.
5. It advances `s1` by four and repeats for indices 0 through 30.

Thus `0x2F8554 = 0x2F853C + 6*4` points to **regdata section 6**.
The related `0x2F8574` is section 14 of the same archive. These are not
untraceable EVE-script-only pointer writes. Earlier EVE-global naming and
the associated "runtime unavoidable" conclusion were misleading.

The original ELF's `.text` ends at `0xD19A4`; the 2.4 MB file also contains
data and relocation records. A larger blind instruction sweep was not needed.

## Original DNAME lookup

The setup case at ELF `0x73EB8` loads the unsigned halfword at data-segment
relative offset `0x3F62DC`, then calls `0x74360`. No demon-struct field guess is needed.

```text
BSS = 0x08804000 + 0x17A5C0  # module base + PT_LOAD 1 ELF base
id = u16[BSS + 0x3F62DC]
if 0x100 <= id <= 0x104:
    name = BSS + 0x3F6D2C       # all five IDs share this dynamic buffer
else:
    name = regdata_section_6 + (id - 1) * 8
```

The table has **319 slots**, each containing up to eight single-byte glyph
indices. These are not SJIS uint16 strings. Section 29 supplies the game's
UTF-8 character table, allowing exact Japanese extraction without OCR.

The native archive accessor aligns both the header and every section size
up to 16 bytes. Omitting alignment locates the wrong data. For the verified
JP ISO (`48e53b79…`), regdata is at LBN `0xC900`, size `0x3CB10`; section 6
starts at regdata offset `0x1D610`, size `0x9F8`.

| Name | Decimal ID | Hex ID |
| --- | ---: | --- |
| Jack Frost | 120 | `0x78` |
| Kijimunaa | 121 | `0x79` |
| Pixie | 122 | `0x7A` |
| Kabuso | 137 | `0x89` |
| Knocker | 149 | `0x95` |
| Poltergeist | 250 | `0xFA` |
| Slime | 255 | `0xFF` |

All 21 current `loc_*_EN.txt` files contain **38 literal `<DNAME>` tags in
total**, in loc 0/1/2 (1/31/6), rather than 38 plus further later-file tags.

## Candidate patch

`tools/patch_demon_name_reroute.py` runs after the existing dialogue,
negotiation, general-option, and fixed-message patch layers. The existing
RR16/17 edits to the player/place handler are preserved.

Only three ranges change relative to that preceding build:

| Purpose | File offset | Size |
| --- | --- | --- |
| DNAME setup jump-table slot | `0x10C3EC` | 4 bytes |
| RR12 executable handler | `0x140000` | 176 bytes |
| 320 × 32-byte English slots, including fallback slot 0 | `0x16F400` | `0x2800` |

The hook retains the original slot's R_MIPS_32 relocation. Handler address
is stored as an ELF offset; the loader adds the module base. All injected
pointer constants use the established load base `0x08804000`.

The handler reads the native current row (`ctx+0x20`), appends type-11 glyphs
tagged with `0x100` to that row's replay cells, and updates its column count.
It preserves the stack and saved registers and returns through the original
setup teardown at ELF `0x73E28`. It never arms the legacy JP-name path.

Row indices outside 0..11 skip injection, preserving RR17's leak guard.
Columns outside 0..39 cannot receive writes; names stop at the row boundary.
Unknown IDs and unmapped slots render `??`. English strings have a separate
31-byte read limit, and the patcher checks encoding and length beforehand.

The catalog contains candidate English spellings for **306 named slots**,
including the 255 regular roster slots. The five dynamic slots (`0x100`–
`0x104`) and eight reserved boss slots (305, 313–319) remain deliberately
unmapped. Baking their default Japanese name would misrepresent a runtime
value. Supporting that dynamic buffer remains follow-up work.

English names retain full spellings. The longest current name occupies 16
cells; the line-width audit now derives this allowance from the catalog.
All 21 files / 10,204 entries pass the 40-cell audit with no additional breaks.

Terminology is a candidate project glossary, not a claim that every spelling
has been verified against an official English localization. Roster and
ambiguous-name cross-checks used the [community demon list](https://megamitensei.fandom.com/wiki/List_of_Shin_Megami_Tensei:_Devil_Summoner_Demons),
the [Dzolob entry](https://megamitensei.fandom.com/wiki/Dzolob), and the
[Illuyanka entry](https://megatenwiki.com/wiki/Illuyanka).

## Reproduce

From the repository root:

```sh
python3 JPtoEN_RealReRoute/tools/extract_demon_names.py
python3 JPtoEN_RealReRoute/tools/audit_loc_files.py
python3 JPtoEN_RealReRoute/tools/build_rr08_test_iso.py \
  --output /tmp/test_rr12_dname.iso \
  --work-dir /tmp/rr12_build \
  --report JPtoEN_RealReRoute/artifacts/tools/rr12_dname/verification.json
```

For CPU execution tests, use a Python environment containing Unicorn and run
`JPtoEN_RealReRoute/tools/test_rr12_dname.py`. Unicorn is a test dependency,
not an ISO-build dependency. These tests cannot establish PPSSPP graphics,
text timing, or correctness in a live negotiation.

## PPSSPP follow-up

Use the corrected combined menu/UI ISO during ordinary gameplay. Boot fresh
with an in-game save, since an old save-state can retain the previous EBOOT.
Check demon names, spacing, line breaks, and clearing as those conversations
occur naturally; no separate negotiation-grinding session is required.

If a trace is needed, the RR12 handler is at runtime `0x08943F80` and the
native ID halfword is `0x08D7489C`. The section-6 pointer global is
`0x08C76B14`. Both include PT_LOAD 1's base (`0x17A5C0`), which the original
candidate incorrectly omitted. The raw offsets `0x3F62DC` and `0x2F8554`
are relative to that segment, not runtime addresses.

RR12 remains a runtime candidate until those in-game checks pass.

## Validation result

- Dedicated ISO SHA-256:
  `2de66b3870a110aaf87908117a04bbf2a94a391a1f5c9dbda124726cf04d28f2`.
- Four Unicorn tests pass: 322 catalog/invalid-ID cases, 175 row/column edge
  cases, the original accessor for all 32 sections, the original resolver
  for all 319 valid IDs, and truncated-archive rejection.
- Tests compare the complete context buffer, monitor all memory writes,
  check saved-register/stack preservation, and require the correct return PC.
- Static checks verify the hook relocation, reject relocations touching the
  new allocations, and find no existing relocated pointers into them.
- Full ISO verification confirms every byte outside the existing three
  patched extents is unchanged. Runtime evidence is still pending.
