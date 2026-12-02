"""Incremental participant management; no credentials or network required."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import discuss as d


class ModelChangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "config.json"
        self.cfg = {
            "rounds": 4, "mode": "artifact", "custom": {"keep": True},
            "providers": {
                "p1": {"displayName": "Provider One", "apiKeyEnv": "KEEP_KEY",
                       "models": [{"id": "m1", "displayName": "Model One"},
                                  {"id": "m2", "name": "Model Two"}, "m3"]},
                "p2": {"name": "Provider Two", "models": ["other"]},
            },
            "models": {"p1": ["m1"], "p2": ["other"]},
        }
        d.save_config(self.path, self.cfg)

    def run_command(self, command, selector):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            d.main(["--config", str(self.path), command, selector])
        return output.getvalue()

    def loaded(self):
        return d.load_config(self.path)

    def test_add_by_name_preserves_all_other_fields(self):
        self.run_command("model-add", "Provider One:Model Two")
        expected = copy.deepcopy(self.cfg)
        expected["models"]["p1"].append("m2")
        self.assertEqual(self.loaded(), expected)

    def test_mixed_ids_names_case_and_spaces(self):
        self.run_command("model-add", "  P1 : model two  ")
        self.assertEqual(self.loaded()["models"]["p1"], ["m1", "m2"])
        self.run_command("model-remove", "provider one:M2")
        self.assertEqual(self.loaded(), self.cfg)

    def test_duplicate_add_and_absent_remove_do_not_write(self):
        before = self.path.read_bytes()
        self.assertIn("No change", self.run_command("model-add", "p1:Model One"))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("No change", self.run_command("model-remove", "p1:m2"))
        self.assertEqual(self.path.read_bytes(), before)
        self.run_command("model-remove", "unknown:missing")
        self.assertEqual(self.path.read_bytes(), before)

    def test_remove_last_model_removes_key_not_provider_credentials(self):
        self.run_command("model-remove", "p1:m1")
        cfg = self.loaded()
        self.assertEqual(cfg["models"], {"p2": ["other"]})
        self.assertEqual(cfg["providers"], self.cfg["providers"])
        self.assertIn("at least 2", self.run_command("model-remove", "p2:other"))
        self.assertEqual(self.loaded()["models"], {})

    def test_unknown_literal_id_and_colon_in_model(self):
        self.run_command("model-add", "new-provider:model:variant")
        self.assertEqual(self.loaded()["models"]["new-provider"], ["model:variant"])

    def test_missing_config_add_creates_minimal_selection_remove_does_not_create(self):
        path = Path(self.tmp.name) / "missing.json"
        with contextlib.redirect_stdout(io.StringIO()):
            d.main(["--config", str(path), "model-remove", "p:m"])
            self.assertFalse(path.exists())
            d.main(["--config", str(path), "model-add", "p:m"])
        self.assertEqual(d.load_config(path), {"models": {"p": ["m"]}})

    def test_invalid_selector_never_writes(self):
        before = self.path.read_bytes()
        for selector in ("", "p1", ":m1", "p1:", " : "):
            with self.subTest(selector=selector), self.assertRaises(SystemExit):
                self.run_command("model-add", selector)
            self.assertEqual(self.path.read_bytes(), before)

    def test_ambiguous_names_fail_and_exact_id_wins(self):
        self.cfg["providers"]["p2"]["displayName"] = "Provider One"
        self.cfg["providers"]["p1"]["models"].append({"id": "duplicate", "name": "Model Two"})
        d.save_config(self.path, self.cfg)
        before = self.path.read_bytes()
        for selector in ("Provider One:m1", "p1:Model Two"):
            with self.subTest(selector=selector), self.assertRaises(SystemExit):
                self.run_command("model-add", selector)
            self.assertEqual(self.path.read_bytes(), before)
        self.run_command("model-add", "p1:m2")
        self.assertIn("m2", self.loaded()["models"]["p1"])

    def test_legacy_provider_name_key_is_merged_without_duplicate(self):
        self.cfg["models"] = {"Provider One": ["m1"], "p1": ["m2"], "p2": ["other"]}
        d.save_config(self.path, self.cfg)
        self.run_command("model-add", "Provider One:m3")
        self.assertEqual(self.loaded()["models"], {"p1": ["m1", "m2", "m3"], "p2": ["other"]})

    def test_remove_legacy_provider_name_key(self):
        self.cfg["models"] = {"Provider One": ["m1", "m2"]}
        d.save_config(self.path, self.cfg)
        self.run_command("model-remove", "p1:Model One")
        self.assertEqual(self.loaded()["models"], {"p1": ["m2"]})

    def test_unlisted_existing_route_can_be_removed(self):
        self.cfg["models"]["p1"].append("retired-model")
        d.save_config(self.path, self.cfg)
        self.run_command("model-remove", "p1:retired-model")
        self.assertEqual(self.loaded()["models"]["p1"], ["m1"])

    def test_catalog_objects_autofill_uses_ids(self):
        self.cfg["providers"]["p1"]["baseURL"] = "https://example.invalid/v1"
        self.assertEqual(d.models_from_providers(self.cfg), {"p1": ["m1", "m2", "m3"]})


if __name__ == "__main__":
    unittest.main()
