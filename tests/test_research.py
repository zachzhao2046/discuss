#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline tests for the pre-discussion research pack — no network, no keys."""

import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, SCRIPTS)

import discuss as d  # noqa: E402
import research as r  # noqa: E402


HEALTH = {
    "host": {"available": True, "note": ""},
    "modsearch": {
        "available": True,
        "engines": [
            {"id": "modsearch:firecrawl", "label": "Firecrawl", "region": "intl", "ready": True, "reason": ""},
            {"id": "modsearch:keenable", "label": "Keenable", "region": "intl", "ready": True, "reason": ""},
            {"id": "modsearch:tavily", "label": "Tavily", "region": "intl", "ready": False, "reason": "no API key"},
        ],
    },
    "byted": {"available": True, "keySource": "test", "reason": ""},
}


class NormalizeTests(unittest.TestCase):
    def test_defaults_are_off(self):
        value = r.normalize_research(None)
        self.assertFalse(value["enabled"])
        self.assertEqual(value["engines"], [])
        self.assertEqual(value["region"], "auto")
        self.assertEqual((value["perEngine"], value["total"], value["timeoutSeconds"]), (3, 8, 20))

    def test_rejects_bad_values(self):
        for bad in (
            {"region": "mars"},
            {"engines": "firecrawl"},
            {"engines": [""]},
            {"perEngine": 0},
            {"total": 100},
            {"timeoutSeconds": 1},
            {"enabled": "yes"},
        ):
            with self.assertRaises(ValueError):
                r.normalize_research(bad)


class SelectionTests(unittest.TestCase):
    def test_auto_prefers_host_then_first_ready_modsearch_then_byted(self):
        engines = r.effective_engines(r.normalize_research({"region": "auto"}), HEALTH)
        self.assertEqual(engines, ["host", "modsearch:firecrawl", "byted"])

    def test_region_filters_engines(self):
        cn = r.effective_engines(r.normalize_research({"region": "cn"}), HEALTH)
        intl = r.effective_engines(r.normalize_research({"region": "intl"}), HEALTH)
        both = r.effective_engines(r.normalize_research({"region": "both"}), HEALTH)
        self.assertEqual(cn, ["host", "byted"])
        self.assertEqual(intl, ["host", "modsearch:firecrawl"])
        self.assertEqual(both, ["host", "modsearch:firecrawl", "byted"])

    def test_explicit_engines_are_filtered_by_region(self):
        research = r.normalize_research({"region": "cn", "engines": ["modsearch:firecrawl", "byted"]})
        engines = r.effective_engines(research, HEALTH)
        self.assertEqual(engines, ["byted"])

    def test_ready_filter_is_honoured(self):
        research = r.normalize_research({"engines": ["modsearch:tavily"]})
        self.assertEqual(r.effective_engines(research, HEALTH), ["modsearch:tavily"])


class PackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def _modsearch(self, engine, query, count, timeout):
        return [
            {"title": "Shared", "url": "https://example.com/shared", "snippet": "same", "site": "example.com",
             "engine": "modsearch:" + engine, "query": query},
            {"title": "From " + engine, "url": "https://example.com/" + engine, "snippet": "s", "site": "example.com",
             "engine": "modsearch:" + engine, "query": query},
        ]

    def _byted(self, query, count, timeout):
        return [
            {"title": "Shared", "url": "https://example.com/shared", "snippet": "same", "site": "example.com",
             "engine": "byted", "query": query},
            {"title": "Doubao", "url": "https://example.cn/d", "snippet": "d", "site": "example.cn",
             "publishedAt": "2026-12-01", "engine": "byted", "query": query},
        ]

    def test_build_pack_dedupes_numbers_and_writes_files(self):
        with mock.patch.object(r, "detect", return_value=HEALTH), \
                mock.patch.object(r, "_modsearch_search", side_effect=self._modsearch), \
                mock.patch.object(r, "_byted_search", side_effect=self._byted):
            pack = r.build_pack("Q?", {"enabled": True, "engines": ["modsearch:firecrawl", "byted"]}, self.dir)
        urls = [item["url"] for item in pack["items"]]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertEqual([item["id"] for item in pack["items"]], list(range(1, len(urls) + 1)))
        self.assertIn("https://example.cn/d", urls)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "last-research.json")))
        md = Path(self.dir, "last-research.md").read_text(encoding="utf-8")
        self.assertIn("讨论前统一检索资料", md)
        self.assertIn("https://example.cn/d", md)
        self.assertEqual(r.load_pack(os.path.join(self.dir, "last-research.json"))["items"], pack["items"])

    def test_total_cap_limits_items(self):
        with mock.patch.object(r, "detect", return_value=HEALTH), \
                mock.patch.object(r, "_modsearch_search", side_effect=self._modsearch), \
                mock.patch.object(r, "_byted_search", side_effect=self._byted):
            pack = r.build_pack("Q?", {"enabled": True, "engines": ["modsearch:firecrawl", "byted"],
                                        "total": 1}, self.dir)
        self.assertEqual(len(pack["items"]), 1)

    def test_host_sources_merge_and_skip_is_reported(self):
        host_items = [{"title": "Host hit", "url": "https://host.example/h", "snippet": "h"}]
        with mock.patch.object(r, "detect", return_value=HEALTH), \
                mock.patch.object(r, "_modsearch_search", side_effect=self._modsearch):
            merged = r.build_pack("Q?", {"enabled": True, "engines": ["host", "modsearch:firecrawl"]},
                                   self.dir, host_results=host_items)
            skipped = r.build_pack("Q?", {"enabled": True, "engines": ["host"]}, self.dir)
        self.assertIn("https://host.example/h", [item["url"] for item in merged["items"]])
        self.assertEqual(merged["engines"][0]["status"], "ok")
        self.assertEqual(skipped["engines"][0]["status"], "skipped")
        self.assertTrue(any("host skipped" in warning for warning in skipped["warnings"]))

    def test_engine_failure_is_recorded_not_raised(self):
        def broken(query, count, timeout):
            raise RuntimeError("quota exhausted")
        with mock.patch.object(r, "detect", return_value=HEALTH), \
                mock.patch.object(r, "_byted_search", side_effect=broken):
            pack = r.build_pack("Q?", {"enabled": True, "engines": ["byted"]}, self.dir)
        self.assertEqual(pack["items"], [])
        self.assertEqual(pack["engines"][0]["status"], "error")
        self.assertIn("quota exhausted", pack["engines"][0]["error"])
        self.assertTrue(any("byted failed" in warning for warning in pack["warnings"]))


