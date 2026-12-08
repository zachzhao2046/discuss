#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline tests for CLI participants (kind="cli") — no network, no real agent CLI."""

import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, SCRIPTS)

import discuss as d  # noqa: E402


FAKE_CLI = textwrap.dedent(
    r'''
    import json
    import sys

    argv = sys.argv[1:]
    prompt = ""
    model = "unknown"
    status = "SUCCESS"
    fmt = "json"
    resumed = "--conversation" in argv
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--model":
            model = argv[index + 1]; index += 2
        elif arg == "--status":
            status = argv[index + 1]; index += 2
        elif arg == "--format":
            fmt = argv[index + 1]; index += 2
        elif arg == "--conversation":
            index += 2
        elif arg == "-p":
            prompt = argv[index + 1]; index += 2
        else:
            index += 1

    if fmt == "text":
        print("PLAIN:%s:%s:%s" % (model, "resumed" if resumed else "fresh", len(prompt)))
    elif status == "ERROR":
        print(json.dumps({"conversation_id": "conv-" + model, "status": "ERROR",
                          "error": "mock failure"}, ensure_ascii=False))
    else:
        print(json.dumps({"conversation_id": "conv-" + model, "status": "SUCCESS",
                          "response": "ANSWER[%s] resumed=%s" % (model, "yes" if resumed else "no")},
                         ensure_ascii=False))
    '''
).strip()


class CliProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cli = self.dir / "fake_cli.py"
        self.cli.write_text(FAKE_CLI + "\n", encoding="utf-8")
        self.out = self.dir / "run.json"

    def tearDown(self):
        self.tmp.cleanup()

    def provider(self, **overrides):
        entry = {
            "kind": "cli",
            "displayName": "Fake CLI",
            "command": sys.executable,
            "args": [str(self.cli), "-p", "{prompt}", "--model", "{model}",
                     "--format", "json", "--status", "SUCCESS"],
            "resumeArgs": ["--conversation", "{session}"],
            "responseField": "response",
            "sessionField": "conversation_id",
            "statusField": "status",
            "successValue": "SUCCESS",
            "models": ["cli-a", "cli-b"],
        }
        entry.update(overrides)
        return entry

    def config(self, **provider_overrides):
        return {
            "rounds": 2,
            "mode": "auto",
            "providers": {"fake-cli": self.provider(**provider_overrides)},
            "models": {"fake-cli": ["cli-a", "cli-b"]},
        }

    def run_discuss(self, cfg, rounds=None):
        quiet_stdout = io.StringIO()
        with contextlib.redirect_stdout(quiet_stdout):
            d.cmd_run(cfg, self.dir / "config.json", "该不该重构?", False,
                      rounds, str(self.out), True, d.MODE_TEXT, None)
        return json.loads(self.out.read_text(encoding="utf-8"))

    def test_two_participants_two_rounds_and_session_reuse(self):
        result = self.run_discuss(self.config())
        self.assertEqual(len(result["history"]), 2)
        round_one = result["history"][0]["answers"]
        round_two = result["history"][1]["answers"]
        self.assertEqual(len(round_one), 2)
        self.assertEqual(len(round_two), 2)
        for answer in round_one:
            self.assertIsNone(answer["error"])
            self.assertIn("resumed=no", answer["text"])
        for answer in round_two:
            self.assertIsNone(answer["error"])
            self.assertIn("resumed=yes", answer["text"])
        self.assertEqual({answer["model"] for answer in round_one}, {"cli-a", "cli-b"})

    def test_json_error_status_is_reported_but_run_continues(self):
        cfg = self.config()
        cfg["providers"]["fake-cli"]["args"] = [
            str(self.cli), "-p", "{prompt}", "--model", "{model}", "--status", "ERROR"]
        result = self.run_discuss(cfg, rounds=1)
        answers = result["history"][0]["answers"]
        self.assertTrue(all(answer["text"] is None for answer in answers))
        self.assertTrue(all("status=ERROR" in answer["error"] for answer in answers))

    def test_plain_text_output_when_no_response_field(self):
        cfg = self.config(responseField=None)
        cfg["providers"]["fake-cli"]["args"] = [
            str(self.cli), "-p", "{prompt}", "--model", "{model}", "--format", "text"]
        result = self.run_discuss(cfg, rounds=1)
        for answer in result["history"][0]["answers"]:
            self.assertTrue(answer["text"].startswith("PLAIN:"))
            self.assertIsNone(answer["error"])

    def test_missing_cli_fails_before_spending_calls(self):
        cfg = self.config(command="discuss-cli-that-does-not-exist", fallbackCommands=[])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit):
                self.run_discuss(cfg)
        self.assertIn("cannot be found", err.getvalue())

    def test_show_reports_cli_state(self):
        cfg = self.config()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            d.cmd_show(cfg, self.dir / "config.json")
        text = out.getvalue()
        self.assertIn("cli ok:", text)
        self.assertIn("cli-a", text)

    def test_provider_diagnostics_flags_unknown_command(self):
        cfg = self.config(command="discuss-cli-that-does-not-exist", fallbackCommands=[])
        people = d.flatten_participants(cfg["models"])
        missing, cli_missing = d.provider_diagnostics(cfg, people)
        self.assertEqual(missing, [])
        self.assertEqual(len(cli_missing), 1)

    def test_review_runs_with_cli_participants(self):
        cfg = self.config()
        out = self.dir / "review.json"
        with contextlib.redirect_stdout(io.StringIO()):
            d.cmd_review(cfg, self.dir / "config.json", "结论草稿", "该不该重构?",
                         False, str(out), True, d.MODE_TEXT, None)
        review = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(len(review["reviews"]), 2)
        self.assertTrue(all(item["raw"] for item in review["reviews"]))
        self.assertEqual(review["summary"]["failed"], 0)


class PlaceholderTests(unittest.TestCase):
    def test_placeholder_fill_and_resume_args(self):
        entry = {"args": ["-p", "{prompt}", "--model", "{model}"],
                 "resumeArgs": ["--conversation", "{session}"]}
        self.assertEqual(d.build_cli_argv(entry, "agy", "m1", None, "hi", False),
                         ["agy", "-p", "hi", "--model", "m1"])
        self.assertEqual(d.build_cli_argv(entry, "agy", "m1", "conv-1", "hi", False),
                         ["agy", "-p", "hi", "--model", "m1", "--conversation", "conv-1"])

    def test_stdin_mode_drops_empty_prompt_argument(self):
        entry = {"args": ["--output-format", "json"]}
        argv = d.build_cli_argv(entry, "agy", "m1", None, "hi", True)
        self.assertEqual(argv, ["agy", "--output-format", "json"])

    def test_json_in_last_line_is_parsed(self):
        entry = {"responseField": "response"}
        text, data, error = d.parse_cli_response(entry, 'warning: something\n{"response":"ok"}')
        self.assertEqual(text, "ok")
        self.assertIsNone(error)


if __name__ == "__main__":
    unittest.main()
