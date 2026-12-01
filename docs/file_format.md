# eve_files.bin & dumpme.txt Format

## Overview

`eve_files.bin` is the main script file containing all dialogue. It has ~30 sections, 21 of which contain extractable text stored in a **pointer-block + text-block** structure.

## dumpme.txt Format

Each line defines one text location:

```
<ptr_block_start>|<ptr_block_end>|<txt_block_start>|<txt_block_end>
```

All values are hexadecimal absolute file offsets within `eve_files.bin`.

Example:
```
16880|16C2F|17080|220B7
```

21 locations across 4 offset ranges:
- **Locations 0–4**: Lower addresses (early game / system text)
- **Locations 5–20**: Higher addresses `0x15xxxx–0x26xxxx` (later game sections)

## Pointer Block

- A contiguous sequence of 16-bit little-endian values
- Each pointer: `SWAP16((byte_offset - txt_block_start) / 2)` stored as LE
- Pointer formula to compute text offset:

```python
text_offset = (SWAP16(raw_pointer_value) * 2) + txt_block_start
```

Where `SWAP16` exchanges high/low bytes: `((v << 8) | (v >> 8)) & 0xFFFF`

## Text Block

- Character codes stored as 16-bit LE, byte-swapped before table lookup
- Text for entry N: read codes from pointer[N] to pointer[N+1]
- Each code: `SWAP16(LE_value)` → look up in mapping

## Pointer Calculation During Re-insertion

```python
word_offset = (text_byte_offset - txt_block_start) // 2
stored_value = SWAP16(word_offset)
# Write as 16-bit LE
```

## Size Constraints

- Each text block has a fixed size: `txt_block_end - txt_block_start + 1` bytes
- Re-inserted text must fit within this space
- Unused space is zero-padded (`0x0000`)
- If translated text exceeds available space, the text block must be extended (not yet implemented)

## Binary Sizes

| Location | Text Block | Size | Entries |
|----------|-----------|------|---------|
| 0 | `0x17080–0x220B7` | 45,112 | 472 |
| 1 | `0x5080–0xCA1D` | 31,134 | 816 |
| 2 | `0x29080–0x32D81` | 40,194 | 329 |
| 3 | `0x3B080–0x44D77` | 40,184 | 240 |
| 4 | `0x4D080–0x4F717` | 9,880 | 90 |
| 5 | `0x1530C0–0x159637` | 25,976 | 581 |
| 6 | `0x1650C0–0x16C5AD` | 29,934 | 543 |
| 7 | `0x1770C0–0x17D31B` | 25,180 | 552 |
| 8 | `0x1890C0–0x191A4F` | 35,216 | 524 |
| 9 | `0x19B0C0–0x1A31D5` | 33,046 | 579 |
| 10 | `0x1AD0C0–0x1B4BE1` | 31,522 | 600 |
| 11 | `0x1BF0C0–0x1C74F3` | 33,844 | 554 |
| 12 | `0x1D10C0–0x1D809B` | 28,636 | 559 |
| 13 | `0x1E30C0–0x1EA6C3` | 30,212 | 540 |
| 14 | `0x1F50C0–0x1FC1AD` | 28,910 | 595 |
| 15 | `0x2070C0–0x20F6F7` | 34,360 | 569 |
| 16 | `0x2190C0–0x221325` | 33,382 | 543 |
| 17 | `0x22B0C0–0x2336FD` | 34,366 | 553 |
| 18 | `0x23D0C0–0x2447FF` | 30,528 | 565 |
| 19 | `0x24F0C0–0x253CE7` | 19,496 | 384 |
| 20 | `0x2610C0–0x261399` | 730 | 16 |

# regdata.bin Section 18 Format

`regdata.bin` is a size-table archive. Section 18 in the Spanish reference
archive begins at full-file offset `0x2C052` and is `0x13DA` bytes long.

This section contains a compact-name table for non-dialogue text such as items,
magic, skills, battle commands, and status/menu labels. Examples decoded from
the section include `Dragon ATM`, `AGI`, `FIRE BREATH`, `Level`, `SWORD`,
`MAGIC`, `EXTRA`, and `EXTERMINATE`.

## Section 18 Layout

| Range | Purpose |
|-------|---------|
| `0x0000-0x004F` | Header/unknown data |
| `0x0050-0x084D` | Big-endian 16-bit pointer/value table |
| `0x084E-EOF` | One-byte compact-name text region |

Pointers are big-endian 16-bit values. A nonzero pointer value resolves to:

```python
text_offset = 0x084E + pointer_value
```

`0x0000` and `0xFFFF` values are ignored by the extractor. Text begins at
`0x084E`; the first valid pointer currently has value `0x0001`, so it points to
`0x084F`. The byte at `0x084E` is padding/terminator data that must be
preserved.

Strings are normally terminated by `0x80`. The final observed string
`EXTERMINATE` is EOF-terminated and has no `0x80` byte.
