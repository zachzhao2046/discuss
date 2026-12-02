"""Host-wide discovery is independent from discussion selection and authorization."""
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


class HostCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "config.json"
        self.catalog_path = Path(self.tmp.name) / "host.json"
        self.cfg = {"rounds": 2, "models": {"Provider One": ["Model One"], "retired": ["old"]},
                    "providers": {"api-only": {"baseURL": "https://example.invalid", "models": ["api-model"],
                                               "apiKey": "SECRET"}}}
        self.host = {
            "source": "DSH full model catalog", "complete": True,
            "providers": [{"id": "p1", "name": "Provider One", "models": [
                {"id": "m1", "name": "Model One"}, {"id": "m2"}, {"id": "m3"}]},
                {"id": "new-provider", "models": [{"id": "m4"}]}],
            "sessionRoutes": [{"provider": "p1", "model": "m1"}],
            "profileRoutes": [{"provider": "p1", "model": "m2"}], "profileEnabled": True,
        }
        d.save_config(self.path, self.cfg)

    def run_config(self, *args):
        self.catalog_path.write_text(json.dumps(self.host), encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            d.main(["--config", str(self.path), "config", "--catalog-file", str(self.catalog_path), *args])
        return output.getvalue()

    def rows(self):
        view = json.loads(self.run_config())
        return view, {(r["provider"], r["model"]): r for r in view["models"]}

    def test_all_host_models_include_unselected_unauthorized_and_new_provider(self):
        view, rows = self.rows()
        self.assertTrue(view["catalogComplete"])
        self.assertEqual(view["catalogSource"], "DSH full model catalog")
        self.assertEqual(len(rows), 5)
        self.assertTrue(rows["p1", "m1"]["selected"])
        self.assertFalse(rows["p1", "m3"]["selected"])
        self.assertTrue(rows["p1", "m3"]["available"])
        self.assertTrue(rows["new-provider", "m4"]["available"])
        self.assertNotIn(("api-only", "api-model"), rows)
        self.assertNotIn("SECRET", json.dumps(view))
        self.assertFalse(rows["retired", "old"]["available"])
        self.assertTrue(rows["retired", "old"]["selected"])

    def test_session_and_profile_authorization_are_independent(self):
        _, rows = self.rows()
        self.assertEqual(rows["p1", "m1"]["authState"], "current-session")
        self.assertTrue(rows["p1", "m1"]["sessionAuthorized"])
        self.assertFalse(rows["p1", "m1"]["profileAuthorized"])
        self.assertEqual(rows["p1", "m2"]["authState"], "new-session-required")
        self.assertFalse(rows["p1", "m2"]["sessionAuthorized"])
        self.assertEqual(rows["p1", "m3"]["authState"], "not-authorized")

    def test_missing_permissions_are_unknown_not_granted(self):
        del self.host["sessionRoutes"]
        del self.host["profileRoutes"]
        del self.host["profileEnabled"]
        _, rows = self.rows()
        for row in rows.values():
            self.assertIsNone(row["sessionAuthorized"])
            self.assertIsNone(row["profileAuthorized"])
            self.assertEqual(row["authState"], "unknown")

    def test_disabled_model_selection_does_not_grant_all_routes(self):
        self.host["profileEnabled"] = False
        _, rows = self.rows()
        self.assertFalse(rows["p1", "m2"]["profileAuthorized"])
        self.assertEqual(rows["p1", "m2"]["authState"], "not-authorized")
        self.assertEqual(rows["p1", "m1"]["authState"], "current-session")

    def test_partial_authorization_is_unknown(self):
        del self.host["profileEnabled"]
        _, rows = self.rows()
        self.assertIsNone(rows["p1", "m2"]["profileAuthorized"])
        self.assertEqual(rows["p1", "m2"]["authState"], "unknown")

    def test_view_does_not_save_or_authorize(self):
        before = self.path.read_bytes()
        snapshot = copy.deepcopy(self.host)
        self.run_config()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.host, snapshot)

    def test_declared_api_catalog_never_claims_full_host_or_authorization(self):
        view = d.config_view(self.cfg, self.path)
        self.assertFalse(view["catalogComplete"])
        for row in view["models"]:
            self.assertEqual(row["authState"], "unknown")

    def test_incomplete_or_invalid_catalog_rejects_read_and_save(self):
        before = self.path.read_bytes()
        bads = [None, {}, {"complete": False}, {"complete": True, "source": "test", "providers": {}},
                dict(self.host, sessionRoutes=None), dict(self.host, profileEnabled="true"),
                dict(self.host, sessionRoutes=[{"provider": "p1"}]),
                dict(self.host, providers=[{"id": "p1", "models": ["m1"]}]),
                dict(self.host, providers=self.host["providers"] * 2)]
        for bad in bads:
            self.host = bad
            with self.subTest(bad=bad):
                with self.assertRaises(SystemExit):
                    self.run_config()
                with self.assertRaises(SystemExit):
                    self.run_config("--set", '{"models":{}}')
                self.assertEqual(self.path.read_bytes(), before)

    def test_save_selection_does_not_grant_authorization_or_replace_credentials(self):
        snapshot = copy.deepcopy(self.host)
        self.run_config("--set", '{"models":{"p1":["m3"],"retired":["old"]}}')
        saved = d.load_config(self.path)
        self.assertEqual(saved["models"], {"p1": ["m3"], "retired": ["old"]})
        self.assertEqual(saved["providers"], self.cfg["providers"])
        self.assertEqual(self.host, snapshot)
        _, rows = self.rows()
        self.assertEqual(rows["p1", "m3"]["authState"], "not-authorized")
        self.assertTrue(rows["p1", "m3"]["selected"])

    def test_save_rejects_new_route_not_in_host_catalog(self):
        before = self.path.read_bytes()
        with self.assertRaises(SystemExit):
            self.run_config("--set", '{"models":{"p1":["invented"]}}')
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
