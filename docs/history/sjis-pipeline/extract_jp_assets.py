#!/usr/bin/env python3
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
import argparse
import subprocess
import shutil
import os
from pathlib import Path

def run_cmd(cmd, description):
    print(f"Running: {description}")
    print(f"Command: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error: {result.stderr}")
        raise RuntimeError(f"Command failed: {description}")
    return result.stdout

def main():
    parser = argparse.ArgumentParser(description="Extract JP assets from SMT Devil Summoner ISO")
    parser.add_argument("--iso", type=Path, required=True, help="Path to the source JP ISO")
    parser.add_argument("--out-dir", type=Path, default=Path("JPtoEN/extracted"), help="Output directory")
    parser.add_argument("--skip-sprites", action="store_true", help="Skip sprite extraction")
    args = parser.parse_args()

    out_dir = args.out_dir
    temp_dir = out_dir / "tmp"
    
    # Ensure directories exist
    (out_dir / "text/eve_files").mkdir(parents=True, exist_ok=True)
    (out_dir / "text/regdata").mkdir(parents=True, exist_ok=True)
    (out_dir / "text/ULJM05053_EBOOT").mkdir(parents=True, exist_ok=True)
    (out_dir / "sprites/eve_files").mkdir(parents=True, exist_ok=True)
    (out_dir / "sprites/datapack").mkdir(parents=True, exist_ok=True)
    (out_dir / "sprites/statusw").mkdir(parents=True, exist_ok=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    try:
        # 1. Extract working copies using iso9660.py
        print("--- Phase 1: Extracting assets from ISO ---")
        iso9660 = Path("JPtoEN/iso9660.py")
        
        # Files to extract
        files_to_extract = [
            ("/PSP_GAME/USRDIR/flwdat/eve_files.bin", temp_dir / "eve_files.bin"),
            ("/PSP_GAME/USRDIR/regdata.bin", temp_dir / "regdata.bin"),
            ("/PSP_GAME/USRDIR/datapack.bin", temp_dir / "datapack.bin"),
            ("/PSP_GAME/USRDIR/statusw.bin", temp_dir / "statusw.bin"),
        ]

        for iso_path, local_path in files_to_extract:
            run_cmd([
                "python3", str(iso9660), "extract", str(args.iso), iso_path, str(local_path)
            ], f"Extracting {iso_path}")

        # 2. Dump JP dialogue text
        print("--- Phase 2: Dumping JP dialogue text ---")
        run_cmd([
            "python3", "tools/extract_eve_text.py", 
            "--in-file", str(temp_dir / "eve_files.bin"),
            "--out-dir", str(out_dir / "text/eve_files")
        ], "Extracting eve_files text")

        # 3. Dump JP regdata names
        print("--- Phase 3: Dumping JP regdata names ---")
        run_cmd([
            "python3", "tools/extract_regdata_names.py",
            "--in-file", str(temp_dir / "regdata.bin"),
            "--out", str(out_dir / "text/regdata/regdata_names.txt")
        ], "Extracting regdata names")

        # 4. Dump JP EBOOT menu region
        print("--- Phase 4: Dumping JP EBOOT menu region ---")
        # The plan says: tools/extract_eboot_text.py --in-file iso/ULJM05053_EBOOT.BIN --range 0x1C1400-0x1C3F00 --out JPtoEN/extracted/text/ULJM05053_EBOOT/eboot_menu_region.txt
        # Note: The plan mentions 'iso/ULJM05053_EBOOT.BIN'. Let's check if that file exists.
        eboot_path = Path("iso/ULJM05053_EBOOT.BIN")
        if not eboot_path.exists():
            # Try to find it in the current directory if it's not in iso/
            eboot_path = Path("ULJM05053_EBOOT.BIN")
            if not eboot_path.exists():
                print(f"Warning: EBOOT not found at {eboot_path}")
            else:
                eboot_path = Path("ULJM05053_EBOOT.BIN")

        run_cmd([
            "python3", "tools/extract_eboot_text.py",
            "--in-file", str(eboot_path),
            "--range", "0x1C1400-0x1C3F00",
            "--out", str(out_dir / "text/ULJM05053_EBOOT/eboot_menu_region.txt")
        ], "Extracting EBOOT menu text")

        if not args.skip_sprites:
            # 5. Extract section 5 and 6 of eve_files.bin
            print("--- Phase 5: Extracting eve_files sections ---")
            archive_py = Path("scripts/archive.py")
            eve_sections_dir = temp_dir / "eve_files_sections"
            eve_sections_dir.mkdir(parents=True, exist_ok=True)
            
            run_cmd([
                "python3", str(archive_py), "extract", str(temp_dir / "eve_files.bin"), str(eve_sections_dir)
            ], "Extracting eve_files sections")
            
            shutil.copy2(eve_sections_dir / "section_0005.bin", out_dir / "sprites/eve_files/section_0005.bin")
            shutil.copy2(eve_sections_dir / "section_0006.bin", out_dir / "sprites/eve_files/section_0006.bin")

            # 5b. Visualize section_0005 font
            run_cmd([
                "python3", "tools/visualize_eve_font.py",
                "--in-sec5", str(out_dir / "sprites/eve_files/section_0005.bin"),
                "--in-sec6", str(out_dir / "sprites/eve_files/section_0006.bin"),
                "--out-png", str(out_dir / "sprites/eve_files/section_0005.png")
            ], "Visualizing section_0005 font")

            # 6. Decode datapack.bin glyph atlas pages to PNG
            print("--- Phase 6: Decoding datapack glyph atlas ---")
            datapack_sections_dir = temp_dir / "datapack_sections"
            datapack_sections_dir.mkdir(parents=True, exist_ok=True)
            
            run_cmd([
                "python3", str(archive_py), "extract", str(temp_dir / "datapack.bin"), str(datapack_sections_dir)
            ], "Extracting datapack sections")

            mig_py = Path("scripts/mig.py")
            for sec in ["0007", "0008", "0009", "0010", "0011", "0012", "0013", "0014", "0015"]:
                mig_file = datapack_sections_dir / f"section_{sec}.mig"
                if mig_file.exists():
                    run_cmd([
                        "python3", str(mig_py), "decode", str(mig_file),
                        str(out_dir / "sprites/datapack" / f"section_{sec}.png")
                    ], f"Decoding datapack section {sec}")

            # 7. Decode statusw.bin MIG sections to PNG
            print("--- Phase 7: Decoding statusw.bin sections ---")
            statusw_sections_dir = temp_dir / "statusw_sections"
            statusw_sections_dir.mkdir(parents=True, exist_ok=True)

            run_cmd([
                "python3", str(archive_py), "extract", str(temp_dir / "statusw.bin"), str(statusw_sections_dir)
            ], "Extracting statusw sections")

            for mig_file in statusw_sections_dir.glob("*.mig"):
                run_cmd([
                    "python3", str(mig_py), "decode", str(mig_file),
                    str(out_dir / "sprites/statusw" / mig_file.name.replace(".mig", ".png"))
                ], f"Decoding statusw section {mig_file.name}")

    finally:
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
            print(f"Cleaned up temporary directory: {temp_dir}")

    print("Extraction complete.")

if __name__ == "__main__":
    main()
