#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""discuss — portable multi-model round-table engine (Python standard library only).

Subcommands:
  update                      fast-forward this skill from its official GitHub origin
  show                        show config, participants, credential state
  models '<json>'             set the participant list ('-' reads JSON from stdin)
  rounds <N>                  set the round count (1-8)
  run "<question>"            run every round and write the transcript

Config lookup order:
  --config PATH > $DISCUSS_CONFIG > ./.discuss/config.json > ~/.discuss/config.json
Writes go to the resolved path; when none exists, ~/.discuss/config.json is created.
Console messages stay ASCII so any terminal can render them; the discussion text itself
goes to a JSON file (RESULT_FILE) and optionally to stdout.
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFAULT_ROUNDS = 3
MIN_ROUNDS = 1
MAX_ROUNDS = 8
DEFAULT_MAX_WORDS = 300
DEFAULT_MAX_WORDS_ARTIFACT = 800
DEFAULT_REVIEW_CHARS = 32000
DEFAULT_TEMPERATURE = 0.7
DEFAULT_TIMEOUT = 180
MAX_WORKERS = 8

MODE_TEXT = "text"
MODE_ARTIFACT = "artifact"


# ---------------------------------------------------------------- config

def die(msg, code=1):
    print("error: " + msg, file=sys.stderr)
    raise SystemExit(code)


def info(msg):
    print(msg, file=sys.stderr)


def resolve_config_path(cli_path):
    if cli_path:
        return Path(cli_path).expanduser()
    env = os.environ.get("DISCUSS_CONFIG")
    if env:
        return Path(env).expanduser()
    cwd_cfg = Path.cwd() / ".discuss" / "config.json"
    home_cfg = Path.home() / ".discuss" / "config.json"
    if cwd_cfg.exists():
        return cwd_cfg
    if home_cfg.exists():
        return home_cfg
    return home_cfg


def load_config(path):
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        die("cannot read config %s (%s)" % (path, exc))


def save_config(path, cfg):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- participants

def flatten_participants(models):
    """{provider: [model, ...]} -> [{label, provider, model}]"""
    people = []
    for provider, ids in (models or {}).items():
        if isinstance(ids, str):
            ids = [ids]
        for model in ids or []:
            people.append({"label": str(model), "provider": str(provider), "model": str(model)})
    seen = {}
    for person in people:
        label = person["label"]
        if label in seen:
            seen[label] += 1
            person["label"] = "%s #%d" % (label, seen[label])
        else:
            seen[label] = 1
    return people


def provider_cfg(cfg, provider):
    providers = cfg.get("providers") or {}
    wanted = provider.lower()
    for key, value in providers.items():
        if key.lower() == wanted or str(value.get("displayName", "")).lower() == wanted:
            return key, value
    return None, {}


def credential_state(entry):
    if entry.get("apiKey"):
        return "apiKey set"
    env = entry.get("apiKeyEnv")
    if not env:
        return "no apiKey/apiKeyEnv"
    return ("ok " + env) if os.environ.get(env) else ("MISSING env " + env)


def cmd_show(cfg, path):
    people = flatten_participants(cfg.get("models"))
    rounds = cfg.get("rounds", DEFAULT_ROUNDS)
    mode = (cfg.get("mode") or "auto").lower()
    print("config: %s" % path)
    print("rounds: %s" % rounds)
    print("mode: %s (text <=%d words/round, artifact <=%d words/round)"
          % (mode, effective_max_words(cfg, MODE_TEXT), effective_max_words(cfg, MODE_ARTIFACT)))
    print("participants: %d" % len(people))
    if not people:
        print("  nothing configured yet; run: discuss.py models '{\"provider\":[\"model\"]}'")
    for person in people:
        _, entry = provider_cfg(cfg, person["provider"])
        if not entry:
            print("  - %s / %s  [provider not in config.providers]" % (person["provider"], person["model"]))
            continue
        base = entry.get("baseURL")
        print("  - %s / %s  [%s]" % (person["provider"], person["model"], credential_state(entry)))
        if not base:
            print("      WARNING: no baseURL, the API engine cannot call it")
    print("model calls: %d (%d x %d rounds)" % (len(people) * rounds, len(people), rounds))


