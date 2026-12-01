#!/usr/bin/env python3
"""Registry of every translation catalog under `translated/`.

`translated/manifest.json` names each catalog, the schema it follows, the
source asset it targets, and how many records it carries.  The build validates
against it before writing anything, so a catalog that has gone missing, one
that was added without being registered, or one whose record count drifted
fails the build instead of silently changing the ISO.

Regenerate after adding or resizing a catalog:

    python tools/lib/translation_manifest.py --write
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import base_files

REPO_ROOT = base_files.REPO_ROOT
TRANSLATED_DIR = REPO_ROOT / "translated"
MANIFEST_PATH = TRANSLATED_DIR / "manifest.json"
SCHEMA = "translation-manifest/1"

# `sprites/` carries its own manifest and PNG workflow; it is not text.
EXCLUDED_DIRS = {"sprites"}

# The list key holding a catalog's translated records, per catalog.  Catalogs
# with several parallel lists declare the one that defines their coverage.
RECORD_KEYS = {
    "eboot/config.json": "entries",
    "eboot/fixed_messages.json": "entries",
    "eboot/menu_ui.json": "entries",
    "regdata/demon_names.json": "names",
    "regdata/item_help.json": "entries",
    "regdata/menu_help.json": "entries",
    "regdata/service_help.json": "entries",
    "regdata/names_compact.json": "entries",
    "regdata/shop_item_names.json": "entries",
    "ui/battle_results.json": "entries",
    "ui/compendium_status.json": "list_labels",
    "ui/demon_analysis.json": "spells",
    "ui/enemy_comp.json": "entries",
    "ui/location_names.json": "entries",
    "ui/map_confirmation.json": "entries",
    "ui/native_grid.json": "entries",
    "ui/native_name_glyphs.json": "glyphs",
    "ui/overworld_names.json": "entries",
}

# Which retail asset each subtree is encoded into.
TARGET_ASSETS = {"eve": "eve_files", "eboot": "eboot", "regdata": "regdata", "ui": "eboot"}


class ManifestError(ValueError):
    pass


def catalog_files(translated_dir: Path = TRANSLATED_DIR) -> list[Path]:
    """Every text catalog under `translated/`, as paths relative to it."""
    found = []
    for path in sorted(translated_dir.rglob("*")):
        if not path.is_file() or path.suffix not in (".json", ".txt"):
            continue
        relative = path.relative_to(translated_dir)
        # Launcher metadata is configuration, not an in-game text catalog.
        if relative.as_posix() == "launcher_title.json":
            continue
        if relative.parts[0] in EXCLUDED_DIRS or relative.name == MANIFEST_PATH.name:
            continue
        found.append(relative)
    return found


def describe(translated_dir: Path, relative: Path) -> dict:
    """Build one manifest record for a catalog."""
    key = relative.as_posix()
    target = relative.parts[0]
    record: dict[str, object] = {
        "path": key,
        "target": target,
        "source_asset": TARGET_ASSETS.get(target, "eboot"),
    }
    if relative.suffix != ".json":
        raise ManifestError(f"{key}: every catalog is JSON; convert or remove this file")
    document = json.loads((translated_dir / relative).read_text(encoding="utf-8"))
    record_key = "entries" if target == "eve" else RECORD_KEYS.get(key)
    if record_key is None:
        raise ManifestError(f"{key}: no record key declared; add one to RECORD_KEYS")
    if record_key not in document:
        raise ManifestError(f"{key}: declared record key {record_key!r} is absent")
    rows = document[record_key]
    record["schema"] = document.get("schema", f"{relative.stem.replace('_', '-')}/1")
    record["records"] = record_key
    record["count"] = len(rows)
    translated = sum(1 for row in rows
                     if isinstance(row, dict) and str(row.get("en", "")).strip())
    if translated:
        record["translated"] = translated
    return record


def build(translated_dir: Path = TRANSLATED_DIR) -> dict:
    return {
        "schema": SCHEMA,
        "_comment": [
            "Registry of every translation catalog. The build validates against",
            "this before writing: a missing catalog, an unregistered one, or a",
            "changed record count fails the build. Regenerate with",
            "python tools/lib/translation_manifest.py --write",
        ],
        "source_assets": {
            "iso": base_files.KNOWN_ISO_SHA256,
            "eboot": base_files.KNOWN_EBOOT_SHA256,
            "eve_files": base_files.KNOWN_EVE_SHA256,
        },
        "catalogs": [describe(translated_dir, relative)
                     for relative in catalog_files(translated_dir)],
    }


def load(path: Path = MANIFEST_PATH) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema") != SCHEMA:
        raise ManifestError(f"{path}: expected schema {SCHEMA!r}, got {document.get('schema')!r}")
    return document


def validate(translated_dir: Path = TRANSLATED_DIR, path: Path = MANIFEST_PATH) -> dict:
    """Fail loudly on a missing catalog, an unregistered one, or drifted coverage."""
    manifest = load(path)
    declared = {record["path"]: record for record in manifest["catalogs"]}
    present = {relative.as_posix() for relative in catalog_files(translated_dir)}

    missing = sorted(set(declared) - present)
    if missing:
        raise ManifestError(f"catalogs declared in {path.name} but missing: {missing}")
    unregistered = sorted(present - set(declared))
    if unregistered:
        raise ManifestError(
            f"catalogs present but not declared in {path.name}: {unregistered}; "
            "regenerate with python tools/lib/translation_manifest.py --write")

    for name, expected in manifest["source_assets"].items():
        actual = {"iso": base_files.KNOWN_ISO_SHA256,
                  "eboot": base_files.KNOWN_EBOOT_SHA256,
                  "eve_files": base_files.KNOWN_EVE_SHA256}[name]
        if expected != actual:
            raise ManifestError(
                f"{path.name} pins {name} to {expected}, but game_layout.json says {actual}")

    drifted = []
    for key, record in sorted(declared.items()):
        actual = describe(translated_dir, Path(key))
        for field in ("schema", "records", "count"):
            if record.get(field) != actual.get(field):
                drifted.append(f"{key}: {field} {record.get(field)!r} -> {actual.get(field)!r}")
    if drifted:
        raise ManifestError(
            f"catalogs changed shape since {path.name} was generated: {drifted}; "
            "regenerate with python tools/lib/translation_manifest.py --write")

    return {
        "manifest": str(path),
        "catalog_count": len(declared),
        "record_count": sum(record["count"] for record in declared.values()),
        "status": "pass",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="regenerate translated/manifest.json")
    parser.add_argument("--translated-dir", type=Path, default=TRANSLATED_DIR)
    args = parser.parse_args()
    if args.write:
        manifest = build(args.translated_dir)
        MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
                                 encoding="utf-8")
        print(f"{MANIFEST_PATH}: {len(manifest['catalogs'])} catalogs")
        return
    print(json.dumps(validate(args.translated_dir), indent=2))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        main()
    except ManifestError as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(2)
