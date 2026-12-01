# Address Convention

## Findings

The `iso/ULJM05053_EBOOT.BIN` is an ELF32 MIPS binary. Inspection of the program headers via `objdump -p` reveals that the `vaddr` values in the ELF header are relative to the first LOAD segment's offset, which starts at file offset `0x80`.

Specifically, the first `LOAD` segment starts at `off 0x00000080` with a `vaddr` of `0x00000000`. This implies a mapping where `vaddr = file_offset - 0x80`.

To align this with the expected PSP runtime memory layout, we use the following formula (as noted in `docs/history/pivot/AGENTIC_README.md`):

**Formula:**
`vma = file_offset - 0x80 + 0x08804000`

This confirms that the runtime base for the code starting at file offset `0x80` is `0x08804000`.

## Evidence

- **Source File:** `iso/ULJM05053_EBOOT.BIN`
- **Command:** `objdump -p iso/ULJM05053_EBOOT.BIN`
- **Observation:** First `LOAD` segment at offset `0x80` has `vaddr 0x0`. Second `LOAD` segment at offset `0x17a640` has `vaddr 0x17a5c0`.
- **Confidence:** `confirmed-jp`

## Example Conversions

| File Offset | Calculation | Runtime VMA |
| :--- | :--- | :--- |
| `0x00000080` | `0x80 - 0x80 + 0x08804000` | `0x08804000` |
| `0x0017a640` | `0x17a640 - 0x80 + 0x08804000` | `0x0897e5c0` |
| `0x00010000` | `0x10000 - 0x80 + 0x08804000` | `0x08903f80` |

## Caveats

- This assumes the binary is loaded with the standard PSP memory map where the EBOOT entry/code begins at `0x08804000`.
- This mapping is specific to this version of the JP EBOOT.
