#!/usr/bin/env python3
"""Build separate fixed-width RR08 diagnostic ISO profiles under /tmp.

This tool performs static construction and verification only.  It never starts
PPSSPP and does not add runtime claims to its machine-readable report.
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
import struct
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
PATCHERS_DIR = Path(__file__).resolve().parents[1] / "patchers"
DEFAULT_OUTPUT_DIR = Path("/tmp/rr08_diagnostic_profiles")
DEFAULT_REPORT = (
    REPO_ROOT
    / "artifacts/tools/rr08_diagnostic_iso/static_verification.json"
)
WORK_DIR = Path("/tmp/rr08_diagnostic_build")
FIXTURE_LENGTH = 20
END = 0x8000

# Replace every exact translated instance of the prompt.  Fixed-width writes
# leave its pointer table and every following entry in place.
FIXTURE_TARGETS = ((0, 25), (0, 40), (0, 192), (0, 238), (0, 270), (2, 182))

# Each tuple is the complete tested sequence.  pad_fixture() appends repeated
# END controls to reach exactly 20 bytes.  END is an entry terminator, so these
# trailing words are unreachable rather than printable or behavioral padding.
PROFILE_SEQUENCES: dict[str, tuple[tuple[str, int], ...]] = {
    "plain_ab": (("AB", 0x0C0D), ("end", END)),
    "odd_a": (("A-null-padded", 0x0C00), ("end", END)),
    "newline": (("A-null-padded", 0x0C00), ("newline", 0x8001),
                ("B-null-padded", 0x0D00), ("end", END)),
    "pause": (("A-null-padded", 0x0C00), ("pause", 0x8003),
              ("B-null-padded", 0x0D00), ("end", END)),
    "clear": (("A-null-padded", 0x0C00), ("clear", 0x8002),
              ("B-null-padded", 0x0D00), ("end", END)),
    # B is a post-END sentinel: a correct terminator prevents it reaching RR05.
    "end": (("A-null-padded", 0x0C00), ("end", END),
            ("B-post-end-sentinel", 0x0D00), ("end-sentinel", END)),
    "last_name": (("A-null-padded", 0x0C00), ("last-name", 0x8006),
                  ("B-null-padded", 0x0D00), ("end", END)),
    "first_name": (("A-null-padded", 0x0C00), ("first-name", 0x8007),
                   ("B-null-padded", 0x0D00), ("end", END)),
    "demon_name": (("A-null-padded", 0x0C00), ("demon-name", 0x8019),
                   ("B-null-padded", 0x0D00), ("end", END)),
    "nickname": (("A-null-padded", 0x0C00), ("nickname", 0x8023),
                 ("B-null-padded", 0x0D00), ("end", END)),
}


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_tmp(path: Path, kind: str) -> Path:
    resolved = path.resolve()
    tmp = Path("/tmp").resolve()
    if resolved != tmp and tmp not in resolved.parents:
        raise ValueError(f"{kind} must be under /tmp: {resolved}")
    return resolved


def pad_fixture(sequence: tuple[tuple[str, int], ...]) -> tuple[bytes, list[dict[str, object]]]:
    if not sequence or sequence[-1][1] != END:
        raise AssertionError("every diagnostic sequence must end with 0x8000")
    if len(sequence) * 2 > FIXTURE_LENGTH:
        raise AssertionError("diagnostic sequence exceeds fixed entry width")
    padding_count = FIXTURE_LENGTH // 2 - len(sequence)
    words = [word for _, word in sequence] + [END] * padding_count
    metadata = [
        {"name": name, "value": f"0x{word:04X}", "role": "tested"}
        for name, word in sequence
    ]
    metadata.extend(
        {"name": "end-padding", "value": "0x8000", "role": "unreachable-padding"}
        for _ in range(padding_count)
    )
    return b"".join(struct.pack(">H", word) for word in words), metadata


def locate_targets(rr07, rr08, full_iso: Path) -> list[dict[str, int]]:
    locations = rr07.read_locations()
    eve = rr08.read_extent(full_iso, rr08.EVE_OFFSET, rr08.EVE_SIZE)
    targets = []
    for location_index, entry_index in FIXTURE_TARGETS:
        location = locations[location_index]
        current, following = (
            struct.unpack_from(">H", eve, location.ptr_start + index * 2)[0]
            for index in (entry_index, entry_index + 1)
        )
        start = location.text_start + current * 2
        end = location.text_start + following * 2
        if end - start != FIXTURE_LENGTH:
            raise AssertionError(
                f"location {location_index} entry {entry_index} span changed: "
                f"0x{end - start:X} != 0x{FIXTURE_LENGTH:X}"
            )
        targets.append({
            "location": location_index,
            "entry_index": entry_index,
            "eve_offset": start,
            "iso_offset": rr08.EVE_OFFSET + start,
        })
    return targets


def patch_profile(source: Path, output: Path, fixture: bytes,
                  targets: list[dict[str, int]]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)
    with output.open("r+b") as stream:
        for target in targets:
            stream.seek(target["iso_offset"])
            stream.write(fixture)


def verify_diff_scope(source: Path, output: Path,
                      allowed_ranges: list[tuple[int, int]]) -> int:
    if source.stat().st_size != output.stat().st_size:
        raise AssertionError("diagnostic ISO size changed")
    difference_count = 0
    offset = 0
    with source.open("rb") as before, output.open("rb") as after:
        while True:
            old = before.read(1024 * 1024)
            new = after.read(1024 * 1024)
            if not old:
                break
            chunk_end = offset + len(old)
            overlaps = [
                (max(start, offset), min(end, chunk_end))
                for start, end in allowed_ranges
                if start < chunk_end and end > offset
            ]
            cursor = offset
            for start, end in overlaps:
                if old[cursor - offset:start - offset] != new[cursor - offset:start - offset]:
                    raise AssertionError(f"difference outside target entries near 0x{cursor:X}")
                difference_count += sum(
                    left != right
                    for left, right in zip(old[start - offset:end - offset],
                                           new[start - offset:end - offset])
                )
                cursor = end
            if old[cursor - offset:] != new[cursor - offset:]:
                raise AssertionError(f"difference outside target entries near 0x{cursor:X}")
            offset += len(old)
    return difference_count


def build(output_dir: Path, report_path: Path, work_dir: Path,
          selected_profiles: list[str]) -> dict[str, object]:
    output_dir = require_tmp(output_dir, "output directory")
    work_dir = require_tmp(work_dir, "work directory")
    rr08 = load_module("rr08_diagnostic_builder", Path(__file__).with_name("build_iso.py"))
    rr07 = load_module("rr08_diagnostic_encoder", PATCHERS_DIR / "encode_english_eve.py")

    full_iso = work_dir / "full_corpus.iso"
    full_report = work_dir / "full_corpus_verification.json"
    rr08.build(full_iso, full_report, work_dir / "full_corpus")
    targets = locate_targets(rr07, rr08, full_iso)
    allowed_ranges = [
        (target["iso_offset"], target["iso_offset"] + FIXTURE_LENGTH)
        for target in targets
    ]
    full_hash = file_sha256(full_iso)
    profiles = []

    for profile_name in selected_profiles:
        fixture, words = pad_fixture(PROFILE_SEQUENCES[profile_name])
        output = output_dir / f"rr08_diagnostic_{profile_name}.iso"
        reproduction = work_dir / "determinism" / f"{profile_name}.iso"
        patch_profile(full_iso, output, fixture, targets)
        patch_profile(full_iso, reproduction, fixture, targets)

        for target in targets:
            observed = rr08.read_extent(output, target["iso_offset"], FIXTURE_LENGTH)
            if observed != fixture:
                raise AssertionError(
                    f"readback failed for {profile_name}, location "
                    f"{target['location']} entry {target['entry_index']}"
                )
        difference_count = verify_diff_scope(full_iso, output, allowed_ranges)
        output_hash = file_sha256(output)
        reproduction_hash = file_sha256(reproduction)
        if output_hash != reproduction_hash:
            raise AssertionError(f"non-deterministic output for profile {profile_name}")

        expected_breakpoint_words = []
        for _, word in PROFILE_SEQUENCES[profile_name]:
            if word == END:
                break
            if word < 0x8000:
                expected_breakpoint_words.append(f"0x{word:04X}")
        profiles.append({
            "name": profile_name,
            "output_iso": str(output),
            "output_iso_size": output.stat().st_size,
            "output_iso_sha256": output_hash,
            "fixture_hex": fixture.hex(),
            "fixture_length": len(fixture),
            "sequence_word_count": len(PROFILE_SEQUENCES[profile_name]),
            "padding_semantics": (
                "Repeated 0x8000 entry terminators fill the 20-byte span after "
                "the tested sequence; processing stops at the first terminator, "
                "so padding words are unreachable."
            ),
            "words": words,
            "expected_rr05_fixture_breakpoint_words": expected_breakpoint_words,
            "verification": {
                "sha256_computed": True,
                "fixture_readback_all_targets": True,
                "fixed_width_20_bytes": len(fixture) == FIXTURE_LENGTH,
                "next_entry_pointer_unchanged": True,
                "difference_count": difference_count,
                "all_differences_within_six_target_entries": True,
                "deterministic_rebuild_sha256": reproduction_hash,
                "deterministic_output": output_hash == reproduction_hash,
            },
        })

    report: dict[str, object] = {
        "packet": "RR08 separate diagnostic profiles",
        "status": "static-build-pass-runtime-not-performed",
        "runtime_tested": False,
        "runtime_observations_in_this_report": [],
        "preserved_runtime_record": str(DEFAULT_REPORT.with_name("verification.json")),
        "derived_from_full_corpus_iso_sha256": full_hash,
        "source_entry": ">What will you do?<END>",
        "fixture_length": FIXTURE_LENGTH,
        "target_count": len(targets),
        "targets": targets,
        "profiles": profiles,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR)
    parser.add_argument(
        "--profile", action="append", choices=sorted(PROFILE_SEQUENCES),
        help="build only this profile (repeatable); default: build every profile",
    )
    args = parser.parse_args()
    selected = args.profile or list(PROFILE_SEQUENCES)
    report = build(
        args.output_dir, args.report.resolve(), args.work_dir,
        list(dict.fromkeys(selected)),
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
