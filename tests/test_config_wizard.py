"""Wizard data/patch contracts. Interactive choices are owned by the host agent."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import discuss as d


class ConfigWizardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "config.json"
        self.cfg = {
            "rounds": 3, "mode": "artifact", "custom": {"untouched": True},
            "providers": {
                "p1": {"displayName": "Provider One", "baseURL": "https://example.invalid/v1",
                       "apiKey": "TOP_SECRET_VALUE", "headers": {"Authorization": "SECRET_HEADER"},
                       "models": [{"id": "m1", "displayName": "Model One"}, "m2", "m2"]},
                "p2": {"baseURL": "https://example.invalid/v1", "models": ["m1"]},
                "no-api": {"models": ["m3"]},
            },
            "models": {"Provider One": ["m1"], "retired": ["old"]},
        }
        d.save_config(self.path, self.cfg)

    def command(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            d.main(["--config", str(self.path), "config", *args])
        return output.getvalue()

    def test_view_lists_selected_unselected_and_unavailable_without_secrets(self):
        before = self.path.read_bytes()
        text = self.command()
        view = json.loads(text)
        self.assertNotIn("TOP_SECRET_VALUE", text)
        self.assertNotIn("SECRET_HEADER", text)
        self.assertNotIn("apiKey", text)
        rows = {(r["provider"], r["model"]): r for r in view["models"]}
        self.assertEqual(len(rows), 4)  # duplicate catalog entry is deduplicated
        self.assertTrue(rows["p1", "m1"]["selected"])
        self.assertEqual(rows["p1", "m1"]["modelName"], "Model One")
        self.assertFalse(rows["p1", "m2"]["selected"])
        self.assertFalse(rows["p2", "m1"]["selected"])
        self.assertTrue(rows["retired", "old"]["selected"])
        self.assertFalse(rows["retired", "old"]["available"])
        self.assertEqual(self.path.read_bytes(), before)

    def test_defaults_are_visible_but_not_written(self):
        view = json.loads(self.command())
        self.assertEqual(view["settings"]["rounds"], {"value": 3, "explicit": True})
        self.assertEqual(view["settings"]["maxWords"], {"value": 300, "explicit": False})
        self.assertNotIn("maxWords", d.load_config(self.path))

    def test_browsing_missing_config_does_not_create_file(self):
        path = Path(self.tmp.name) / "missing.json"
        with contextlib.redirect_stdout(io.StringIO()):
            d.main(["--config", str(path), "config"])
        self.assertFalse(path.exists())

    def test_confirmed_partial_patch_preserves_credentials_and_other_fields(self):
        rev = json.loads(self.command())["revision"]
        self.command("--set", '{"rounds":5}', "--expect", rev)
        expected = dict(self.cfg, rounds=5)
        self.assertEqual(d.load_config(self.path), expected)

    def test_models_replacement_and_other_settings_preserved(self):
        self.command("--set", '{"models":{"p2":["m1"],"retired":["old"]}}')
        cfg = d.load_config(self.path)
        self.assertEqual(cfg["models"], {"p2": ["m1"], "retired": ["old"]})
        self.assertEqual(cfg["providers"], self.cfg["providers"])
        self.assertEqual(cfg["custom"], self.cfg["custom"])

    def test_explicit_clear_allowed_but_empty_patch_is_not_clear(self):
        before = self.path.read_bytes()
        self.command("--set", '{}')
        self.assertEqual(self.path.read_bytes(), before)
        self.command("--set", '{"models":{}}')
        self.assertEqual(d.load_config(self.path)["models"], {})

    def test_unchanged_value_does_not_rewrite(self):
        before = self.path.read_bytes()
        self.assertIn("No change", self.command("--set", '{"rounds":3}'))
        self.assertEqual(self.path.read_bytes(), before)

    def test_revision_rejects_changes_while_wizard_is_open(self):
        rev = json.loads(self.command())["revision"]
        changed = dict(self.cfg, rounds=8)
        d.save_config(self.path, changed)
        before = self.path.read_bytes()
        with self.assertRaises(SystemExit):
            self.command("--set", '{"mode":"text"}', "--expect", rev)
        self.assertEqual(self.path.read_bytes(), before)

    def test_patch_without_revision_merges_latest_not_stale_snapshot(self):
        changed = dict(self.cfg, another="preserve me")
        d.save_config(self.path, changed)
        with contextlib.redirect_stdout(io.StringIO()):
            d.cmd_config(self.cfg, self.path, '{"rounds":4}')
        self.assertEqual(d.load_config(self.path), dict(changed, rounds=4))

    def test_patch_from_stdin(self):
        with mock.patch.object(sys, "stdin", io.StringIO('{"mode":"text"}')):
            self.command("--set", "-")
        self.assertEqual(d.load_config(self.path)["mode"], "text")

    def test_all_parameter_types_and_bounds(self):
        patch = {"rounds": 8, "mode": "auto", "maxWords": 1, "maxWordsArtifact": 900,
                 "reviewDraftChars": 64000, "artifactDir": "./docs output", "temperature": 0,
                 "timeoutSeconds": 0.5}
        self.command("--set", json.dumps(patch))
        cfg = d.load_config(self.path)
        for key, value in patch.items():
            self.assertEqual(cfg[key], value)
        self.assertFalse((Path(self.tmp.name) / "docs output").exists())

    def test_invalid_patches_never_write(self):
        before = self.path.read_bytes()
        invalid = [[], None, {"rounds": 0}, {"rounds": 9}, {"rounds": 2.5}, {"rounds": True},
                   {"mode": "invalid"}, {"maxWords": -1}, {"maxWordsArtifact": 0},
                   {"reviewDraftChars": "100"}, {"temperature": -0.1}, {"temperature": 3},
                   {"temperature": float("nan")}, {"timeoutSeconds": float("inf")},
                   {"timeoutSeconds": False}, {"timeoutSeconds": 0}, {"artifactDir": " "},
                   {"providers": {}}, {"unknown": 5}, {"models": []}, {"models": {"p": []}},
                   {"models": {"p": ["m", "m"]}}, {"models": {"p": [None]}},
                   {"models": {" ": ["m"]}}, {"rounds": 4, "mode": "invalid"}]
        for patch in invalid:
            with self.subTest(patch=patch), self.assertRaises(SystemExit):
                self.command("--set", json.dumps(patch))
            self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(SystemExit):
            self.command("--set", "not JSON")
        self.assertEqual(self.path.read_bytes(), before)

    def test_top_level_invalid_configuration_is_rejected(self):
        self.path.write_text('[]', encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.command()
        with self.assertRaises(SystemExit):
            self.command("--set", '{"rounds":4}')

    def test_view_does_not_mutate_configuration(self):
        original = copy.deepcopy(self.cfg)
        d.config_view(self.cfg, self.path)
        self.assertEqual(self.cfg, original)


if __name__ == "__main__":
    unittest.main()
