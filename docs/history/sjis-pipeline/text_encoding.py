# ---------------------------------------------------------------------------
# REFERENCE ONLY -- NOT PART OF THE BUILD.
#
# Shift-JIS-era tooling from the pre-re-route pipeline. Kept because it is the
# only record of how the Japanese text was decoded, and because nothing has
# replaced the extraction step yet. It is deliberately parked outside `tools/`:
# `tools/lib/toolpath.py` puts every `tools/` subdirectory on `sys.path`, so a
# copy living there would be importable by bare name and could be wired into
# the live pipeline by accident.
#
# Do not import this. Do not add it to a patcher or the builder. Read it, or
# run it standalone against a local copy of the game data.
# ---------------------------------------------------------------------------
"""Shared text encoding helpers for Devil Summoner PSP tools."""

from __future__ import annotations

from pathlib import Path


CONTROL_CODES = {
    0x8000: "<END>",
    0x8001: "\\n",
    0x8002: "<CLEAR>",
    0x8003: "<PAUSE>",
    0x8004: "<DPAUSE>",
    0x8006: "<LNAME>",
    0x8007: "<FNAME>",
    0x8019: "<DNAME>",
    0x801B: "<DISTRICT>",
    0x801C: "<CITY>",
    0x8023: "<NNAME>",
}

CONTROL_FROM_NAME = {v: k for k, v in CONTROL_CODES.items()}

SPANISH_LOW_START_MARKER = bytes([0x01, 0x2C])
SPANISH_LOW_END_MARKER = bytes([0x01, 0x2B])


REGDATA_NAME_TEXT_BASE = 0x084E
REGDATA_NAME_PTR_START = 0x0050
REGDATA_NAME_PTR_END = REGDATA_NAME_TEXT_BASE
REGDATA_NAME_TERMINATOR = 0x80

REGDATA_NAME_CODES = {
    0x40: " ",
    0x47: "'",
    0x48: "-",
    0x49: ".",
    0x4A: ",",
    0x4B: "/",
    0x4C: ":",
    0x4D: "?",
    0x4E: "!",
    0x4F: "&",
    0x50: "(",
    0x51: ")",
    0x52: "%",
    0x53: "+",
    0x54: "*",
}

for _i, _char in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    REGDATA_NAME_CODES[0x0C + _i] = _char

for _i, _char in enumerate("abcdefghijklnmopqrstuvwxyz"):
    REGDATA_NAME_CODES[0x26 + _i] = _char

REGDATA_NAME_FROM_CHAR = {v: k for k, v in REGDATA_NAME_CODES.items()}


def build_sjis_mapping():
    """Build forward (game_code -> unicode) and reverse mappings."""
    fwd = dict(CONTROL_CODES)
    rev = dict(CONTROL_FROM_NAME)

    code = 0
    for lead in range(0x81, 0x9F + 1):
        for trail in list(range(0x40, 0x7F)) + list(range(0x80, 0xFD)):
            sjis = bytes([lead, trail])
            try:
                char = sjis.decode("shift-jis")
            except ValueError:
                pass
            else:
                fwd[code] = char
                rev[char] = code
            code += 1

    for lead in range(0xE0, 0xEF + 1):
        for trail in list(range(0x40, 0x7F)) + list(range(0x80, 0xFD)):
            sjis = bytes([lead, trail])
            try:
                char = sjis.decode("shift-jis")
            except ValueError:
                pass
            else:
                fwd[code] = char
                rev[char] = code
            code += 1

    return fwd, rev


def _decode_lut_value(value: str) -> str:
    if value == r"\s":
        return " "
    if value == r"\t":
        return "\t"
    if value == r"\n":
        return "\n"
    if value == r"\r":
        return "\r"
    if value.startswith(r"\u") and len(value) == 6:
        return chr(int(value[2:], 16))
    if value.startswith(r"\x") and len(value) == 4:
        return chr(int(value[2:], 16))
    return value


def load_lut(path: str | Path) -> dict[int, str]:
    """Load a simple CODE=character LUT file.

    Codes may be two-digit byte values or four-digit game codes. Comment lines
    starting with #, ;, or // are ignored.
    """
    mapping: dict[int, str] = {}
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        for line_no, raw_line in enumerate(f, 1):
            line = raw_line.rstrip("\n\r")
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", ";", "//")):
                continue
            if "=" not in line:
                raise ValueError(f"{path}:{line_no}: expected CODE=character")
            code_text, value = line.split("=", 1)
            code = int(code_text.strip().removeprefix("0x"), 16)
            mapping[code] = _decode_lut_value(value)
    return mapping


def invert_mapping(mapping: dict[int, str]) -> dict[str, int]:
    reverse: dict[str, int] = {}
    for code, char in mapping.items():
        if char and char not in reverse:
            reverse[char] = code
    return reverse


def decode_regdata_name(data: bytes, offset: int) -> tuple[str, int, bool]:
    """Decode a regdata compact-name string.

    Strings are one-byte glyph IDs terminated by 0x80. Unknown bytes are
    preserved as <$XX> escapes. Some final strings are unterminated and end at
    EOF; the returned bool reports whether a terminator was found.
    """
    out: list[str] = []
    i = offset
    while i < len(data):
        byte = data[i]
        if byte == REGDATA_NAME_TERMINATOR:
            return "".join(out), i + 1, True
        if byte in REGDATA_NAME_CODES:
            out.append(REGDATA_NAME_CODES[byte])
        else:
            out.append(f"<${byte:02X}>")
        i += 1
    return "".join(out), i, False


def encode_regdata_name(text: str) -> bytes:
    """Encode text using the regdata compact-name one-byte charset."""
    import re

    result = bytearray()
    i = 0
    while i < len(text):
        hex_match = re.match(r"<\$([0-9A-Fa-f]{2})>", text[i:])
        if hex_match:
            result.append(int(hex_match.group(1), 16))
            i += len(hex_match.group(0))
            continue

        char = text[i]
        if char not in REGDATA_NAME_FROM_CHAR:
            raise ValueError(f"character {char!r} is not in the regdata name charset")
        result.append(REGDATA_NAME_FROM_CHAR[char])
        i += 1
    return bytes(result)