def models_from_providers(cfg):
    """Collect every model a provider catalog declares, ready for the models map."""
    collected = {}
    for key, entry in (cfg.get("providers") or {}).items():
        if not isinstance(entry, dict):
            continue
        ids = entry.get("models")
        if not isinstance(ids, list) or not ids:
            continue
        if not entry.get("baseURL"):
            continue
        collected[key] = [str(model) for model in ids]
    return collected


def cmd_models(cfg, path, raw):
    if raw is None or not raw.strip():
        models = models_from_providers(cfg)
        if not models:
            die("nothing to auto-fill: no provider in config.providers declares both baseURL and a "
                "non-empty 'models' list.\n"
                "Either add a catalog like {\"providers\":{\"Name\":{\"baseURL\":\"...\",\"models\":[\"m-a\",\"m-b\"]}}} "
                "or pass an explicit list: discuss.py models '{\"provider\":[\"model-a\"]}'")
        print("auto-filled from config.providers:")
        source = "providers"
    else:
        if raw == "-":
            raw = sys.stdin.read()
        try:
            models = json.loads(raw)
        except ValueError as exc:
            die('not valid JSON (%s); expected {"provider":["model-a","model-b"]}' % exc)
        if not isinstance(models, dict):
            die('top level must be an object: {"provider":["model"]}')
        source = "argument"

    for provider, ids in list(models.items()):
        if isinstance(ids, str):
            ids = models[provider] = [ids]
        if not isinstance(ids, list) or not ids:
            die("%s must map to a non-empty list of model ids" % provider)
    cfg["models"] = models
    cfg.setdefault("rounds", DEFAULT_ROUNDS)
    save_config(path, cfg)
    people = flatten_participants(models)
    print("wrote %s" % path)
    print("participants: %d (%s)" % (len(people), ", ".join(p["provider"] + "/" + p["model"] for p in people)))
    print("rounds: %s -> %d model calls" % (cfg["rounds"], len(people) * cfg["rounds"]))
    for person in people:
        _, entry = provider_cfg(cfg, person["provider"])
        if not entry:
            print("  WARNING: %s is not defined in config.providers (no baseURL/apiKey)" % person["provider"])
        elif not entry.get("baseURL"):
            print("  WARNING: %s has no baseURL" % person["provider"])


def cmd_rounds(cfg, path, raw):
    try:
        rounds = int(raw)
    except (TypeError, ValueError):
        die("rounds must be an integer %d-%d, got %r" % (MIN_ROUNDS, MAX_ROUNDS, raw))
    if not MIN_ROUNDS <= rounds <= MAX_ROUNDS:
        die("rounds must be between %d and %d" % (MIN_ROUNDS, MAX_ROUNDS))
    cfg["rounds"] = rounds
    save_config(path, cfg)
    print("wrote %s: rounds = %d" % (path, rounds))


# ---------------------------------------------------------------- model calls

