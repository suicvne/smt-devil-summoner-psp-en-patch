import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import importlib.util
import json
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

PREVIEW = Path(__file__).resolve().parents[1] / "preview" / "preview.py"
SPEC = importlib.util.spec_from_file_location("preview_workspace_test", PREVIEW)
preview = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = preview
try:
    SPEC.loader.exec_module(preview)
except ImportError as exc:  # preview.py needs Tk, which the main venv lacks
    del sys.modules[SPEC.name]
    raise unittest.SkipTest(
        f"{exc.name or exc} is unavailable; run this module under the Tk runtime "
        "that tools/preview/run_preview.sh probes for"
    ) from exc


class WorkspaceTests(unittest.TestCase):
    def make_project(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / ".git").mkdir()
        translated = root / "translated"
        translated.mkdir()
        return temp, root, translated

    def test_discovers_sorted_dialogue_and_known_catalogs(self):
        temp, root, translated = self.make_project()
        self.addCleanup(temp.cleanup)
        (translated / "eve").mkdir()
        (translated / "eve/loc_0010.json").write_text('{"entries": []}', encoding="utf-8")
        (translated / "eve/loc_0002.json").write_text('{"entries": []}', encoding="utf-8")
        (translated / "eboot").mkdir()
        (translated / "eboot/config.json").write_text('{"entries": []}', encoding="utf-8")
        (translated / "random.json").write_text("{}", encoding="utf-8")
        workspace = preview.Workspace.open(translated)
        self.assertEqual([path.name for path in workspace.dialogue_banks], ["loc_0002.json", "loc_0010.json"])
        self.assertEqual(set(workspace.catalogs), {"eboot/config.json"})

    def test_rejects_non_project_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            translated = Path(temp) / "translated"; translated.mkdir()
            with self.assertRaisesRegex(ValueError, "repository"):
                preview.Workspace.open(translated)

    def test_local_iso_config_round_trip(self):
        temp, root, translated = self.make_project()
        self.addCleanup(temp.cleanup)
        iso = root / "candidate.iso"; iso.write_bytes(b"iso")
        workspace = preview.Workspace.open(translated)
        workspace.save_iso_path(iso)
        self.assertEqual(workspace.read_iso_path(), iso.resolve())
        self.assertEqual(json.loads(workspace.config_path.read_text())["iso_path"], str(iso.resolve()))

    def test_project_and_iso_settings_survive_each_others_updates(self):
        temp, root, translated = self.make_project()
        self.addCleanup(temp.cleanup)
        iso = root / "candidate.iso"
        iso.write_bytes(b"iso")
        workspace = preview.Workspace.open(translated)
        with patch.object(preview, "ROOT", root):
            workspace.save_iso_path(iso)
            preview.save_local_path(root / preview.LOCAL_CONFIG, "project_path", translated)
            self.assertEqual(workspace.read_iso_path(), iso.resolve())
            workspace.save_iso_path(iso)
            self.assertEqual(preview.read_project_path(), translated.resolve())
            translated.rmdir()
            self.assertIsNone(preview.read_project_path())

    def test_invalid_project_settings_are_ignored(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(preview, "ROOT", Path(temp)):
            config = Path(temp) / preview.LOCAL_CONFIG
            for contents in ('{', '[]', '{"project_path": 42}', '{}'):
                config.write_text(contents, encoding="utf-8")
                self.assertIsNone(preview.read_project_path())

    def navigation_app(self, workspace):
        app = object.__new__(preview.PreviewApp)
        app.workspace = workspace
        app.restoring_navigation = False
        app.active_tab = 2
        app.current_bank = workspace.translated_dir / "eve/loc_0002.json"
        app.current_entry_index = 3
        app.entries_records = [None] * 5
        app.entries, app.banks, app.tabs, app.status = Mock(), Mock(), Mock(), Mock()
        app.load_bank, app.pick_entry, app.show_catalog_record = Mock(), Mock(), Mock()
        spec = preview.CATALOGS[0]
        frame = Mock()
        frame.records = [(spec, workspace.translated_dir / spec.filename, {}, 7)]
        frame.listing.curselection.return_value = (0,)
        app.readonly_tabs = {spec.context: frame}
        workspace.dialogue_banks = [app.current_bank]
        return app, frame

    def test_navigation_restores_dialogue_and_catalog_selections(self):
        temp, root, translated = self.make_project()
        self.addCleanup(temp.cleanup)
        workspace = preview.Workspace.open(translated)
        app, frame = self.navigation_app(workspace)
        app.save_navigation()
        iso = root / "candidate.iso"
        iso.write_bytes(b"iso")
        workspace.save_iso_path(iso)
        app.current_entry_index = 0
        app.active_tab = 0
        app.restore_navigation()
        app.load_bank.assert_called_once_with(app.current_bank)
        app.entries.selection_set.assert_called_once_with(3)
        app.tabs.select.assert_called_once_with(2)
        frame.listing.selection_set.assert_called_once_with(0)
        app.show_catalog_record.assert_called_once_with(preview.CATALOGS[0].context)
        self.assertEqual(workspace.read_iso_path(), iso.resolve())

    def test_navigation_ignores_stale_or_malformed_selections(self):
        temp, root, translated = self.make_project()
        self.addCleanup(temp.cleanup)
        workspace = preview.Workspace.open(translated)
        for state in ([], {"file": "missing.json", "entry": 3, "tab": 99},
                      {"file": "eve/loc_0002.json", "entry": 999, "tab": "bad", "catalogs": []}):
            preview.save_local_setting(workspace.config_path, "navigation", state)
            app, _ = self.navigation_app(workspace)
            app.restore_navigation()
            app.entries.selection_set.assert_not_called()
            app.tabs.select.assert_called_once_with(0)

    def test_navigation_is_not_overwritten_during_restore(self):
        temp, root, translated = self.make_project()
        self.addCleanup(temp.cleanup)
        app, _ = self.navigation_app(preview.Workspace.open(translated))
        app.restoring_navigation = True
        app.save_navigation()
        self.assertFalse(app.workspace.config_path.exists())

    def test_catalog_reader_handles_entries_and_names_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "menu_help.json"
            path.write_text('{"entries": [{"en": "Hello"}]}', encoding="utf-8")
            self.assertEqual(preview.catalog_records(path, preview.CATALOGS[4])[0]["en"], "Hello")
            names = Path(temp) / "demon_names.json"
            names.write_text('{"names": [{"en_name": "Pixie"}]}', encoding="utf-8")
            self.assertEqual(preview.catalog_records(names, preview.CATALOGS[8])[0]["en_name"], "Pixie")

    def test_short_iso_is_rejected_without_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            iso = Path(temp) / "bad.iso"; iso.write_bytes(b"not a game")
            with self.assertRaisesRegex(ValueError, "too small"):
                preview.ISOAssets.load(iso)

    def test_registry_includes_every_context_and_shop_catalog(self):
        self.assertEqual({spec.context for spec in preview.CATALOGS}, set(preview.CONTEXTS))
        self.assertIn("regdata/shop_item_names.json", {spec.filename for spec in preview.CATALOGS})

    def test_location_layout_and_catalog(self):
        self.assertIn(preview.LOCATION_NAMES, {spec.filename for spec in preview.CATALOGS})
        renderer = object.__new__(preview.DialogueRenderer)
        renderer.metrics = {code: {"advance": 8} for code in preview.eve.CODE_TO_CHAR}
        self.assertEqual(renderer.location_layout("Yarai Ginza", 0), ("Yarai\nGinza", 64))
        self.assertEqual(renderer.location_layout("Library", 1), ("Library", 64))
        self.assertEqual(renderer.location_layout("Yatoh Building", 1), ("Yatoh Building", 120))
        self.assertEqual((390 - 64, 398 - 64, 406), (326, 334, 406))  # panel, text, right edge
        renderer.atlas = preview.Image.new("RGBA", (256, 256))
        renderer.offset = lambda _code: 0
        image, _, _ = renderer.render_location("Yarai Ginza", 0)
        self.assertEqual(image.size, (160, 96))
        temp, root, translated = self.make_project(); self.addCleanup(temp.cleanup)
        (translated / "ui").mkdir()
        (translated / preview.LOCATION_NAMES).write_text('{"entries": [{"en": "Library"}]}')
        self.assertIn(preview.LOCATION_NAMES, preview.Workspace.open(translated).catalogs)


class DialogueSearchTests(unittest.TestCase):
    def setUp(self):
        self.app = object.__new__(preview.PreviewApp)
        app = self.app
        self.paths = [Path("loc_0001.json"), Path("loc_0002.json")]
        app.workspace = Mock(dialogue_banks=self.paths)
        app.current_bank, app.current_entry_index, app.dirty = self.paths[0], 0, True
        app.dialogue_search = Mock()
        app.dialogue_search.get.return_value = "HELLO world"
        app.editor = Mock()
        app.editor.get.return_value = "Hello\nworld unsaved"
        app.dialogue_results, app.status, app.banks, app.entries = Mock(), Mock(), Mock(), Mock()
        app.load_bank, app.pick_entry = Mock(), Mock()
        app.dialogue_search_records = [(self.paths[1], 2)]
        app.dialogue_results.curselection.return_value = (0,)

    def test_search_across_banks_includes_unsaved_text_and_normalizes_whitespace(self):
        with patch.object(preview.eve, "parse_source", side_effect=[
            (0, [Mock(text="Old text")]),
            (0, [Mock(text="No match"), Mock(text="Hello\nworld saved")]),
        ]):
            self.app.search_dialogue()
        self.assertEqual(self.app.dialogue_search_records, [(self.paths[0], 0), (self.paths[1], 1)])

    def test_empty_search_clears_results_without_reading_banks(self):
        self.app.dialogue_search.get.return_value = "  "
        with patch.object(preview.eve, "parse_source") as parse:
            self.app.search_dialogue()
        parse.assert_not_called()
        self.assertEqual(self.app.dialogue_search_records, [])

    def test_cancel_or_declined_save_keeps_current_entry(self):
        for answer in (None, True):
            self.app.save_entry = Mock()  # A declined save leaves dirty set.
            with patch.object(preview.messagebox, "askyesnocancel", return_value=answer):
                self.app.pick_dialogue_result()
            self.app.load_bank.assert_not_called()
            self.app.banks.current.assert_not_called()
            self.app.pick_entry.assert_not_called()

    def test_save_or_discard_then_opens_target_bank_and_entry(self):
        app = self.app
        app._set_dirty = lambda value: setattr(app, "dirty", value)
        app.save_entry = Mock(side_effect=lambda: app._set_dirty(False))
        for answer in (True, False):
            app.dirty = True
            with patch.object(preview.messagebox, "askyesnocancel", return_value=answer):
                app.pick_dialogue_result()
            app.banks.current.assert_called_with(1)
            app.load_bank.assert_called_with(self.paths[1])
            app.entries.selection_set.assert_called_with(2)
            app.entries.see.assert_called_with(2)
            app.pick_entry.assert_called_with(None)
        app.save_entry.assert_called_once()

    def test_current_result_preserves_unsaved_editor(self):
        self.app.dialogue_search_records = [(self.paths[0], 0)]
        with patch.object(preview.messagebox, "askyesnocancel") as prompt:
            self.app.pick_dialogue_result()
        prompt.assert_not_called()
        self.app.pick_entry.assert_not_called()


class DialogueOverflowTests(unittest.TestCase):
    def setUp(self):
        self.renderer = preview.DialogueRenderer(preview.Image.new("RGBA", (256, 256)))

    def scan(self, source, **overrides):
        entry = preview.eve.Entry(212, 0, 0, 1, source, list(range(1, source.count("\n") + 2)))
        return self.renderer.scan_overflows(
            [entry], {}, box_width=320, inset_x=12, **overrides
        )

    def test_fourth_row_is_flagged_by_scan_and_render(self):
        source = "Rei: Don't worry about\nit. Besides, even if\n\nhe told anyone, they'd\nnever believe him.\n<PAUSE>\n\n<CLEAR>\nIt's not like he could\nchange anyone's mind.\n\nHe'll go right back home.\n<PAUSE>\n\n<END>"
        findings = self.scan(source)
        self.assertEqual(len(findings), 1)
        finding = findings[0]
        self.assertEqual((finding["entry"], finding["box"], finding["row"]), (212, 1, 4))
        self.assertEqual(finding["text"], "never believe him.")
        self.assertEqual(finding["reason"], "4 rows; only 3 can be displayed at once")
        pages, warnings = self.renderer.pages(source, {})
        self.assertEqual(warnings, [])
        _, warnings, _ = self.renderer.render_page(pages[0], **preview.DDS_NET_PROFILE)
        self.assertEqual([warning.message for warning in warnings], [finding["reason"]])
        _, warnings, _ = self.renderer.render_page(pages[1], **preview.DDS_NET_PROFILE)
        self.assertEqual(warnings, [])

    def test_three_rows_fit_and_clear_resets_row_count(self):
        source = "One\nTwo\nThree\n<CLEAR>\nFour\nFive\nSix\n<END>"
        self.assertEqual(self.scan(source), [])
        pages, _ = self.renderer.pages(source, {})
        for page in pages:
            _, warnings, _ = self.renderer.render_page(page, **preview.DDS_NET_PROFILE)
            self.assertEqual(warnings, [])

    def test_unsaved_fourth_row_is_scanned(self):
        findings = self.scan("One\n<END>", override_index=212,
                             override_text="One\nTwo\nThree\nFour\n<END>")
        self.assertEqual([(item["box"], item["row"]) for item in findings], [(1, 4)])

class AwkwardnessTests(unittest.TestCase):
    def setUp(self):
        self.renderer = preview.DialogueRenderer(preview.Image.new('RGBA', (256, 256)))

    def scan(self, source, **kwargs):
        entry = preview.eve.Entry(0, 0, 0, 1, source, [1])
        return self.renderer.scan_awkwardness([entry], {}, box_width=320, inset_x=12, **kwargs)

    def test_fragmented_phrase_and_intentional_sentence(self):
        self.assertTrue(any('fit together' in f['reason'] for f in self.scan('I need to\nget home.\n<END>')))
        self.assertEqual(self.scan('Thanks.\nSee you later!\n<END>'), [])

    def test_does_not_join_across_boxes(self):
        self.assertEqual(self.scan('I need to\n<CLEAR>\nget home.\n<END>'), [])

    def test_repeated_word_across_rows(self):
        self.assertTrue(any('Repeated adjacent' in f['reason'] for f in self.scan('This is the\nthe book.\n<END>')))

    def test_unsaved_override_and_box_location(self):
        findings = self.scan('Fine.\n<END>', override_index=0,
                             override_text="Fine.\n<CLEAR>\nHe's still unconsciousness.\n<END>")
        self.assertTrue(any(f['box'] == 2 and 'condition' in f['reason'] for f in findings))

    def test_punctuation_and_spelling(self):
        reasons = ' '.join(f['reason'] for f in self.scan('An artifical demon..\n<END>'))
        self.assertIn('spelling', reasons)
        self.assertIn('Two-dot', reasons)

    def test_parse_error_is_reported(self):
        self.assertTrue(any('Cannot scan' in f['reason'] for f in self.scan('Hello ☃')))


if __name__ == "__main__":
    unittest.main()
