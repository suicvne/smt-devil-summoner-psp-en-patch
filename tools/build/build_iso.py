#!/usr/bin/env python3
"""Build and statically verify the RR08 integration ISO under /tmp.

This intentionally does not launch PPSSPP.  Runtime results require a human
session covering all four categories listed in PACKETS.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace


import argparse
import hashlib
import importlib.util
import json
import shutil
import sys
from text_width_checks import report_pixel_overflows
from pathlib import Path
import base_files
import release
import translation_manifest
import launcher_title


REPO_ROOT = Path(__file__).resolve().parents[2]
PATCHERS_DIR = Path(__file__).resolve().parents[1] / "patchers"
BASE_ISO = base_files.BASE_ISO
SOURCE_EBOOT = base_files.SOURCE_EBOOT
TRANSLATED_DIR = REPO_ROOT / "translated"
BUILD_OUT = REPO_ROOT / "build-out"
OUTPUT_ISO = BUILD_OUT / "smtds-en.iso"
WORK_DIR = BUILD_OUT / "work"
REPORT = REPO_ROOT / "artifacts/tools/rr08_iso_build/verification.json"

KNOWN_ISO_SHA256 = base_files.KNOWN_ISO_SHA256
KNOWN_EBOOT_SHA256 = base_files.KNOWN_EBOOT_SHA256

# Extents the build may rewrite; everything outside them is verified unchanged.
EBOOT_OFFSET, EBOOT_SIZE = base_files.extent("eboot")
EVE_OFFSET, EVE_SIZE = base_files.extent("eve")
DATAPACK_OFFSET, DATAPACK_SIZE = base_files.extent("datapack")
REGDATA_OFFSET, REGDATA_SIZE = base_files.extent("regdata")
STATUSW_OFFSET, STATUSW_SIZE = base_files.extent("statusw")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read_extent(path: Path, offset: int, size: int) -> bytes:
    with path.open("rb") as stream:
        stream.seek(offset)
        data = stream.read(size)
    if len(data) != size:
        raise ValueError(f"short extent at 0x{offset:X}: {len(data)} != {size}")
    return data


def write_extent(path: Path, offset: int, data: bytes) -> None:
    with path.open("r+b") as stream:
        stream.seek(offset)
        stream.write(data)


def region_hashes(path: Path, boundaries: list[int]) -> list[dict[str, object]]:
    result = []
    with path.open("rb") as stream:
        for start, end in zip(boundaries, boundaries[1:]):
            stream.seek(start)
            data = stream.read(end - start)
            result.append({"start": start, "end_exclusive": end, "sha256": sha256(data)})
    return result


def build(output_iso: Path, report_path: Path, work_dir: Path,
          sprites_dir: Path = TRANSLATED_DIR / "sprites",
          title: str | None = None) -> dict[str, object]:
    if output_iso.exists():
        raise FileExistsError(f"refusing to overwrite existing candidate: {output_iso}")
    # Validate the translation registry before touching any asset, so a missing,
    # unregistered or resized catalog fails here rather than mid-write.
    manifest_report = translation_manifest.validate(TRANSLATED_DIR)
    if file_sha256(BASE_ISO) != KNOWN_ISO_SHA256:
        raise ValueError("base ISO SHA-256 does not match the confirmed JP image")
    if file_sha256(SOURCE_EBOOT) != KNOWN_EBOOT_SHA256:
        raise ValueError("source EBOOT SHA-256 does not match the confirmed JP ELF")

    title_writes, title_report = launcher_title.apply(BASE_ISO, title=title)

    iso_size = BASE_ISO.stat().st_size
    extents = [
        ("eboot", EBOOT_OFFSET, EBOOT_SIZE),
        ("eve", EVE_OFFSET, EVE_SIZE),
        ("datapack", DATAPACK_OFFSET, DATAPACK_SIZE),
        ("regdata", REGDATA_OFFSET, REGDATA_SIZE),
        ("statusw", STATUSW_OFFSET, STATUSW_SIZE),
    ]
    for name, offset, size in extents:
        if offset + size > iso_size:
            raise ValueError(f"{name} extent exceeds ISO size")

    work_dir.mkdir(parents=True, exist_ok=True)
    rr04 = load_module("rr08_rr04", PATCHERS_DIR / "inject_type8_glyphs.py")
    rr04b = load_module("rr08_rr04b", PATCHERS_DIR / "inject_type11_glyphs.py")
    rr_options = load_module("rr08_rr_options", PATCHERS_DIR / "patch_general_options_reroute.py")
    rr07 = load_module("rr08_rr07", PATCHERS_DIR / "encode_english_eve.py")
    rr_fixedmsg = load_module("rr08_fixedmsg", PATCHERS_DIR / "patch_eboot_fixed_messages.py")
    rr12 = load_module("rr08_rr12", PATCHERS_DIR / "patch_demon_name_reroute.py")
    rr_menu = load_module("rr08_menu", PATCHERS_DIR / "patch_eboot_menu_region.py")
    rr_help = load_module("rr08_menu_help", PATCHERS_DIR / "patch_menu_help.py")
    rr_grid = load_module("rr08_native_grid", PATCHERS_DIR / "patch_native_grid.py")
    rr_config = load_module("rr08_config", PATCHERS_DIR / "patch_config_text.py")

    source_datapack = work_dir / "datapack_source.bin"
    source_datapack.write_bytes(read_extent(BASE_ISO, DATAPACK_OFFSET, DATAPACK_SIZE))
    # RR04: inject type-8 punctuation glyphs into section_0008
    dp_after_rr04 = work_dir / "datapack_after_rr04.bin"
    rr04_report = rr04.inject(source_datapack, dp_after_rr04, work_dir / "rr04_verification")
    # RR04b: inject type-11 punctuation glyphs into section_0009
    patched_datapack = work_dir / "datapack_patched.bin"
    rr04b_report = rr04b.inject(dp_after_rr04, patched_datapack, work_dir / "rr04b_verification")
    import patch_dialogue_reroute as font_metrics
    with __import__('tempfile').TemporaryDirectory(prefix='rr_metrics_verify_') as temp:
        sections = Path(temp)
        rr04b.archive.extract(patched_datapack, sections)
        if sha256((sections / 'section_0009.mig').read_bytes()) != font_metrics.METRICS_SOURCE['section9_sha256']:
            raise ValueError('patched atlas differs from the measured Latin metrics; remeasure before building')
    datapack = patched_datapack.read_bytes()
    if len(datapack) != DATAPACK_SIZE:
        raise AssertionError("patched datapack size changed")

    source_eboot = SOURCE_EBOOT.read_bytes()
    eboot, _, reroute_checks = rr_options.apply_patch(source_eboot)
    if len(eboot) != EBOOT_SIZE:
        raise AssertionError("patched EBOOT size changed")
    patched_eboot = work_dir / "eboot_rr0506_general_options.bin"
    patched_eboot.write_bytes(eboot)

    fixedmsg_translation = TRANSLATED_DIR / "eboot/fixed_messages.json"
    fixedmsg_entries = rr_fixedmsg.parse_translation_file(fixedmsg_translation)
    if set(fixedmsg_entries) != set(range(rr_fixedmsg.RECORD_COUNT)):
        raise ValueError("the build requires all 113 fixed-message translations (0x00..0x70)")
    if any(text == rr_fixedmsg.STUB_TEXT for text in fixedmsg_entries.values()):
        raise ValueError("placeholder fixed messages are not allowed in the integration build")
    eboot, fixedmsg_log = rr_fixedmsg.apply_patch(eboot, fixedmsg_entries)
    fixedmsg_checks = rr_fixedmsg.verify_records(eboot, fixedmsg_log)
    if len(eboot) != EBOOT_SIZE:
        raise AssertionError("fixed-message patch changed EBOOT size")
    regdata = read_extent(BASE_ISO, rr12.names.REGDATA_OFFSET, rr12.names.REGDATA_SIZE)
    eboot, rr12_report = rr12.apply_patch(eboot, source_eboot, regdata)
    eboot, menu_report = rr_menu.apply_patch(eboot, source_eboot)
    source_regdata = regdata
    eboot, regdata, help_report = rr_help.apply_patch(eboot, source_eboot, regdata)
    eboot, grid_report = rr_grid.apply_patch(eboot, source_eboot)
    eboot, config_report = rr_config.apply_patch(eboot, source_eboot)
    import patch_shop_item_names as rr_shop_names
    eboot, shop_names_report = rr_shop_names.apply_patch(eboot, source_eboot, source_regdata)
    import patch_inventory_names
    eboot, inventory_names_report = patch_inventory_names.apply_patch(eboot, source_eboot, source_regdata)
    import patch_location_names
    eboot, location_report = patch_location_names.apply_patch(eboot, source_eboot)
    import patch_overworld_names
    eboot, overworld_report = patch_overworld_names.apply_patch(eboot, source_eboot)
    import patch_battle_results
    eboot, results_report = patch_battle_results.apply_patch(eboot, source_eboot, source_regdata)
    import patch_enemy_comp, patch_auto_equip
    eboot, regdata, comp_report = patch_enemy_comp.apply_patch(eboot, source_eboot, regdata, source_regdata)
    eboot, auto_equip_report = patch_auto_equip.apply_patch(eboot, source_eboot, source_regdata)
    import patch_map_confirmation
    eboot, map_confirmation_report = patch_map_confirmation.apply_patch(eboot, source_eboot)
    import patch_demon_analysis
    eboot, regdata, analysis_report = patch_demon_analysis.apply_patch(eboot, source_eboot, regdata, source_regdata)
    import patch_selection_lists, patch_goumaden_layout
    eboot, selection_report = patch_selection_lists.apply_patch(eboot, source_eboot, source_regdata)
    eboot, goumaden_report = patch_goumaden_layout.apply_patch(eboot, source_eboot)
    # Last EBOOT stage: guards detect any earlier overlap with native frame code.
    import patch_frame_type4
    eboot, frame_eboot_report = patch_frame_type4.apply_patch(eboot, source_eboot)
    import overworld_integrity
    overworld_integrity_report = overworld_integrity.verify(eboot, source_eboot)
    (work_dir / "regdata_patched.bin").write_bytes(regdata)
    patched_eboot_full = work_dir / "eboot_full.bin"
    patched_eboot_full.write_bytes(eboot)

    source_eve = read_extent(BASE_ISO, EVE_OFFSET, EVE_SIZE)
    eve = source_eve
    locations = rr07.read_locations()
    translation_files = rr07.catalog_paths(TRANSLATED_DIR)
    if len(translation_files) != len(locations) or len(locations) != 21:
        raise ValueError(f"expected 21 dialogue catalogs and locations, got {len(translation_files)} and {len(locations)}")
    encoded_locations = []
    dispatch_words = {"packed_printable": 0, "controls": 0, "invalid": 0}
    for input_path in translation_files:
        index, entries, encoded, stats = rr07.encode_file(input_path)
        for entry_index, blob in enumerate(encoded):
            for offset in range(0, len(blob), 2):
                high, low = blob[offset], blob[offset + 1]
                word = (high << 8) | low
                if word >= 0x8000:
                    dispatch_words["controls"] += 1
                elif (1 <= high <= 0x5F or high == 0x60) and (low == 0 or 1 <= low <= 0x5F or low == 0x60):
                    dispatch_words["packed_printable"] += 1
                else:
                    dispatch_words["invalid"] += 1
                    raise AssertionError(
                        f"RR07 dispatch ambiguity in {input_path}, entry {entry_index}, "
                        f"byte 0x{offset:X}: 0x{word:04X}"
                    )
        eve, payload_size = rr07.patch_location(eve, locations[index], entries, encoded)
        encoded_locations.append({
            "location": index,
            "input": str(input_path),
            "input_sha256": file_sha256(input_path),
            "entries": len(entries),
            "payload_size": payload_size,
            "capacity": locations[index].capacity,
            "statistics": stats,
        })
    if len(eve) != EVE_SIZE:
        raise AssertionError("patched EVE size changed")
    patched_eve = work_dir / "eve_patched.bin"
    # Sprite edits are the final content stage, after all dialogue/UI/font
    # patches. Unedited PNGs cannot replace freshly generated text/font data.
    rr_sprites = load_module("rr08_sprites", PATCHERS_DIR / "sprite_pipeline.py")
    title_sources, title_extents = rr_sprites.read_sources(BASE_ISO)
    title_extent = title_extents["datatit"]
    source_statusw = read_extent(BASE_ISO, STATUSW_OFFSET, STATUSW_SIZE)
    archives, sprite_report = rr_sprites.apply(
        {"datapack": datapack, "eve_files": eve, "statusw": source_statusw,
         "datatit": title_sources["datatit"]}, sprites_dir)
    datapack, eve, statusw = (archives[name] for name in ("datapack", "eve_files", "statusw"))
    section9 = next(blob for index, _, blob in rr_sprites.sections(datapack) if index == 9)
    if sha256(section9) != font_metrics.METRICS_SOURCE['section9_sha256']:
        raise ValueError('sprite edit changes the measured font atlas; update its metrics before building')
    patched_datapack.write_bytes(datapack)
    patched_eve.write_bytes(eve)
    (work_dir / "statusw_patched.bin").write_bytes(statusw)

    launcher_writes, launcher_report = rr_sprites.launcher_images.apply(BASE_ISO, sprites_dir/'launcher')
    extra_writes = [(title_extent['offset'], archives['datatit']), *launcher_writes, *title_writes]
    frame_layout = base_files.LAYOUT['frame_type4']
    frame_source = read_extent(BASE_ISO, int(frame_layout['source_offset'], 0),
                               int(frame_layout['source_size'], 0))
    frame, frame_report = patch_frame_type4.build_archive(frame_source)
    (work_dir / 'frame_type4.bin').write_bytes(frame)
    frame_writes, frame_iso_report = patch_frame_type4.plan_iso_writes(
        BASE_ISO, frame, [(off, off + size) for _, off, size in extents]
        + [(off, off + len(data)) for off, data in extra_writes])
    extra_writes.extend(frame_writes)
    frame_report.update(eboot=frame_eboot_report, iso=frame_iso_report)
    for offset, data in extra_writes:
        if offset < 0 or offset + len(data) > iso_size:
            raise ValueError('extra write exceeds ISO bounds')
    allowed = [(offset, offset + size) for _, offset, size in extents]
    allowed += [(offset, offset + len(data)) for offset, data in extra_writes]
    allowed.sort()
    if any(a[1] > b[0] for a, b in zip(allowed, allowed[1:])):
        raise ValueError('overlapping ISO patch extents')
    # Names for the release note: the five main extents plus every extra write.
    region_names = {offset: name for name, offset, _ in extents}
    region_names[title_extent["offset"]] = "datatit"
    for offset, _ in launcher_writes:
        region_names.setdefault(offset, "launcher")
    for offset, _ in title_writes:
        region_names[offset] = "param_sfo"
    region_names[frame_writes[0][0]] = 'frame_type4'
    region_names[frame_writes[1][0]] = 'frame_directory_record'
    boundaries = sorted({0, iso_size, *(value for extent in allowed for value in extent)})
    base_regions = region_hashes(BASE_ISO, boundaries)
    output_iso.parent.mkdir(parents=True, exist_ok=True)
    if output_iso.resolve() == BASE_ISO.resolve():
        raise ValueError("refusing to modify the source ISO in place")
    shutil.copyfile(BASE_ISO, output_iso)
    write_extent(output_iso, EBOOT_OFFSET, eboot)
    write_extent(output_iso, EVE_OFFSET, eve)
    write_extent(output_iso, DATAPACK_OFFSET, datapack)
    write_extent(output_iso, REGDATA_OFFSET, regdata)
    write_extent(output_iso, STATUSW_OFFSET, statusw)

    for offset, data in extra_writes:
        write_extent(output_iso, offset, data)
        if read_extent(output_iso, offset, len(data)) != data:
            raise AssertionError('extra write verification failed')

    if output_iso.stat().st_size != iso_size:
        raise AssertionError("output ISO size changed")
    if read_extent(output_iso, EBOOT_OFFSET, EBOOT_SIZE) != eboot:
        raise AssertionError("EBOOT extent verification failed")
    if read_extent(output_iso, EVE_OFFSET, EVE_SIZE) != eve:
        raise AssertionError("EVE extent verification failed")
    if read_extent(output_iso, DATAPACK_OFFSET, DATAPACK_SIZE) != datapack:
        raise AssertionError("datapack extent verification failed")
    if len(regdata) != REGDATA_SIZE or read_extent(output_iso, REGDATA_OFFSET, REGDATA_SIZE) != regdata:
        raise AssertionError("regdata extent verification failed")
    if len(statusw) != STATUSW_SIZE or read_extent(output_iso, STATUSW_OFFSET, STATUSW_SIZE) != statusw:
        raise AssertionError("statusw extent verification failed")
    frame_report['iso_verification'] = patch_frame_type4.verify_iso(
        BASE_ISO, output_iso, frame, launcher_report.get('relocated_assets', ()))
    output_regions = region_hashes(output_iso, boundaries)
    patched_region_indexes = {i for i, (start, end) in enumerate(zip(boundaries, boundaries[1:]))
                              if any(lo <= start and end <= hi for lo, hi in allowed)}
    for index, (old, new) in enumerate(zip(base_regions, output_regions)):
        if index not in patched_region_indexes and old["sha256"] != new["sha256"]:
            raise AssertionError(f"ISO changed outside declared extents in region {index}")

    fixture = rr07.DEFAULT_EVE.read_bytes()
    fixture_differences = [i for i, (a, b) in enumerate(zip(source_eve, fixture)) if a != b]
    report: dict[str, object] = {
        "frame_type4": frame_report,
        "shop_item_names": shop_names_report,
        "inventory_names": inventory_names_report,
        "location_names": location_report,
        "overworld_names": overworld_report,
        "overworld_integrity": overworld_integrity_report,
        "battle_results": results_report,
        "enemy_comp": comp_report,
        "auto_equip": auto_equip_report,
        "map_confirmation": map_confirmation_report,
        "demon_analysis": analysis_report,
        "selection_lists": selection_report,
        "goumaden_layout": goumaden_report,
        "packet": "RR08",
        "status": "static-build-pass-runtime-pending",
        "base_iso": str(BASE_ISO),
        "base_iso_size": iso_size,
        "base_iso_sha256": KNOWN_ISO_SHA256,
        "output_iso": str(output_iso),
        "output_iso_size": output_iso.stat().st_size,
        "output_iso_sha256": file_sha256(output_iso),
        "runtime_tested": False,
        "runtime_categories": {
            "main_npc_dialogue": "pending-human-ppsspp",
            "general_dialogue_options": "pending-human-ppsspp",
            "battle_dialogue": "pending-human-ppsspp",
            "demon_negotiation_speech": "pending-human-ppsspp",
            "demon_negotiation_choices": "pending-human-ppsspp",
        },
        "sprites": sprite_report,
        "launcher_images": launcher_report,
        "launcher_title": title_report,
        "extents": {
            "datatit": {**title_extent, "source_sha256": sha256(title_sources['datatit']),
                        "patched_sha256": sha256(archives['datatit'])},
            "statusw": {"offset": STATUSW_OFFSET, "size": STATUSW_SIZE,
                        "source_sha256": sha256(source_statusw), "patched_sha256": sha256(statusw)},
            "eboot": {"offset": EBOOT_OFFSET, "size": EBOOT_SIZE, "source_iso_magic": read_extent(BASE_ISO, EBOOT_OFFSET, 4).hex(), "patched_magic": eboot[:4].hex(), "sha256": sha256(eboot)},
            "eve_files": {"offset": EVE_OFFSET, "lbn": 0x5B50, "size": EVE_SIZE, "source_sha256": sha256(source_eve), "patched_sha256": sha256(eve)},
            "regdata": {"offset": REGDATA_OFFSET, "size": REGDATA_SIZE, "source_sha256": sha256(source_regdata), "patched_sha256": sha256(regdata)},
            "datapack": {"offset": DATAPACK_OFFSET, "lbn": 0xC980, "size": DATAPACK_SIZE, "source_sha256": sha256(source_datapack.read_bytes()), "patched_sha256": sha256(datapack)},
        },
        "eve_source_policy": {
            "used": "base ISO extent",
            "rr07_fixture_sha256": sha256(fixture),
            "base_iso_extent_sha256": sha256(source_eve),
            "difference_count": len(fixture_differences),
            "first_difference": fixture_differences[0] if fixture_differences else None,
            "last_difference": fixture_differences[-1] if fixture_differences else None,
            "reason": "avoid importing unrelated pre-existing fixture changes into the RR08 ISO",
        },
        "translation_manifest": manifest_report,
        "encoded_locations": encoded_locations,
        "rr07_dispatch_discriminator": {
            **dispatch_words,
            "status": "pass" if dispatch_words["invalid"] == 0 else "fail",
            "rule": "controls are >=0x8000; every normal RR07 printable has high byte 1..95 and low byte 0 or 1..95",
        },
        "rr04": {"status": "pass", "changed_pixels": rr04_report["changed_pixels"]},
        "rr0506_general_options": {"verification": reroute_checks},
        "rr12_demon_names": rr12_report,
        "menu_ui": menu_report,
        "menu_help": help_report,
        "native_grid": grid_report,
        "config_text": config_report,
        "fixed_message_patch": {
            "translation": str(fixedmsg_translation),
            "record_count": len(fixedmsg_log),
            "stub_count": sum(entry["stub"] for entry in fixedmsg_log),
            "complete_table_coverage": len(fixedmsg_log) == rr_fixedmsg.RECORD_COUNT,
            "records": fixedmsg_log,
            "checks": fixedmsg_checks,
        },
        "outside_extent_regions_byte_identical": True,
        "changed_extents": release.changed_extents(base_regions, output_regions, region_names),
        "base_region_hashes": base_regions,
        "output_region_hashes": output_regions,
        "warning": "The base ISO EBOOT extent starts with ~PSP while the injected reroute image is a decrypted ELF. PPSSPP boot compatibility is not established by static verification.",
    }
    import audit_name_coverage
    name_coverage = audit_name_coverage.audit(source_regdata, eboot, regdata)
    audit_name_coverage.write_report(name_coverage, report_path.parent)
    report['name_coverage'] = dict(counts=name_coverage['counts'], report=str(report_path.parent/'name_coverage.json'))
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT_ISO)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR)
    parser.add_argument("--sprites-dir", type=Path, default=TRANSLATED_DIR / "sprites",
                        help="user PNG edits, applied after text (default: translated/sprites)")
    parser.add_argument("--title", help="override translated/launcher_title.json display title")
    parser.add_argument("--allow-pixel-overflow", action="store_true",
                        help="test candidate only: report visual overflows; retain all storage/safety guards")
    parser.add_argument("--pixel-overflow-baseline", type=Path, help="allow only the exact 21 exceptions in this prior verification report")
    parser.add_argument("--xdelta", type=Path,
                        help="patch path (default: alongside the ISO, .xdelta)")
    parser.add_argument("--no-xdelta", action="store_true",
                        help="build the ISO only; skip the distributable patch")
    parser.add_argument("--release-note", type=Path,
                        help="release note path (default: alongside the ISO, -release.json)")
    args = parser.parse_args()
    baseline = None
    if args.pixel_overflow_baseline:
        baseline = json.loads(args.pixel_overflow_baseline.read_text())["pixel_overflows"]
        if len(baseline) != 21:
            raise ValueError("expected exactly 21 documented baseline exceptions")
        args.allow_pixel_overflow = True
    if args.allow_pixel_overflow:
        with report_pixel_overflows(allowed=baseline) as overflows:
            report = build(args.output.resolve(), args.report.resolve(), args.work_dir.resolve(), args.sprites_dir.resolve(), title=args.title)
        if baseline is not None and overflows != baseline:
            raise ValueError('baseline overflow exceptions changed')
        report['pixel_overflows'] = overflows
        if baseline is not None:
            report['pixel_overflow_baseline'] = str(args.pixel_overflow_baseline.resolve())
        report['status'] = 'static-build-pass-known-pixel-overflows-runtime-pending'
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    else:
        report = build(args.output.resolve(), args.report.resolve(), args.work_dir.resolve(), args.sprites_dir.resolve(), title=args.title)
    output_iso = args.output.resolve()
    patch = None
    if not args.no_xdelta:
        patch_path = (args.xdelta.resolve() if args.xdelta
                      else output_iso.with_suffix(".xdelta"))
        # write_patch decodes its own output and refuses to return an
        # unverified patch, so reaching this line means it applies cleanly.
        patch = release.write_patch(BASE_ISO, output_iso, patch_path)

    note_path = (args.release_note.resolve() if args.release_note
                 else output_iso.with_name(output_iso.stem + "-release.json"))
    note = release.write_release_note(
        note_path,
        base_iso=BASE_ISO, base_sha256=report["base_iso_sha256"],
        output_iso=output_iso, output_sha256=report["output_iso_sha256"],
        manifest_path=translation_manifest.MANIFEST_PATH,
        extents=report["changed_extents"], patch=patch)

    print(json.dumps({
        "status": report["status"],
        "output_iso": report["output_iso"],
        "output_iso_sha256": report["output_iso_sha256"],
        "changed_extents": [extent["name"] for extent in report["changed_extents"]],
        "patch": patch["patch"] if patch else None,
        "patch_size": patch["patch_size"] if patch else None,
        "patch_round_trip": patch["round_trip"]["status"] if patch else "skipped",
        "release_note": str(note_path),
        "report": str(args.report.resolve()),
    }, indent=2))


if __name__ == "__main__":
    main()
