#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline smoke tests for the discuss engine — no network, no API keys."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, SCRIPTS)

import discuss as d  # noqa: E402


ARTIFACT = {"label": "kimi-k3.1-pro", "model": "kimi-k3.1-pro"}
TEXT = {"label": "m1", "model": "m1"}


class PromptTests(unittest.TestCase):
    def test_artifact_round_one_asks_for_outline_not_prose(self):
        prompt = d.build_prompt(ARTIFACT, "写一份开发文档", 1, "", 800, d.MODE_ARTIFACT)
        self.assertIn("章节大纲", prompt)
        self.assertIn("不要写正文", prompt)
        self.assertIn("800 字", prompt)

    def test_artifact_later_round_focuses_on_disagreement(self):
        prompt = d.build_prompt(ARTIFACT, "写一份开发文档", 2, "### A\n结论 A", 800, d.MODE_ARTIFACT)
        self.assertIn("只就分歧点交锋", prompt)
        self.assertIn("结论 A", prompt)

    def test_text_round_one_is_independent(self):
        prompt = d.build_prompt(TEXT, "先优化招聘还是流程?", 1, "", 300, d.MODE_TEXT)
        self.assertIn("独立作答", prompt)
        self.assertNotIn("上一轮发言", prompt)

    def test_text_later_round_carries_prior_turns(self):
        prompt = d.build_prompt(TEXT, "Q", 2, "### A(m1)\n结论 A", 300, d.MODE_TEXT)
        self.assertIn("各方上一轮发言如下", prompt)
        self.assertIn("结论 A", prompt)

    def test_review_prompts_differ_by_mode(self):
        text = d.build_review_prompt(TEXT, "Q", "草稿", d.MODE_TEXT)
        artifact = d.build_review_prompt(TEXT, "Q", "草稿", d.MODE_ARTIFACT)
        self.assertIn("最终确认", text)
        self.assertIn("可执行性", artifact)
        self.assertIn("只输出一个 JSON 对象", text)
        self.assertIn("只输出一个 JSON 对象", artifact)


class VerdictTests(unittest.TestCase):
    def test_plain_json(self):
        parsed = d.parse_verdict('{"verdict":"accept"}')
        self.assertEqual(parsed["verdict"], "accept")

    def test_json_inside_fence_and_prose(self):
        raw = '好的，我的意见：\n```json\n{"verdict":"revise","blocking_issues":["缺验收标准"]}\n```'
        self.assertEqual(d.parse_verdict(raw)["verdict"], "revise")

    def test_non_json_falls_back_to_empty(self):
        self.assertEqual(d.parse_verdict("我觉得还行"), {})

    def test_empty_input(self):
        self.assertEqual(d.parse_verdict(""), {})


class ConfigTests(unittest.TestCase):
    def test_roundtrip_and_participant_flattening(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "config.json")
            models = {"Mock": ["m1", "m2"], "Other": ["m3"]}
            d.main(["--config", cfg, "models", json.dumps(models)])
            d.main(["--config", cfg, "rounds", "2"])

            loaded = d.load_config(__import__("pathlib").Path(cfg))
            self.assertEqual(loaded["rounds"], 2)
            people = d.flatten_participants(loaded["models"])
            self.assertEqual(len(people), 3)
            self.assertEqual(people[0]["provider"], "Mock")

    def test_duplicate_model_labels_get_provider_suffix(self):
        people = d.flatten_participants({"A": ["m1"], "B": ["m1"]})
        self.assertEqual(people[0]["label"], "m1")
        self.assertEqual(people[1]["label"], "m1 #2")

    def test_partial_progress_merge(self):
        base = {"label": "m1", "model": "m1", "text": "第一轮结论"}
        merged = d.render_block([base, {"label": "m2", "model": "m2", "text": None, "error": "boom"}])
        self.assertIn("第一轮结论", merged)
        self.assertIn("boom", merged)

    def test_models_autofill_from_provider_catalogs(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "config.json")
            seed = {
                "rounds": 2,
                "providers": {
                    "A": {"baseURL": "https://example.invalid/v1", "models": ["m1", "m2"]},
                    "B": {"baseURL": "https://example.invalid/v1", "models": ["m3"]},
                    "C": {"models": ["m4"]},  # no baseURL -> skipped by auto-fill
                },
            }
            with open(cfg, "w", encoding="utf-8") as handle:
                json.dump(seed, handle)

            d.main(["--config", cfg, "models"])

            loaded = d.load_config(__import__("pathlib").Path(cfg))
            self.assertEqual(loaded["models"], {"A": ["m1", "m2"], "B": ["m3"]})
            self.assertEqual(loaded["rounds"], 2)
            self.assertEqual(len(d.flatten_participants(loaded["models"])), 3)

    def test_models_autofill_without_catalogs_exits(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "config.json")
            with open(cfg, "w", encoding="utf-8") as handle:
                json.dump({"rounds": 3, "models": {}}, handle)
            with self.assertRaises(SystemExit):
                d.main(["--config", cfg, "models"])

    def test_show_reports_mode_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "config.json")
            with open(cfg, "w", encoding="utf-8") as handle:
                json.dump({"rounds": 3, "mode": "artifact", "models": {"M": ["a", "b"]}}, handle)
            completed = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "discuss.py"), "--config", cfg, "show"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("participants: 2", completed.stdout)
            self.assertIn("mode: artifact", completed.stdout)


if __name__ == "__main__":
    unittest.main()