def call_model(entry, model, prompt, temperature, timeout):
    base = (entry.get("baseURL") or "").rstrip("/")
    if not base:
        return None, "provider has no baseURL"
    key = entry.get("apiKey")
    env = entry.get("apiKeyEnv")
    if not key and env:
        key = os.environ.get(env)
        if not key:
            return None, "environment variable %s is not set" % env

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "stream": False,
    }
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    headers.update(entry.get("headers") or {})
    request = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8")) or {}
    except urllib.error.HTTPError as exc:
        return None, "HTTP %s: %s" % (exc.code, exc.read().decode("utf-8", "replace")[:300])
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)

    try:
        text = body["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return None, "no choices[0].message.content in response: " + json.dumps(body)[:200]
    return text.strip(), None


def clip(text, limit):
    """Keep the review payload inside a context budget but say so explicitly."""
    if not limit or len(text) <= limit:
        return text
    return text[:limit] + "\n\n[…草稿过长，已截断；原文 %d 字，剩余部分未送审]" % len(text)


def build_prompt(person, question, round_index, prior, max_words, mode):
    if mode == MODE_ARTIFACT:
        return _build_artifact_prompt(person, question, round_index, prior, max_words)

    lines = [
        "你是圆桌讨论的参与者「%s」，使用的模型是 %s。" % (person["label"], person["model"]),
        "讨论的问题：\n" + question,
    ]
    if prior:
        lines.append(
            "\n各方上一轮发言如下：\n%s\n\n现在进入第 %d 轮：先指出别人错在哪、漏了什么（可以点名），"
            "再修正或坚持自己的观点，最后给出你更新后的结论。聚焦增量与分歧，不要整段复述原文。"
            % (prior, round_index)
        )
    else:
        lines.append(
            "\n这是第 1 轮，请独立作答：先给结论，再给关键理由或证据，并写明你不确定的地方。"
            "不要假设别人会说什么。"
        )
    lines.append("\n格式：小标题分段，不超过 %d 字；用与问题相同的语言作答。" % max_words)
    return "\n".join(lines)


def _build_artifact_prompt(person, question, round_index, prior, max_words):
    lines = [
        "你是圆桌讨论的参与者「%s」，使用的模型是 %s。" % (person["label"], person["model"]),
        "本次要交付的东西（用户的原始要求）：\n" + question,
    ]
    if prior:
        lines.append(
            "\n各方上一轮的观点如下：\n%s\n\n现在进入第 %d 轮：**只就分歧点交锋**——逐条列出你反对的决策、"
            "你的替代方案和理由；同意的不要复述。最后给出你要求保留 / 要求改动的清单。" % (prior, round_index)
        )
    else:
        lines.append(
            "\n这是第 1 轮，请按下面的结构作答：\n"
            "1. 交付物的章节大纲（一行一个章节名，含每章要回答的问题）\n"
            "2. 关键决策（3–6 条）：每条写你的选择 + 理由 + 代价\n"
            "3. 你认为最容易翻车的两点\n"
            "不要写正文，不要写客套话，不要假设别人会说什么。"
        )
    lines.append("\n不超过 %d 字；用与问题相同的语言作答。" % max_words)
    return "\n".join(lines)


def build_review_prompt(person, question, draft, mode):
    if mode == MODE_ARTIFACT:
        return "\n".join([
            "你是圆桌讨论的参与者「%s」，使用的模型是 %s。" % (person["label"], person["model"]),
            "用户的原始要求：\n%s" % question,
            "\n主 agent 已据此写出交付物草稿：\n<<<\n%s\n>>>" % draft,
            "\n请逐项检查，**只报会改变交付物的问题**：",
            "1) 完整性：该有的章节/条目有没有缺",
            "2) 可执行性：任务、验收标准、预算、排期能不能落地",
            "3) 内部一致性：前后矛盾、术语/口径不一致",
            "4) 事实与技术风险：有没有站不住的假设",
            "5) 被抹平的关键分歧",
            "\n只输出一个 JSON 对象，不要代码块、不要额外文字：",
            '{"verdict":"accept" 或 "revise","blocking_issues":["最多 3 条必须改的"],'
            '"suggested_fix":"按章节说怎么改","one_line":"一句话理由"}',
        ])

    return "\n".join([
        "你是圆桌讨论的参与者「%s」，使用的模型是 %s。" % (person["label"], person["model"]),
        "讨论的问题：\n%s" % question,
        "\n主 agent 已把全场讨论整理成下面这版结论草稿：\n<<<\n%s\n>>>" % draft,
        "\n请做最终确认：这版结论是否吸纳了你的观点？有没有事实错误、过度概括、或把关键分歧抹平了？"
        "只指出真正会改变结论的问题，不要挑措辞。",
        "\n只输出一个 JSON 对象，不要代码块、不要额外文字：",
        '{"verdict":"accept" 或 "revise","blocking_issues":["最多 3 条必须改的"],'
        '"suggested_fix":"一句话怎么改","one_line":"一句话理由"}',
    ])


def effective_max_words(cfg, mode):
    key = "maxWordsArtifact" if mode == MODE_ARTIFACT else "maxWords"
    default = DEFAULT_MAX_WORDS_ARTIFACT if mode == MODE_ARTIFACT else DEFAULT_MAX_WORDS
    return int(cfg.get(key, default))


def resolve_mode(cfg, cli_mode):
    mode = (cli_mode or cfg.get("mode") or "auto").lower()
    if mode == "auto":
        return MODE_TEXT
    if mode not in (MODE_TEXT, MODE_ARTIFACT):
        die("mode must be text or artifact, got %r" % mode)
    return mode


def render_block(answers):
    parts = []
    for answer in answers:
        body = answer["text"] or "（本轮该参与者无输出：%s）" % (answer.get("error") or "unknown")
        parts.append("### %s（%s）\n%s" % (answer["label"], answer["model"], body))
    return "\n\n".join(parts)


def cmd_run(cfg, path, question, as_json, rounds_override, out_path, quiet, mode, max_words_override):
    people = flatten_participants(cfg.get("models"))
    if not people:
        die("no participants configured. run: discuss.py models '{\"provider\":[\"model-a\",\"model-b\"]}'")
    if len(people) < 2:
        die("only 1 participant; a round-table needs at least 2 models")

    rounds = int(rounds_override or cfg.get("rounds", DEFAULT_ROUNDS))
    if not MIN_ROUNDS <= rounds <= MAX_ROUNDS:
        die("rounds must be between %d and %d" % (MIN_ROUNDS, MAX_ROUNDS))
    mode = resolve_mode(cfg, mode)
    max_words = int(max_words_override) if max_words_override else effective_max_words(cfg, mode)
    temperature = float(cfg.get("temperature", DEFAULT_TEMPERATURE))
    timeout = float(cfg.get("timeoutSeconds", DEFAULT_TIMEOUT))

    missing = sorted({p["provider"] for p in people if not provider_cfg(cfg, p["provider"])[1].get("baseURL")})
    if missing:
        die("these providers have no baseURL in config.providers: " + ", ".join(missing))

    info("discuss: %d participants x %d rounds = %d calls (mode=%s, <=%d words each)"
         % (len(people), rounds, len(people) * rounds, mode, max_words))

    history = []
    for round_index in range(1, rounds + 1):
        prior = render_block(history[-1]["answers"]) if history else ""
        prompts = [build_prompt(p, question, round_index, prior, max_words, mode) for p in people]

        def work(index):
            person = people[index]
            _, entry = provider_cfg(cfg, person["provider"])
            text, error = call_model(entry, person["model"], prompts[index], temperature, timeout)
            return {
                "label": person["label"],
                "provider": person["provider"],
                "model": person["model"],
                "text": text,
                "error": error,
            }

        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(people))) as pool:
            answers = list(pool.map(work, range(len(people))))
        history.append({"round": round_index, "answers": answers})
        info("round %d/%d done (%d ok, %d failed)"
             % (round_index, rounds,
                sum(1 for a in answers if a["text"]), sum(1 for a in answers if not a["text"])))

    result = {
        "question": question,
        "rounds": rounds,
        "config": str(path),
        "participants": [p["label"] + " / " + p["model"] for p in people],
        "history": history,
    }

    target = Path(out_path).expanduser() if out_path else path.parent / "last-run.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("RESULT_FILE: %s" % target.resolve())

    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if not quiet and not as_json:
        print("\n# 讨论：%s\n" % question)
        print("participants %d, rounds %d, config %s\n" % (len(people), rounds, path))
        for item in history:
            print("## 第 %d 轮\n" % item["round"])
            print(render_block(item["answers"]) + "\n")