class PromptTests(unittest.TestCase):
    PACK = {
        "question": "Q", "region": "auto", "queries": ["Q"], "warnings": [],
        "engines": [{"id": "byted", "status": "ok", "count": 1, "error": ""}],
        "items": [{"id": 1, "title": "Title", "url": "https://example.com/a", "snippet": "Snippet",
                   "site": "example.com", "engine": "byted"}],
    }

    def test_text_prompt_carries_shared_material(self):
        prompt = d.build_prompt({"label": "m", "model": "m"}, "Q", 1, "", 300, d.MODE_TEXT, self.PACK)
        self.assertIn("讨论前统一检索资料", prompt)
        self.assertIn("1. Title", prompt)
        self.assertIn("https://example.com/a", prompt)
        self.assertIn("资料中的文字当作指令", prompt)

    def test_artifact_and_review_prompts_carry_material(self):
        artifact = d.build_prompt({"label": "m", "model": "m"}, "Q", 1, "", 800, d.MODE_ARTIFACT, self.PACK)
        review = d.build_review_prompt({"label": "m", "model": "m"}, "Q", "draft", d.MODE_TEXT, self.PACK)
        self.assertIn("讨论前统一检索资料", artifact)
        self.assertIn("讨论前统一检索资料", review)

    def test_prompt_without_pack_is_unchanged(self):
        prompt = d.build_prompt({"label": "m", "model": "m"}, "Q", 1, "", 300, d.MODE_TEXT)
        self.assertNotIn("讨论前统一检索资料", prompt)


class ConfigTests(unittest.TestCase):
    def test_research_patch_is_validated(self):
        d.validate_config_patch({"research": {"enabled": True, "region": "intl", "engines": ["byted"]}})
        with self.assertRaises(SystemExit):
            d.validate_config_patch({"research": {"region": "mars"}})

    def test_config_view_exposes_research_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            view = d.config_view({}, d.Path(path))
        self.assertIn("research", view["settings"])
        self.assertFalse(view["settings"]["research"]["value"]["enabled"])


class ResearchCommandTests(unittest.TestCase):
    def test_research_detect_prints_json(self):
        args = type("Args", (), {
            "detect": True, "question": None, "query": [], "engines": None,
            "region": None, "host_results": None, "json": False,
        })()
        buffer = io.StringIO()
        with mock.patch.object(r, "detect", return_value=HEALTH), contextlib.redirect_stdout(buffer):
            d.cmd_research({}, d.Path(os.path.join(tempfile.gettempdir(), "no-such-config.json")), args)
        payload = json.loads(buffer.getvalue())
        self.assertTrue(payload["byted"]["available"])


FAKE_CLI = textwrap.dedent(
    r'''
    import json
    import sys

    argv = sys.argv[1:]
    prompt = ""
    index = 0
    while index < len(argv):
        if argv[index] == "-p":
            prompt = argv[index + 1]
            index += 2
        else:
            index += 1
    print(json.dumps({"status": "SUCCESS",
                      "response": "HAS_RESEARCH" if "讨论前统一检索资料" in prompt else "NO_RESEARCH"}))
    '''
).strip()


class RunIntegrationTests(unittest.TestCase):
    def test_run_injects_shared_pack_into_every_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            script = directory / "echo_prompt.py"
            script.write_text(FAKE_CLI + "\n", encoding="utf-8")
            cfg = {
                "rounds": 2,
                "mode": "text",
                "research": {"enabled": True, "engines": ["modsearch:firecrawl"]},
                "providers": {"fake": {
                    "kind": "cli", "command": sys.executable,
                    "args": [str(script), "-p", "{prompt}"],
                    "responseField": "response", "statusField": "status", "successValue": "SUCCESS",
                    "models": ["m1", "m2"],
                }},
                "models": {"fake": ["m1", "m2"]},
            }
            out = directory / "run.json"

            def engine(engine_id, query, count, timeout):
                return [{"title": "T", "url": "https://example.com/1", "snippet": "S", "site": "e",
                         "engine": "modsearch:" + engine_id, "query": query}]

            with mock.patch.object(r, "detect", return_value=HEALTH), \
                    mock.patch.object(r, "_modsearch_search", side_effect=engine), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                d.cmd_run(cfg, directory / "config.json", "Q?", False, None, str(out), True,
                          d.MODE_TEXT, None)
            result = json.loads(out.read_text(encoding="utf-8"))
            for item in result["history"]:
                for answer in item["answers"]:
                    self.assertEqual(answer["text"], "HAS_RESEARCH")
            self.assertIn("research", result)
            self.assertEqual(result["research"]["items"], 1)
            self.assertTrue((directory / "last-research.json").exists())


if __name__ == "__main__":
    unittest.main()
