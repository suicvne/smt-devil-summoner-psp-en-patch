#!/usr/bin/env python3
"""Replay UI CPU regression cases against the EBOOT/regdata from a built ISO."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import argparse
import unittest
from pathlib import Path
import build_iso as build
import test_menu_ui as menu
from test_menu_help import HelpTests
from test_native_grid import GridTests
from test_config_text import ConfigTests
from test_latin_metrics import MetricsTests
from test_shop_item_names import ShopNameTests
from test_inventory_names import InventoryNameTests
from test_location_names import LocationTests
from test_overworld_names import OverworldTests
from test_battle_results import ResultsTests
from test_enemy_comp import CompTests
from test_map_confirmation import MapConfirmationTests
from test_demon_analysis import AnalysisTests
from test_equipment_selection import EquipmentSelectionTests


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('iso',type=Path);args=parser.parse_args()
    eboot=build.read_extent(args.iso,build.EBOOT_OFFSET,build.EBOOT_SIZE)
    regdata=build.read_extent(args.iso,build.REGDATA_OFFSET,build.REGDATA_SIZE)
    suite=unittest.TestSuite()
    # Guard tests intentionally mutate partially patched inputs, so retain
    # those in the normal suite; here check actual composed runtime paths.
    for cls in (menu.MenuTests,HelpTests,GridTests,ConfigTests,MetricsTests,ShopNameTests,InventoryNameTests,LocationTests,OverworldTests,ResultsTests,CompTests,MapConfirmationTests,AnalysisTests,EquipmentSelectionTests):
        setup=cls.setUpClass
        def candidate_setup(cls,original_setup=setup):
            original_setup();cls.patched=eboot;cls.patched_regdata=regdata
            if cls is menu.MenuTests:cls.uc=menu.machine(eboot)
        cls.setUpClass=classmethod(candidate_setup)
        for name in unittest.defaultTestLoader.getTestCaseNames(cls):
            if any(word in name for word in ('reject','guard','unsafe','original_name_records_untouched','only_intended_relocations_removed')):continue
            suite.addTest(cls(name))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())

if __name__=='__main__':main()