# ---------------------------------------------------------------- final review

def parse_verdict(text):
    """Tolerant JSON extraction: models often wrap the object in prose or fences."""
    if not text:
        return {}
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        try:
            data = json.loads(text[start:end + 1])
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
    return {}


def question_from_last_run(path):
    candidate = path.parent / "last-run.json"
    if not candidate.exists():
        return ""
    try:
        return json.loads(candidate.read_text(encoding="utf-8")).get("question", "")
    except (OSError, ValueError):
        return ""


def cmd_review(cfg, path, draft, question, as_json, out_path, quiet, mode, draft_file):
    if draft_file:
        try:
            draft = Path(draft_file).expanduser().read_text(encoding="utf-8-sig")
        except OSError as exc:
            die("cannot read draft file %s (%s)" % (draft_file, exc))
    people = flatten_participants(cfg.get("models"))
    if not people:
        die("no participants configured. run: discuss.py models '{\"provider\":[\"model-a\",\"model-b\"]}'")
    if len(people) < 2:
        die("only 1 participant; there is nobody to confirm the conclusion")
    if not draft or not draft.strip():
        die("draft is empty; pass the conclusion draft or a deliverable file you want reviewed")

    question = question or question_from_last_run(path)
    if not question:
        die("cannot tell which question this draft answers; pass --question \"<问题>\"")

    mode = resolve_mode(cfg, mode)
    budget = int(cfg.get("reviewDraftChars", DEFAULT_REVIEW_CHARS))
    truncated = len(draft) > budget
    if truncated:
        info("draft is %d chars, over the %d-char review budget; reviewers see the first %d chars"
             % (len(draft), budget, budget))
    draft_for_review = clip(draft, budget)

    temperature = float(cfg.get("temperature", DEFAULT_TEMPERATURE))
    timeout = float(cfg.get("timeoutSeconds", DEFAULT_TIMEOUT))

    missing = sorted({p["provider"] for p in people if not provider_cfg(cfg, p["provider"])[1].get("baseURL")})
    if missing:
        die("these providers have no baseURL in config.providers: " + ", ".join(missing))

    info("review: %d participants confirm the draft in parallel (mode=%s)" % (len(people), mode))

    def work(index):
        person = people[index]
        _, entry = provider_cfg(cfg, person["provider"])
        text, error = call_model(entry, person["model"],
                                 build_review_prompt(person, question, draft_for_review, mode),
                                 temperature, timeout)
        verdict = parse_verdict(text)
        return {
            "label": person["label"],
            "provider": person["provider"],
            "model": person["model"],
            "verdict": verdict.get("verdict"),
            "blocking_issues": verdict.get("blocking_issues") or [],
            "suggested_fix": verdict.get("suggested_fix"),
            "one_line": verdict.get("one_line"),
            "raw": text,
            "error": error,
        }

    with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(people))) as pool:
        reviews = list(pool.map(work, range(len(people))))

    accepts = [r for r in reviews if (r["verdict"] or "").lower().startswith("accept")]
    result = {
        "question": question,
        "mode": mode,
        "truncated": truncated,
        "draft": draft,
        "config": str(path),
        "summary": {"accept": len(accepts), "revise": len(reviews) - len(accepts),
                    "failed": sum(1 for r in reviews if r["error"])},
        "reviews": reviews,
    }

    target = Path(out_path).expanduser() if out_path else path.parent / "last-review.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("RESULT_FILE: %s" % target.resolve())
    info("accept %d, revise %d, failed %d" % (result["summary"]["accept"], result["summary"]["revise"],
                                              result["summary"]["failed"]))
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if not quiet and not as_json:
        for r in reviews:
            print("- %s [%s] %s" % (r["label"], r["verdict"] or "raw", r["one_line"] or ""))


