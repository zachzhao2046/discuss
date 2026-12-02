"""README help is read-only, installation-relative, and independent of config."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import discuss as d


class HelpTests(unittest.TestCase):
    def output(self, args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(d.main(args), 0)
        return out.getvalue()

    def test_empty_and_help_print_entire_installed_readme(self):
        expected = (Path(d.__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8-sig")
        for args in ([], ["help"]):
            with self.subTest(args=args), mock.patch.object(d, "load_config") as load, mock.patch.object(d, "resolve_config_path") as resolve:
                self.assertEqual(self.output(args), expected)
                load.assert_not_called()
                resolve.assert_not_called()

    def test_bad_config_does_not_block_help_or_get_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "bad.json"
            config.write_text("not JSON", encoding="utf-8")
            for suffix in ([], ["help"]):
                self.assertIn("# discuss", self.output(["--config", str(config), *suffix]))
            self.assertEqual(config.read_text(encoding="utf-8"), "not JSON")

    def test_missing_config_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "missing" / "config.json"
            self.output(["--config", str(config), "help"])
            self.assertFalse(config.parent.exists())

    def test_readme_is_resolved_from_script_not_callers_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            install = Path(tmp) / "installed"
            (install / "scripts").mkdir(parents=True)
            (install / "README.md").write_text("\ufeff# 完整说明\n\n| A | B |\n\n```sh\nexample\n```\n", encoding="utf-8")
            with mock.patch.object(d, "__file__", str(install / "scripts" / "discuss.py")):
                self.assertEqual(self.output(["help"]), "# 完整说明\n\n| A | B |\n\n```sh\nexample\n```\n")

    def test_missing_readme_reports_failure_not_config_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(d, "__file__", str(Path(tmp) / "scripts" / "discuss.py")), mock.patch.object(d, "load_config") as load:
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    self.output(["help"])
                load.assert_not_called()

    def test_show_still_reads_configuration(self):
        with mock.patch.object(d, "load_config", return_value={}) as load, mock.patch.object(d, "cmd_show") as show:
            self.output(["show"])
            load.assert_called_once()
            show.assert_called_once()

    def test_argparse_help_remains_usage(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as raised:
            d.main(["--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("usage:", out.getvalue())
        self.assertNotIn("# discuss", out.getvalue())


if __name__ == "__main__":
    unittest.main()
