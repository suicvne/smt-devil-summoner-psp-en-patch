#!/usr/bin/env python3
"""ISO-backed workspace previewer for Devil Summoner translations.

Open a repository's ``translated`` directory, select an ISO, then browse the
catalogs it contains.  Dialogue is the editable first-release workflow; other
catalogs are deliberately read-only until their renderer-specific editors land.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import contextlib
import hashlib
import io
import importlib.util
import json
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
METRICS_PATH = TOOLS / "lib" / "latin_glyph_metrics.json"
LOCAL_CONFIG = ".preview-tool.local.json"
DATAPACK_OFFSET, DATAPACK_SIZE = 0xC980 * 2048, 0xDF470
DDS_NET_PROFILE = {"box_width": 320, "box_height": 64, "inset_x": 12, "inset_y": 6, "row_step": 16}


def read_local_config(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_local_setting(config_path: Path, key: str, value) -> None:
    data = read_local_config(config_path)
    data[key] = value
    config_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def save_local_path(config_path: Path, key: str, value: Path) -> None:
    save_local_setting(config_path, key, str(value.resolve()))


def read_project_path() -> Path | None:
    value = read_local_config(ROOT / LOCAL_CONFIG).get("project_path")
    if not isinstance(value, str) or not value:
        return None
    path = Path(value).expanduser()
    return path if path.is_dir() else None


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


eve = load_module("preview_eve_encoding", TOOLS / "patchers" / "encode_english_eve.py")
mig = load_module("preview_mig", TOOLS / "lib" / "mig.py")
type11_patch = load_module("preview_type11_patch", TOOLS / "patchers" / "inject_type11_glyphs.py")


@dataclass(frozen=True)
class CatalogSpec:
    filename: str
    context: str
    label: str
    english_field: str = "en"


LOCATION_NAMES = "ui/location_names.json"
CATALOGS = (
    CatalogSpec("eboot/fixed_messages.json", "System & menus", "Fixed messages"),
    CatalogSpec("eboot/menu_ui.json", "System & menus", "Menu UI"),
    CatalogSpec("eboot/config.json", "System & menus", "Configuration"),
    CatalogSpec("ui/native_grid.json", "System & menus", "Native prompts"),
    CatalogSpec("regdata/menu_help.json", "Shops & services", "Menu help"),
    CatalogSpec("regdata/item_help.json", "Shops & services", "Item & spell help"),
    CatalogSpec("regdata/service_help.json", "Shops & services", "Goumaden & fusion"),
    CatalogSpec("regdata/shop_item_names.json", "Shops & services", "Shop item names"),
    CatalogSpec("regdata/demon_names.json", "Compendium & names", "Demon names", "en_name"),
    CatalogSpec(LOCATION_NAMES, "Compendium & names", "Compass locations"),
    CatalogSpec("regdata/names_compact.json", "Compendium & names", "Compact names"),
)
CONTEXTS = ("System & menus", "Shops & services", "Compendium & names")


@dataclass
class Workspace:
    translated_dir: Path
    repository_root: Path
    dialogue_banks: list[Path]
    catalogs: dict[str, Path]

    @classmethod
    def open(cls, directory: Path) -> "Workspace":
        directory = directory.resolve()
        if directory.name != "translated":
            raise ValueError("Choose the repository's translated directory.")
        repository = directory.parent
        if not (repository / ".git").exists():
            raise ValueError("The selected translated directory must belong to a repository.")
        banks = eve.catalog_paths(directory)
        catalogs = {spec.filename: directory / spec.filename for spec in CATALOGS if (directory / spec.filename).is_file()}
        return cls(directory, repository, banks, catalogs)

    @property
    def config_path(self) -> Path:
        return self.repository_root / LOCAL_CONFIG

    def read_iso_path(self) -> Path | None:
        try:
            value = read_local_config(self.config_path).get("iso_path")
            path = Path(value).expanduser()
            return path if path.is_file() else None
        except (OSError, ValueError, TypeError):
            return None

    def save_iso_path(self, iso_path: Path) -> None:
        save_local_path(self.config_path, "iso_path", iso_path)


@dataclass(frozen=True)
class ISOAssets:
    """Decoded type-11 atlas, derived from the selected ISO without modifying it."""
    path: Path
    atlas: Image.Image
    sha256: str
    english_punctuation: bool
    patched_in_memory: bool

    @staticmethod
    def _decode_texture(datapack: bytes) -> dict:
        count = int.from_bytes(datapack[:4], "little")
        if not 10 <= count <= 10000:
            raise ValueError("ISO datapack has an invalid section table.")
        sizes = [int.from_bytes(datapack[4 + index * 4:8 + index * 4], "little") for index in range(count)]
        offset = 4 + count * 4
        if count <= 9 or offset + sum(sizes[:10]) > len(datapack):
            raise ValueError("ISO datapack does not contain a readable type-11 font section.")
        for size in sizes[:9]:
            offset += size
        texture = mig.decode(datapack[offset:offset + sizes[9]])
        if (texture["width"], texture["height"]) != (256, 256):
            raise ValueError("ISO type-11 font is not the expected 256×256 atlas.")
        return texture

    @staticmethod
    def _has_english_punctuation(texture: dict) -> bool:
        """Compare the atlas against the exact production injection output."""
        font = type11_patch._find_font()
        for uv, char in type11_patch.PUNCTUATION.items():
            expected = type11_patch._MANUAL_GLYPHS.get(uv) or type11_patch._render_glyph(char, font)
            x, y = (uv % 16) * 16, (uv // 16) * 16
            for row, expected_row in enumerate(expected):
                actual = texture["indices"][(y + row) * texture["stride"] + x:(y + row) * texture["stride"] + x + 16]
                if actual != bytes(expected_row):
                    return False
        return True

    @staticmethod
    def _patch_datapack_in_temporary_workspace(datapack: bytes) -> bytes:
        """Use the production injector; all its files disappear after decoding."""
        with tempfile.TemporaryDirectory(prefix="ds_preview_type11_") as temporary:
            directory = Path(temporary)
            source, output = directory / "source_datapack.bin", directory / "patched_datapack.bin"
            source.write_bytes(datapack)
            with contextlib.redirect_stdout(io.StringIO()):
                type11_patch.inject(source, output, directory / "artifacts")
            return output.read_bytes()

    @staticmethod
    def _atlas(texture: dict) -> Image.Image:
        atlas = Image.new("RGBA", (256, 256))
        atlas.putdata([
            texture["palette"][texture["indices"][y * texture["stride"] + x]]
            for y in range(256) for x in range(256)
        ])
        return atlas

    @classmethod
    def load(cls, path: Path) -> "ISOAssets":
        path = path.resolve()
        if not path.is_file():
            raise ValueError("Choose an ISO image file.")
        if path.stat().st_size < DATAPACK_OFFSET + DATAPACK_SIZE:
            raise ValueError("ISO is too small to contain Devil Summoner's datapack.")
        with path.open("rb") as stream:
            stream.seek(DATAPACK_OFFSET)
            datapack = stream.read(DATAPACK_SIZE)
        if len(datapack) != DATAPACK_SIZE:
            raise ValueError("Could not read the expected datapack extent from this ISO.")
        texture = cls._decode_texture(datapack)
        patched_in_memory = False
        if not cls._has_english_punctuation(texture):
            datapack = cls._patch_datapack_in_temporary_workspace(datapack)
            texture = cls._decode_texture(datapack)
            if not cls._has_english_punctuation(texture):
                raise ValueError("The temporary type-11 punctuation patch did not produce the expected atlas.")
            patched_in_memory = True
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return cls(path, cls._atlas(texture), digest.hexdigest(), True, patched_in_memory)
@dataclass(frozen=True)
class RenderWarning:
    message: str


class DialogueRenderer:
    cell_size, max_columns, max_rows = 16, 40, 3

    def __init__(self, atlas: Image.Image, metrics_path: Path = METRICS_PATH):
        self.atlas = atlas.convert("RGBA")
        raw = json.loads(metrics_path.read_text(encoding="utf-8"))["glyphs"]
        self.metrics = {int(code): value for code, value in raw.items()}

    def glyph(self, code: int) -> Image.Image:
        x, y = (code % 16) * 16, (code // 16) * 16
        return self.atlas.crop((x, y, x + 16, y + 16))

    def advance(self, code: int) -> int:
        return int(self.metrics.get(code, {}).get("advance", 8))

    def offset(self, code: int) -> int:
        return int(self.metrics.get(code, {}).get("draw_offset_x", 0))

    def events(self, source: str, substitutions: dict[int, str]):
        entry = eve.Entry(0, 0, 0, 1, source, list(range(1, source.count("\n") + 2)))
        warnings, result = [], []
        try:
            tokens = eve.tokenize(entry, Path("<editor>"))
        except eve.EncodingError as error:
            return [], [RenderWarning(str(error))]
        for token in tokens:
            if token.kind == "char":
                result.append(("char", str(token.value)))
            elif int(token.value) in substitutions:
                result.extend(("char", char) for char in substitutions[int(token.value)] if char in eve.CHAR_TO_CODE)
            else:
                result.append(("control", int(token.value)))
        return result, warnings

    def pages(self, source: str, substitutions: dict[int, str]):
        tokens, warnings = self.events(source, substitutions)
        pages, page = [], [[]]
        for kind, value in tokens:
            if kind == "char": page[-1].append(eve.CHAR_TO_CODE[str(value)])
            elif value == eve.LINE_BREAK: page.append([])
            elif value == eve.CONTROL_TOKENS["<CLEAR>"]:
                if page != [[]] or not pages: pages.append(page)
                page = [[]]
            elif value == eve.CONTROL_TOKENS["<END>"]: break
        if page != [[]] or not pages: pages.append(page)
        return pages, warnings

    def row_overflow_reason(self, row_number):
        if row_number > self.max_rows:
            return f"{row_number} rows; only {self.max_rows} can be displayed at once"
        return None

    def render_page(self, rows, *, box_width, box_height, inset_x, inset_y, row_step):
        image = Image.new("RGBA", (box_width, box_height), (10, 20, 47, 255))
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, box_width - 1, box_height - 1), outline=(107, 155, 213, 255), width=2)
        draw.rectangle((3, 3, box_width - 4, box_height - 4), outline=(42, 78, 130, 255))
        warnings, widths = [], []
        for row_index, row in enumerate(rows):
            row_overflow = self.row_overflow_reason(row_index + 1)
            if row_overflow: warnings.append(RenderWarning(row_overflow))
            if len(row) > self.max_columns: warnings.append(RenderWarning(f"Line {row_index + 1} has {len(row)} cells; RR stores only 40."))
            pen_x, pen_y = inset_x, inset_y + row_index * row_step
            for code in row[:self.max_columns]:
                if code != 96: image.alpha_composite(self.glyph(code), (pen_x + self.offset(code), pen_y))
                pen_x += self.advance(code)
            widths.append(pen_x - inset_x)
            if pen_x > box_width - inset_x: warnings.append(RenderWarning(f"Line {row_index + 1} exceeds the right inset."))
        return image, warnings, widths

    def scan_overflows(self, entries, substitutions, *, box_width, inset_x,
                       override_index=None, override_text=None):
        """Return every flagged row with enough context to locate and repair it."""
        available_pixels = box_width - inset_x * 2
        findings = []
        for entry in entries:
            source = override_text if entry.index == override_index and override_text is not None else entry.text
            pages, _ = self.pages(source, substitutions)
            for box, rows in enumerate(pages, 1):
                for row_number, row in enumerate(rows, 1):
                    cells = len(row)
                    pixels = sum(self.advance(code) for code in row[:self.max_columns])
                    reasons = []
                    row_overflow = self.row_overflow_reason(row_number)
                    if row_overflow:
                        reasons.append(row_overflow)
                    if cells > self.max_columns:
                        reasons.append(f"{cells} cells; RR stores only 40")
                    if pixels > available_pixels:
                        reasons.append(f"{pixels}px exceeds {available_pixels}px available")
                    if reasons:
                        findings.append({
                            "entry": entry.index,
                            "source_line": entry.start_line,
                            "box": box,
                            "row": row_number,
                            "cells": cells,
                            "pixels": pixels,
                            "text": "".join(eve.CODE_TO_CHAR.get(code, "?") for code in row),
                            "reason": "; ".join(reasons),
                        })
        return findings

    def scan_awkwardness(self, entries, substitutions, *, box_width, inset_x,
                        override_index=None, override_text=None):
        """Conservative review hints, evaluated on actual rendered rows."""
        findings = []
        for entry in entries:
            source = override_text if entry.index == override_index and override_text is not None else entry.text
            pages, warnings = self.pages(source, substitutions)
            if warnings:
                findings.append(dict(entry=entry.index, source_line=entry.start_line,
                                     box=1, row=1, text=source,
                                     reason="Cannot scan: " + "; ".join(w.message for w in warnings)))
                continue
            for box, rows in enumerate(pages, 1):
                lines = ["".join(eve.CODE_TO_CHAR.get(code, "?") for code in row).strip() for row in rows]
                for index, line in enumerate(lines):
                    reasons = []
                    if index and line and lines[index - 1]:
                        previous = lines[index - 1]
                        joined = previous + " " + line
                        codes = [eve.CHAR_TO_CODE[c] for c in joined]
                        fits = len(codes) <= self.max_columns and sum(self.advance(c) for c in codes) <= box_width - 2 * inset_x
                        continuing = not re.search(r'[.!?:]["\']?$', previous)
                        if fits and continuing:
                            reasons.append("Short adjacent lines fit together; consider reflowing this phrase.")
                        elif continuing and len(line.split()) == 1 and len(line) <= 12:
                            reasons.append("Stranded final word; consider rebalancing the preceding line.")
                    if not line and index and any(lines[:index]) and any(lines[index + 1:]):
                        reasons.append("Empty rendered row inside speech; check whether the pause is intentional.")
                    if re.search(r'(?<!\.)\.\.(?!\.)', line):
                        reasons.append("Two-dot punctuation; check whether an ellipsis was intended.")
                    if re.search(r'"{2,}|[!?]"(?=\s|$)', line):
                        reasons.append("Suspicious quotation marks; check intended punctuation.")
                    if reasons:
                        findings.append(dict(entry=entry.index, source_line=entry.start_line,
                                             box=box, row=index + 1, text=line, reason=" ".join(reasons)))
                # Join rows so repeated wording split by wrapping is still visible.
                prose = " ".join(lines)
                for pattern, reason in (
                    (r"\b([A-Za-z]+)(?:\s+\1)\b", "Repeated adjacent word; check for accidental duplication."),
                    (r"\bfor me\b.{0,80}\bfor me\b", "Repeated 'for me' in one box; check for redundancy."),
                    (r"\bartifical\b", "Possible spelling error: 'artificial'."),
                    (r"\b(?:he's|she's|he is|she is|still)\s+(?:still\s+)?unconsciousness\b", "Use 'unconscious' when describing someone's condition."),
                ):
                    for match in re.finditer(pattern, prose, re.IGNORECASE):
                        row = 1 + sum(1 for i in range(1, len(lines)) if len(" ".join(lines[:i])) + 1 <= match.start())
                        findings.append(dict(entry=entry.index, source_line=entry.start_line,
                                             box=box, row=row, text=match.group(), reason=reason))
        return findings

    def location_layout(self, text: str, floor: int = 0) -> tuple[str, int]:
        def span(line):
            pen = right = 0
            for char in line:
                code = eve.CHAR_TO_CODE[char]
                if code != 96: right = max(right, pen + 16)
                pen += self.advance(code)
            return right
        compact = text
        if not floor and span(compact) > 64:
            choices = [compact[:i] + "\n" + compact[i + 1:] for i, char in enumerate(compact) if char == " "]
            if choices: compact = min(choices, key=lambda value: max(map(span, value.split("\n"))))
        width = max(64, (max(map(span, compact.split("\n"))) + 7) // 8 * 8)
        if width > 128: raise ValueError("compact location overflow")
        return compact, width

    def render_location(self, text: str, floor: int = 0) -> tuple[Image.Image, str, int]:
        compact, width = self.location_layout(text, floor)
        image = Image.new("RGBA", (160, 96), (8, 14, 20, 255)); draw = ImageDraw.Draw(image)
        # Production backdrop covers x=(390-width)..406. The glyph origin
        # remains inset 16px from that left edge (x=406-width).
        panel_left, panel_right = 128 - width, 144
        draw.rectangle((panel_left, 14, panel_right, 76), fill=(12, 67, 36, 220), outline=(20, 119, 54, 255), width=2)
        draw.rectangle((panel_left + 3, 17, panel_right - 3, 73), outline=(7, 72, 31, 255), width=2)
        draw.rectangle((panel_left + 5, 18, panel_right - 5, 35), fill=(0, 8, 8, 245))
        draw.text((panel_left + 10, 20), "W   N   E", fill=(55, 125, 142, 255))
        for row_index, line in enumerate(compact.split("\n")):
            pen_x, pen_y = panel_left + 8, 41 + row_index * 16
            for char in line:
                code = eve.CHAR_TO_CODE[char]
                if code != 96: image.alpha_composite(self.glyph(code), (pen_x + self.offset(code), pen_y))
                pen_x += self.advance(code)
        if floor:
            pen_x = 0
            for char in (f"B{-floor}F" if floor < 0 else f"{floor}F"):
                code = eve.CHAR_TO_CODE[char]; image.alpha_composite(self.glyph(code), (pen_x + self.offset(code), 24)); pen_x += self.advance(code)
        return image, compact, width

def catalog_records(path: Path, spec: CatalogSpec) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    records = data.get("entries") or data.get("names") or []
    if not isinstance(records, list): raise ValueError("catalog records are not a list")
    return records


class PreviewApp(ttk.Frame):
    def __init__(self, root: tk.Tk):
        super().__init__(root, padding=10)
        self.root, self.workspace, self.assets, self.renderer = root, None, None, None
        self.entries_records, self.current_bank, self.current_entry_index = [], None, None
        self.loading_editor, self.dirty, self.page_index = False, False, 0
        self.overflow_entries, self.photo, self.active_tab = set(), None, 0
        self.status = tk.StringVar(value="Open a translated project folder to begin.")
        self.player, self.demon, self.district, self.city = (tk.StringVar(value=value) for value in ("RAIDOU", "Pixie", "Katsushika", "Tokyo"))
        self.bank_var, self.catalog_search = tk.StringVar(), tk.StringVar()
        self.dialogue_search = tk.StringVar()
        self.dialogue_search_records = []
        self.restoring_navigation = False
        self._build()
        self.root.bind_all("<Command-s>", self.save_entry)
        self.root.bind_all("<Control-s>", self.save_entry)
        self.root.after_idle(self.restore_project)

    def _build(self):
        self.root.title("Devil Summoner — Translation Preview")
        self.root.minsize(1000, 650); self.pack(fill="both", expand=True)
        toolbar = ttk.Frame(self); toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Open Translation Project…", command=self.open_project).pack(side="left")
        ttk.Button(toolbar, text="Choose ISO…", command=self.choose_iso).pack(side="left", padx=6)
        ttk.Label(toolbar, textvariable=self.status).pack(side="left", padx=8)
        self.tabs = ttk.Notebook(self); self.tabs.pack(fill="both", expand=True, pady=(10, 0)); self.tabs.bind("<<NotebookTabChanged>>", self.change_tab)
        self.dialogue_tab = ttk.Frame(self.tabs, padding=4); self.tabs.add(self.dialogue_tab, text="Dialogue")
        self._build_dialogue()
        self.readonly_tabs = {}
        for context in CONTEXTS:
            frame = ttk.Frame(self.tabs, padding=8); self.tabs.add(frame, text=context); self.readonly_tabs[context] = frame
            self._build_readonly(frame, context)

    def _build_dialogue(self):
        tab = self.dialogue_tab; tab.columnconfigure(1, weight=1); tab.rowconfigure(3, weight=1)
        ttk.Label(tab, text="Text bank").grid(row=0, column=0, sticky="w")
        self.banks = ttk.Combobox(tab, textvariable=self.bank_var, state="readonly", width=36); self.banks.grid(row=0, column=1, sticky="ew", padx=8); self.banks.bind("<<ComboboxSelected>>", self.change_bank)
        ttk.Label(tab, text="Search all dialogue").grid(row=1, column=0, sticky="w")
        search_bar = ttk.Frame(tab); search_bar.grid(row=1, column=1, sticky="ew", padx=8, pady=(6, 0)); search_bar.columnconfigure(0, weight=1)
        search = ttk.Entry(search_bar, textvariable=self.dialogue_search); search.grid(row=0, column=0, sticky="ew"); search.bind("<Return>", self.search_dialogue)
        ttk.Button(search_bar, text="Search", command=self.search_dialogue).grid(row=0, column=1, padx=(6, 0))
        results = ttk.Frame(tab); results.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0)); results.columnconfigure(0, weight=1)
        self.dialogue_results = tk.Listbox(results, height=4, exportselection=False)
        self.dialogue_results.grid(row=0, column=0, sticky="ew")
        scrollbar = ttk.Scrollbar(results, orient="vertical", command=self.dialogue_results.yview); scrollbar.grid(row=0, column=1, sticky="ns")
        self.dialogue_results.configure(yscrollcommand=scrollbar.set)
        self.dialogue_results.bind("<<ListboxSelect>>", self.pick_dialogue_result)
        self.entries = tk.Listbox(tab, width=30, exportselection=False); self.entries.grid(row=3, column=0, sticky="nsw", pady=8); self.entries.bind("<<ListboxSelect>>", self.pick_entry)
        center = ttk.Frame(tab); center.grid(row=3, column=1, sticky="nsew", pady=8); center.columnconfigure(0, weight=1); center.rowconfigure(0, weight=1)
        self.editor = tk.Text(center, wrap="word", undo=True); self.editor.grid(row=0, column=0, sticky="nsew"); self.editor.bind("<KeyRelease>", self.on_edit)
        actions = ttk.Frame(center); actions.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        actions.columnconfigure(0, weight=1)
        button_canvas = tk.Canvas(actions, width=1, height=1, highlightthickness=0, borderwidth=0)
        button_canvas.grid(row=0, column=0, sticky="ew")
        button_scroll = ttk.Scrollbar(actions, orient="horizontal", command=button_canvas.xview)
        button_scroll.grid(row=1, column=0, sticky="ew")
        button_canvas.configure(xscrollcommand=button_scroll.set)
        buttons = ttk.Frame(button_canvas)
        button_canvas.create_window(0, 0, window=buttons, anchor="nw")

        def size_buttons(_event=None):
            button_canvas.configure(height=buttons.winfo_reqheight(), scrollregion=button_canvas.bbox("all"))

        def reveal_button(event):
            button = event.widget
            left, width = button.winfo_x(), button_canvas.winfo_width()
            visible_left = button_canvas.canvasx(0)
            right = left + button.winfo_width()
            total = buttons.winfo_reqwidth()
            if left < visible_left:
                button_canvas.xview_moveto(left / total)
            elif right > visible_left + width:
                button_canvas.xview_moveto((right - width) / total)

        buttons.bind("<Configure>", size_buttons)
        for label, command in (("Render", self.render), ("Previous box", lambda: self.change_page(-1)), ("Next box", lambda: self.change_page(1)), ("Scan overflows", self.show_overflows), ("Scan for Awkwardness", self.show_awkwardness), ("Save entry", self.save_entry)):
            button = ttk.Button(buttons, text=label, command=command)
            button.pack(side="left", padx=(0, 5))
            button.bind("<FocusIn>", reveal_button)
        self.preview = ttk.Label(center); self.preview.grid(row=2, column=0, sticky="w", pady=(8, 0))

    def _build_readonly(self, frame, context):
        frame.columnconfigure(1, weight=1); frame.rowconfigure(1, weight=1)
        ttk.Label(frame, text="Search").grid(row=0, column=0, sticky="w")
        search = ttk.Entry(frame, textvariable=self.catalog_search); search.grid(row=0, column=1, sticky="ew", padx=(6, 0)); search.bind("<KeyRelease>", lambda _event, ctx=context: self.populate_catalog(ctx))
        listing = tk.Listbox(frame, width=42, exportselection=False); listing.grid(row=1, column=0, sticky="nsw", pady=8); listing.bind("<<ListboxSelect>>", lambda _event, ctx=context: self.show_catalog_record(ctx))
        right = ttk.Frame(frame); right.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=8); right.columnconfigure(0, weight=1); right.rowconfigure(0, weight=1)
        detail = tk.Text(right, wrap="word", state="disabled"); detail.grid(row=0, column=0, sticky="nsew")
        controls = ttk.Frame(right); controls.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(controls, text="Compass floor (0 = no floor):").pack(side="left"); frame.location_floor = tk.IntVar(value=0)
        floor = ttk.Spinbox(controls, from_=-128, to=127, width=6, textvariable=frame.location_floor, command=lambda ctx=context: self.show_catalog_record(ctx)); floor.pack(side="left", padx=6)
        floor.bind("<Return>", lambda _event, ctx=context: self.show_catalog_record(ctx))
        frame.location_preview = ttk.Label(right); frame.location_preview.grid(row=2, column=0, sticky="w", pady=(6, 0)); frame.location_photo = None
        frame.listing, frame.detail, frame.records = listing, detail, []
        ttk.Label(frame, text="Read-only until this catalog's ISO-derived renderer and validator are implemented.").grid(row=2, column=0, columnspan=2, sticky="w")

    def ensure_safe_navigation(self):
        if not self.dirty: return True
        answer = messagebox.askyesnocancel("Unsaved dialogue changes", "Save the current dialogue entry before navigating?")
        if answer is None: return False
        if answer:
            self.save_entry()
            return not self.dirty
        self._set_dirty(False); return True

    def restore_project(self):
        directory = read_project_path()
        if directory is not None:
            self.load_project(directory, quiet=True)

    def open_project(self):
        if not self.ensure_safe_navigation(): return
        directory = filedialog.askdirectory(title="Choose translated directory", initialdir=self.workspace.translated_dir if self.workspace else (read_project_path() or ROOT))
        if not directory: return
        self.load_project(Path(directory))

    def load_project(self, directory: Path, quiet=False):
        try:
            workspace = Workspace.open(directory)
            self.restoring_navigation = True
            self.workspace = workspace; self.assets = self.renderer = None
            self.current_bank, self.current_entry_index = None, None
            self.entries_records = []
            self.entries.delete(0, "end"); self.editor.delete("1.0", "end")
            self.bank_var.set(""); self.catalog_search.set("")
            self.dialogue_search.set(""); self.dialogue_search_records = []
            self.dialogue_results.delete(0, "end")
            self.preview.configure(image="")
            self.banks["values"] = [path.name for path in self.workspace.dialogue_banks]
            if self.workspace.dialogue_banks:
                self.banks.current(0); self.load_bank(self.workspace.dialogue_banks[0])
            self.refresh_catalogs(); self.status.set(f"Project: {self.workspace.translated_dir} — choose an ISO to render.")
            self.load_assets(self.workspace.read_iso_path(), quiet=True)
            self.restore_navigation()
            save_local_path(ROOT / LOCAL_CONFIG, "project_path", self.workspace.translated_dir)
        except Exception as error:
            if quiet:
                self.status.set(f"Could not restore project: {error} — open a translation project.")
            else:
                messagebox.showerror("Cannot open project", str(error))
        finally:
            self.restoring_navigation = False

    def save_navigation(self):
        if self.workspace is None or self.restoring_navigation: return
        catalogs = {}
        for context, frame in self.readonly_tabs.items():
            selected = frame.listing.curselection()
            if selected and selected[0] < len(frame.records):
                spec, _, _, index = frame.records[selected[0]]
                catalogs[context] = {"file": spec.filename, "entry": index}
        state = {"tab": self.active_tab,
                 "file": str(self.current_bank.relative_to(self.workspace.translated_dir)) if self.current_bank else None,
                 "entry": self.current_entry_index, "catalogs": catalogs}
        try:
            save_local_setting(self.workspace.config_path, "navigation", state)
        except OSError as error:
            self.status.set(f"Could not remember navigation: {error}")

    def restore_navigation(self):
        state = read_local_config(self.workspace.config_path).get("navigation", {})
        if not isinstance(state, dict): state = {}
        bank = next((path for path in self.workspace.dialogue_banks
                     if str(path.relative_to(self.workspace.translated_dir)) == state.get("file")), None)
        if bank is not None:
            self.banks.current(self.workspace.dialogue_banks.index(bank)); self.load_bank(bank)
            index = state.get("entry")
            if type(index) is int and 0 <= index < len(self.entries_records):
                self.entries.selection_clear(0, "end"); self.entries.selection_set(index)
                self.entries.see(index); self.pick_entry(None)
        catalogs = state.get("catalogs", {})
        if not isinstance(catalogs, dict): catalogs = {}
        for context, frame in self.readonly_tabs.items():
            saved = catalogs.get(context, {})
            if not isinstance(saved, dict): continue
            for row, (spec, _, _, index) in enumerate(frame.records):
                if spec.filename == saved.get("file") and index == saved.get("entry"):
                    frame.listing.selection_set(row); frame.listing.see(row)
                    self.show_catalog_record(context); break
        tab = state.get("tab", 0)
        self.active_tab = tab if type(tab) is int and 0 <= tab <= len(CONTEXTS) else 0
        self.tabs.select(self.active_tab)

    def choose_iso(self):
        if self.workspace is None:
            messagebox.showinfo("Open a project first", "Choose the repository's translated directory before selecting an ISO."); return
        filename = filedialog.askopenfilename(title="Choose Devil Summoner ISO", filetypes=[("ISO images", "*.iso *.ISO"), ("All files", "*.*")])
        if filename: self.load_assets(Path(filename))

    def load_assets(self, iso_path, quiet=False):
        if iso_path is None: return
        try:
            self.assets = ISOAssets.load(iso_path); self.renderer = DialogueRenderer(self.assets.atlas)
            self.workspace.save_iso_path(iso_path); self.render()
        except Exception as error:
            self.assets = self.renderer = None
            if not quiet: messagebox.showerror("Cannot use ISO", str(error))

    def search_dialogue(self, _event=None):
        self.dialogue_results.delete(0, "end")
        self.dialogue_search_records = []
        query = " ".join(self.dialogue_search.get().split()).casefold()
        if self.workspace is None or not query: return
        try:
            for path in self.workspace.dialogue_banks:
                _, entries = eve.parse_source(path)
                for index, entry in enumerate(entries):
                    text = entry.text
                    if path == self.current_bank and index == self.current_entry_index and self.dirty:
                        text = self.editor.get("1.0", "end-1c")
                    label = f"{path.name}  {index:04d}  {' '.join(text.split())}"
                    if query in label.casefold():
                        self.dialogue_search_records.append((path, index))
                        self.dialogue_results.insert("end", label)
            self.status.set(f"{len(self.dialogue_search_records)} dialogue search result(s). Select a result to open its entry.")
        except (OSError, ValueError) as error:
            messagebox.showerror("Cannot search dialogue", str(error))

    def pick_dialogue_result(self, _event=None):
        selected = self.dialogue_results.curselection()
        if not selected or selected[0] >= len(self.dialogue_search_records): return
        path, index = self.dialogue_search_records[selected[0]]
        if path == self.current_bank and index == self.current_entry_index: return
        if not self.ensure_safe_navigation():
            self.dialogue_results.selection_clear(0, "end")
            return
        self.banks.current(self.workspace.dialogue_banks.index(path))
        if path != self.current_bank: self.load_bank(path)
        self.entries.selection_clear(0, "end"); self.entries.selection_set(index)
        self.entries.see(index); self.pick_entry(None)

    def change_bank(self, _event=None):
        if self.workspace is None or not self.ensure_safe_navigation(): return
        path = next((path for path in self.workspace.dialogue_banks if path.name == self.bank_var.get()), None)
        if path: self.load_bank(path)

    def populate_entries(self, flagged_entries=None):
        flagged_entries = flagged_entries or set(); self.entries.delete(0, "end")
        for entry in self.entries_records:
            self.entries.insert("end", f"{entry.index:04d}  {entry.text.replace(chr(10), ' ↵ ')[:43]}")
            if entry.index in flagged_entries: self.entries.itemconfig(entry.index, foreground="#b00020")

    def load_bank(self, path):
        _, self.entries_records = eve.parse_source(path)
        self.current_bank, self.current_entry_index, self.page_index, self.overflow_entries = path, None, 0, set()
        self.populate_entries()
        if self.entries_records: self.entries.selection_set(0); self.pick_entry(None)
        self.save_navigation()

    def pick_entry(self, _event):
        selected = self.entries.curselection()
        if not selected or not self.ensure_safe_navigation(): return
        index = selected[0]; entry = self.entries_records[index]
        self.loading_editor = True; self.editor.delete("1.0", "end"); self.editor.insert("1.0", entry.text); self.loading_editor = False
        self.current_entry_index, self.page_index = index, 0; self._set_dirty(False); self.render()
        self.save_navigation()

    def _set_dirty(self, dirty):
        self.dirty = dirty; self.root.title("Devil Summoner — Translation Preview" + (" *" if dirty else ""))

    def on_edit(self, _event=None):
        if not self.loading_editor: self._set_dirty(True); self.render()

    def substitutions(self):
        return {eve.CONTROL_TOKENS["<LNAME>"]: self.player.get().upper()[:8], eve.CONTROL_TOKENS["<FNAME>"]: self.player.get().upper()[:8], eve.CONTROL_TOKENS["<NNAME>"]: self.player.get().upper()[:8], eve.CONTROL_TOKENS["<DNAME>"]: self.demon.get(), eve.CONTROL_TOKENS["<DISTRICT>"]: self.district.get(), eve.CONTROL_TOKENS["<CITY>"]: self.city.get()}

    def render(self):
        if self.renderer is None or self.current_entry_index is None: return
        try:
            pages, warnings = self.renderer.pages(self.editor.get("1.0", "end-1c"), self.substitutions()); self.page_index = min(self.page_index, len(pages) - 1)
            image, frame_warnings, _ = self.renderer.render_page(pages[self.page_index], **DDS_NET_PROFILE)
            self.photo = ImageTk.PhotoImage(image.resize((image.width * 2, image.height * 2), Image.Resampling.NEAREST)); self.preview.configure(image=self.photo)
            issue = " | ".join(w.message for w in warnings + frame_warnings)
            provenance = " — temporary production font patch" if self.assets and self.assets.patched_in_memory else ""
            self.status.set(f"{self.current_bank.name if self.current_bank else 'Dialogue'} box {self.page_index + 1}/{len(pages)}{provenance}" + (f" — {issue}" if issue else ""))
        except Exception as error: self.status.set(f"Cannot render: {error}")

    def change_page(self, delta):
        if self.renderer is None: return
        pages, _ = self.renderer.pages(self.editor.get("1.0", "end-1c"), self.substitutions()); self.page_index = max(0, min(self.page_index + delta, len(pages) - 1)); self.render()

    def save_entry(self, _event=None):
        if self.current_bank is None or self.current_entry_index is None or not self.dirty: return "break"
        if not messagebox.askyesno("Save dialogue entry", f"Write entry {self.current_entry_index:04d} to {self.current_bank.name}?"): return "break"
        document = eve.load_catalog(self.current_bank)
        document["entries"][self.current_entry_index]["en"] = self.editor.get("1.0", "end-1c")
        eve.save_catalog(self.current_bank, document)
        saved_index = self.current_entry_index
        self._set_dirty(False)
        self.load_bank(self.current_bank)
        self.entries.selection_clear(0, "end")
        self.entries.selection_set(saved_index)
        self.entries.see(saved_index)
        self.pick_entry(None)
        return "break"

    def show_overflows(self):
        if self.renderer is None or self.current_bank is None:
            messagebox.showinfo("No dialogue bank", "Load a dialogue bank and ISO before scanning."); return
        findings = self.renderer.scan_overflows(self.entries_records, self.substitutions(), box_width=DDS_NET_PROFILE["box_width"], inset_x=DDS_NET_PROFILE["inset_x"], override_index=self.current_entry_index if self.dirty else None, override_text=self.editor.get("1.0", "end-1c") if self.dirty else None)
        self.overflow_entries = {finding["entry"] for finding in findings}; selected = self.current_entry_index
        self.populate_entries(self.overflow_entries)
        if selected is not None: self.entries.selection_set(selected); self.entries.see(selected)
        window = tk.Toplevel(self.root)
        window.title(f"Overflow scan — {self.current_bank.name}")
        window.geometry("1240x440")
        window.attributes("-topmost", False)
        ttk.Label(window, text=f"{len(findings)} flagged row(s); red entries in the dialogue list contain at least one flagged row.", padding=(10, 10, 10, 4)).pack(anchor="w")
        columns = ("entry", "source_line", "box", "row", "cells", "pixels", "text", "reason")
        tree = ttk.Treeview(window, columns=columns, show="headings", selectmode="browse")
        headings = {"entry": "Entry", "source_line": "Source line", "box": "Box", "row": "Row", "cells": "Cells", "pixels": "Pixels", "text": "Rendered text", "reason": "Reason"}
        widths = {"entry": 65, "source_line": 85, "box": 50, "row": 50, "cells": 60, "pixels": 65, "text": 390, "reason": 330}
        for column in columns: tree.heading(column, text=headings[column]); tree.column(column, width=widths[column], anchor="w")
        for finding in findings: tree.insert("", "end", values=tuple(finding[column] for column in columns))
        tree.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        def open_selected(_event=None):
            selection = tree.selection()
            if not selection or not self.ensure_safe_navigation(): return
            entry_index = int(tree.item(selection[0], "values")[0])
            self.entries.selection_clear(0, "end"); self.entries.selection_set(entry_index); self.entries.see(entry_index); self.pick_entry(None)
        tree.bind("<Double-1>", open_selected)
        ttk.Label(window, text="Double-click a row to open its dialogue entry. The table shows its rendered text, source line, box/row, cell count, pixel width, and failure reason.", padding=(10, 0, 10, 10), wraplength=1180).pack(anchor="w")
        self.status.set(f"Overflow scan: {len(findings)} flagged row(s); affected entries are red.")

    def show_awkwardness(self):
        if self.renderer is None or self.current_bank is None:
            messagebox.showinfo("No dialogue bank", "Load a dialogue bank and ISO before scanning."); return
        findings = self.renderer.scan_awkwardness(
            self.entries_records, self.substitutions(),
            box_width=DDS_NET_PROFILE["box_width"], inset_x=DDS_NET_PROFILE["inset_x"],
            override_index=self.current_entry_index if self.dirty else None,
            override_text=self.editor.get("1.0", "end-1c") if self.dirty else None)
        scanned_bank = self.current_bank
        window = tk.Toplevel(self.root)
        window.title(f"Awkwardness scan — {scanned_bank.name}")
        window.geometry("1100x440")
        ttk.Label(window, text=f"{len(findings)} review suggestion(s). Rule-based hints may flag intentional dialogue; no text is changed.", padding=10).pack(anchor="w")
        columns = ("entry", "box", "row", "text", "reason")
        tree = ttk.Treeview(window, columns=columns, show="headings", selectmode="browse")
        for column, width in zip(columns, (60, 45, 45, 330, 560)):
            tree.heading(column, text=column.title()); tree.column(column, width=width, anchor="w")
        for finding in findings:
            tree.insert("", "end", values=tuple(finding[column] for column in columns))
        scrollbar = ttk.Scrollbar(window, orient="vertical", command=tree.yview)
        scrollbar.pack(side="right", fill="y"); tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(fill="both", expand=True, padx=10)
        def open_selected(_event=None):
            selected = tree.selection()
            if not selected: return
            if self.current_bank != scanned_bank:
                messagebox.showinfo("Scan is out of date", "Return to the scanned bank and run the scan again."); return
            entry, box = map(int, tree.item(selected[0], "values")[:2])
            if entry != self.current_entry_index:
                if not self.ensure_safe_navigation(): return
                self.entries.selection_clear(0, "end"); self.entries.selection_set(entry)
                self.entries.see(entry); self.pick_entry(None)
            self.page_index = box - 1; self.render()
        tree.bind("<Double-1>", open_selected)
        ttk.Label(window, text="Double-click to open the entry and box. Includes current unsaved edits. Scan again after editing to refresh suggestions.", padding=10).pack(anchor="w")
        self.status.set(f"Awkwardness scan: {len(findings)} review suggestion(s).")

    def refresh_catalogs(self):
        for context in CONTEXTS: self.populate_catalog(context)

    def populate_catalog(self, context):
        frame = self.readonly_tabs[context]; frame.listing.delete(0, "end"); frame.records = []
        if self.workspace is None: return
        query = self.catalog_search.get().lower()
        for spec in CATALOGS:
            if spec.context != context or spec.filename not in self.workspace.catalogs: continue
            try: records = catalog_records(self.workspace.catalogs[spec.filename], spec)
            except Exception as error: records = [{"en": f"Malformed catalog: {error}"}]
            for index, record in enumerate(records):
                english = str(record.get(spec.english_field, record.get("en", ""))); label = f"{spec.label} {index:04d}  {english}"
                if not query or query in label.lower(): frame.records.append((spec, self.workspace.catalogs[spec.filename], record, index)); frame.listing.insert("end", label[:110])
        if not frame.records: frame.listing.insert("end", "No supported catalogs found in this project.")

    def show_catalog_record(self, context):
        frame = self.readonly_tabs[context]; selected = frame.listing.curselection()
        if not selected or selected[0] >= len(frame.records): return
        spec, path, record, index = frame.records[selected[0]]
        shown = {"catalog": path.name, "label": spec.label, "record": index, **record}
        frame.location_preview.configure(image=""); frame.location_photo = None
        if spec.filename == LOCATION_NAMES and self.renderer is not None:
            try:
                floor = int(frame.location_floor.get()); image, compact, width = self.renderer.render_location(str(record.get("en", "")), floor)
                shown["preview"] = {"floor": floor, "rendered_text": compact, "layout_width": width, "panel_width": width + 16, "panel_left": 390 - width, "text_left": 398 - width, "right_edge": 406}
                frame.location_photo = ImageTk.PhotoImage(image.resize((image.width * 2, image.height * 2), Image.Resampling.NEAREST)); frame.location_preview.configure(image=frame.location_photo)
            except (KeyError, TypeError, ValueError) as error: shown["preview_error"] = str(error)
        elif spec.filename == LOCATION_NAMES: shown["preview"] = "Choose an ISO to render the production type-11 glyphs."
        frame.detail.configure(state="normal"); frame.detail.delete("1.0", "end"); frame.detail.insert("1.0", json.dumps(shown, ensure_ascii=False, indent=2)); frame.detail.configure(state="disabled")
        self.save_navigation()

    def change_tab(self, _event=None):
        if self.restoring_navigation: return
        selected = self.tabs.index("current")
        if selected != self.active_tab and self.active_tab == 0 and not self.ensure_safe_navigation(): self.root.after_idle(lambda: self.tabs.select(self.active_tab)); return
        self.active_tab = selected
        self.save_navigation()
def main():
    root = tk.Tk(); PreviewApp(root); root.mainloop()

if __name__ == "__main__": main()