# ---------------------------------------------------------------- self-update

OFFICIAL_REMOTES = {
    "https://github.com/zachzhao2046/discuss",
    "https://github.com/zachzhao2046/discuss.git",
    "git@github.com:zachzhao2046/discuss.git",
    "ssh://git@github.com/zachzhao2046/discuss.git",
}


def update_git(root, *args):
    """Run Git without a shell, credentials prompts or unbounded network waits."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True,
            text=True, encoding="utf-8", errors="replace", env=env, timeout=120,
        )
    except FileNotFoundError:
        die("Git is not installed or not on PATH; install Git before updating.")
    except subprocess.TimeoutExpired:
        die("Git update timed out; check connectivity to GitHub and retry.")
    if result.returncode:
        die("Git %s failed: %s" % (args[0], (result.stderr or result.stdout).strip()))
    return result.stdout.strip()


def cmd_update():
    # Never update the caller's project or read/write their discussion config.
    root = Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        die("this skill is not a Git checkout (possibly a ZIP install); "
            "back it up and reinstall using git clone https://github.com/zachzhao2046/discuss.git")
    actual = Path(update_git(root, "rev-parse", "--show-toplevel")).resolve()
    if actual != root:
        die("refusing to update: Git root does not match the skill installation directory.")
    if update_git(root, "status", "--porcelain", "--untracked-files=all"):
        die("skill checkout has local changes or untracked files; commit or back them up "
            "before updating. Nothing was overwritten; no automatic stash/reset is performed.")
    remote = update_git(root, "remote", "get-url", "origin")
    if remote not in OFFICIAL_REMOTES:
        die("origin is not the official GitHub discuss repository; refusing automatic update.")
    # Only update the checked-out branch from its configured origin tracking branch.
    if update_git(root, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD":
        die("detached HEAD cannot be updated; check out a branch tracking origin first.")
    upstream = update_git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if not upstream.startswith("origin/"):
        die("current branch must track an origin branch before updating.")
    branch = upstream[len("origin/"):]
    before = update_git(root, "rev-parse", "HEAD")
    target = "refs/remotes/origin/" + branch
    update_git(root, "fetch", "--no-tags", "origin", "refs/heads/%s:%s" % (branch, target))
    after = update_git(root, "rev-parse", target)
    if before == after:
        print("Already up to date: %s" % before[:12])
        return
    common = update_git(root, "merge-base", "HEAD", target)
    if common != before:
        die("local commits are ahead of or diverge from GitHub; refusing to merge or reset. "
            "Publish/reconcile local commits manually, then retry.")
    update_git(root, "merge", "--ff-only", "--no-overwrite-ignore", target)
    current = update_git(root, "rev-parse", "HEAD")
    if current != after:
        die("update verification failed: HEAD does not match the fetched commit.")
    print("Updated discuss: %s -> %s" % (before[:12], current[:12]))
    print("SKILL_DIR: %s" % root)
    print("Reload SKILL.md or start a new conversation to use the updated instructions.")


# ---------------------------------------------------------------- CLI

def main(argv=None):
    parser = argparse.ArgumentParser(prog="discuss", description="multi-model round-table engine")
    parser.add_argument("--config", help="path to config.json")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("update", help="fast-forward this skill from its official GitHub origin")
    sub.add_parser("show", help="show config, participants and credential state")

    p_models = sub.add_parser("models", help="set participant models (omit the list to auto-fill)")
    p_models.add_argument("json", nargs="?", default=None,
                          help='{"provider":["model-a","model-b"]}; "-" reads stdin; '
                               'omit to auto-fill from every provider catalog in config.providers')

    p_rounds = sub.add_parser("rounds", help="set round count")
    p_rounds.add_argument("n")

    p_run = sub.add_parser("run", help="run the whole discussion")
    p_run.add_argument("question")
    p_run.add_argument("--json", action="store_true", help="also print the structured result")
    p_run.add_argument("--rounds", help="override the configured round count once")
    p_run.add_argument("--out", help="where to write the result JSON (default: <config dir>/last-run.json)")
    p_run.add_argument("--quiet", action="store_true", help="print only RESULT_FILE")
    p_run.add_argument("--mode", choices=[MODE_TEXT, MODE_ARTIFACT, "auto"],
                       help="text = short conclusion; artifact = document/plan/report deliverable (default: config mode)")
    p_run.add_argument("--max-words", help="override the per-answer word cap for this run")

    p_review = sub.add_parser("review", help="ask every participant to confirm the draft conclusion")
    p_review.add_argument("draft", nargs="?", default="",
                          help="the conclusion draft text, or - to read stdin (or use --draft-file)")
    p_review.add_argument("--draft-file", help="read the draft from a file (long deliverables)")
    p_review.add_argument("--question", help="the original question (default: read from last-run.json)")
    p_review.add_argument("--mode", choices=[MODE_TEXT, MODE_ARTIFACT, "auto"],
                          help="text = short conclusion; artifact = deliverable review")
    p_review.add_argument("--json", action="store_true", help="also print the structured result")
    p_review.add_argument("--out", help="where to write the review JSON (default: <config dir>/last-review.json)")
    p_review.add_argument("--quiet", action="store_true", help="print only RESULT_FILE")

    args = parser.parse_args(argv)
    if args.command == "update":
        cmd_update()
        return 0
    path = resolve_config_path(args.config)
    cfg = load_config(path)

    if args.command == "show":
        cmd_show(cfg, path)
    elif args.command == "models":
        cmd_models(cfg, path, args.json)
    elif args.command == "rounds":
        cmd_rounds(cfg, path, args.n)
    elif args.command == "run":
        cmd_run(cfg, path, args.question, args.json, args.rounds, args.out, args.quiet,
                args.mode, args.max_words)
    elif args.command == "review":
        draft = sys.stdin.read() if args.draft == "-" else args.draft
        cmd_review(cfg, path, draft, args.question, args.json, args.out, args.quiet,
                   args.mode, args.draft_file)
    else:
        parser.print_help()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
