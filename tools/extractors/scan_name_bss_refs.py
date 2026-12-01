#!/usr/bin/env python3
"""Scan EBOOT for instructions referencing the FNAME/LNAME/NNAME BSS buffers.

FNAME = ELF 0x3F6CF8 (3 uint16), LNAME = 0x3F6CFE (3 uint16),
NNAME = 0x3F6D04 (8 uint16).  Scan window covers 0x3F6CF0..0x3F6D1F
(DISTRICT/CITY at 0x3F6D14/0x3F6D1A included for cross-reference).

Strategy: linear sweep of the text segment with capstone.  Track the last
lui value per register within a basic-block-ish window (reset on branches is
skipped -- false positives acceptable, we just want candidates).  Report any
lw/lh/lhu/sw/sh/sb/addiu/ori whose hi<<16 + simm lands in the window.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import struct
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

import base_files

EBOOT = str(base_files.require(base_files.SOURCE_EBOOT))
FILE_BIAS = 0x80
LO, HI = 0x3F6CF0, 0x3F6D20

data = open(EBOOT, "rb").read()
# text: from file 0x80 to ~0x140CB8 (known executable extent incl. caves)
TEXT_START_FILE = 0x80
TEXT_END_FILE = 0x1D0000  # generous; covers all code seen so far

md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md.detail = False

lui_val = {}  # reg -> hi16 value

targets = {0x3F6CF8: "FNAME", 0x3F6CFE: "LNAME", 0x3F6D04: "NNAME",
           0x3F6D14: "CITY", 0x3F6D1A: "DISTRICT"}

def label(addr):
    best = None
    for base, name in targets.items():
        if base <= addr:
            off = addr - base
            if best is None or off < best[1]:
                best = (name, off)
    if best and best[1] < 0x10:
        return f"{best[0]}+{best[1]:#x}" if best[1] else best[0]
    return "?"

hits = []
for off in range(TEXT_START_FILE, min(TEXT_END_FILE, len(data) - 4), 4):
    word = data[off:off+4]
    elf = off - FILE_BIAS
    dis = list(md.disasm(word, elf))
    if not dis:
        continue
    ins = dis[0]
    m, ops = ins.mnemonic, ins.op_str
    if m == "lui":
        reg, imm = ops.split(", ")
        lui_val[reg] = int(imm, 0) << 16
    elif m in ("lw", "lh", "lhu", "lb", "lbu", "sw", "sh", "sb"):
        # format: reg, imm(base)
        try:
            _, rest = ops.split(", ", 1)
            imm_s, base = rest.rstrip(")").split("(")
            imm = int(imm_s, 0)
            if imm >= 0x8000:
                imm -= 0x10000
            if base in lui_val:
                addr = lui_val[base] + imm
                if LO <= addr < HI:
                    hits.append((elf, m, ops, addr))
        except ValueError:
            pass
    elif m in ("addiu", "ori"):
        try:
            dst, src, imm_s = [x.strip() for x in ops.split(",")]
            imm = int(imm_s, 0)
            if m == "addiu" and imm >= 0x8000:
                imm -= 0x10000
            if src in lui_val:
                addr = lui_val[src] + imm
                if LO <= addr < HI:
                    hits.append((elf, m, ops, addr))
                # dst now holds full address; propagate as base with 0 offset
                lui_val[dst] = addr
        except ValueError:
            pass

for elf, m, ops, addr in hits:
    print(f"ELF {elf:#08x}  file {elf+FILE_BIAS:#08x}  {m:5s} {ops:28s} -> {addr:#x} ({label(addr)})")
print(f"\n{len(hits)} hits")
