#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""discuss — portable multi-model round-table engine (Python standard library only).

Subcommands:
  help                        print the installed README (default when no command)
  update                      fast-forward this skill from its official GitHub origin
  config                      wizard data; --set applies a confirmed settings patch
  show                        show config, participants, credential state
  models '<json>'             set the participant list ('-' reads JSON from stdin)
  model-add 'provider:model'   add one participant by ID or catalog display name
  model-remove 'provider:model' remove one participant
  rounds <N>                  set the round count (1-8)
  run "<question>"            run every round and write the transcript

Config lookup order:
  --config PATH > $DISCUSS_CONFIG > ./.discuss/config.json > ~/.discuss/config.json
Writes go to the resolved path; when none exists, ~/.discuss/config.json is created.
Console messages stay ASCII so any terminal can render them; the discussion text itself
goes to a JSON file (RESULT_FILE) and optionally to stdout.
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
try:
    import research as research_lib
except Exception:  # noqa: BLE001 - a checkout without research.py still runs plain discussions
    research_lib = None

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
    if research_lib is not None:
        try:
            research = research_lib.normalize_research(cfg.get("research"))
        except ValueError as exc:
            print("research: INVALID (%s)" % exc)
        else:
            print("research: %s | region=%s | engines=%s | <=%d items (%d/engine, %ss) | roundExtra=%s"
                  % ("on" if research["enabled"] else "off", research["region"],
                     ", ".join(research["engines"]) or "auto", research["total"],
                     research["perEngine"], research["timeoutSeconds"],
                     "on" if research["roundExtra"] else "off"))
    print("participants: %d" % len(people))
    if not people:
        print("  nothing configured yet; run: discuss.py models '{\"provider\":[\"model\"]}'")
    for person in people:
        _, entry = provider_cfg(cfg, person["provider"])
        if not entry:
            print("  - %s / %s  [provider not in config.providers]" % (person["provider"], person["model"]))
            continue
        if is_cli_provider(entry):
            executable = resolve_cli(entry)
            if executable:
                print("  - %s / %s  [cli ok: %s]" % (person["provider"], person["model"], executable))
            else:
                print("  - %s / %s  [cli MISSING: %s]"
                      % (person["provider"], person["model"], entry.get("command") or "?"))
                print("      WARNING: set providers.%s.command to an absolute path or add fallbackCommands"
                      % person["provider"])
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
        if not entry.get("baseURL") and not is_cli_provider(entry):
            continue
        model_ids = [model for model, aliases in catalog_models(entry)]
        if model_ids:
            collected[key] = model_ids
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
            print("  WARNING: %s is not defined in config.providers (no baseURL/apiKey/kind)" % person["provider"])
        elif is_cli_provider(entry):
            if not resolve_cli(entry):
                print("  WARNING: %s CLI not found (%s)" % (person["provider"], entry.get("command") or "?"))
        elif not entry.get("baseURL"):
            print("  WARNING: %s has no baseURL" % person["provider"])


def catalog_models(entry):
    """Accept ID strings or {id, displayName/name} records in provider catalogs."""
    records = []
    for item in entry.get("models") or []:
        if isinstance(item, str):
            records.append((item, []))
        elif isinstance(item, dict) and isinstance(item.get("id"), str):
            records.append((item["id"], [item.get("displayName"), item.get("name")]))
    return records


def match_identity(wanted, records, kind):
    """IDs take priority; aliases are exact, case-insensitive and never fuzzy."""
    ids = {key for key, aliases in records if key == wanted}
    if not ids:
        ids = {key for key, aliases in records if key.casefold() == wanted.casefold()}
    if not ids:
        ids = {key for key, aliases in records
               if any(isinstance(alias, str) and alias.casefold() == wanted.casefold() for alias in aliases)}
    if len(ids) > 1:
        die("ambiguous %s %r; use an exact ID: %s" % (kind, wanted, ", ".join(sorted(ids))))
    return next(iter(ids)) if ids else None


def cmd_model_change(cfg, path, selector, adding):
    if ":" not in selector:
        die("expected provider:model (provider/model ID or display name)")
    provider_text, model_text = (part.strip() for part in selector.split(":", 1))
    if not provider_text or not model_text:
        die("provider and model must both be non-empty: provider:model")
    providers = cfg.get("providers") or {}
    models = cfg.get("models") or {}
    if not isinstance(providers, dict) or not isinstance(models, dict):
        die("config.providers and config.models must be objects")
    provider_records = [(key, [entry.get("displayName"), entry.get("name")])
                        for key, entry in providers.items() if isinstance(entry, dict)]
    # Resolve stored legacy display-name keys through the same catalog.
    def provider_id(value):
        return match_identity(value, provider_records, "provider") or value

    known = provider_records + [(provider_id(key), [key]) for key in models]
    provider = match_identity(provider_text, known, "provider") or provider_text
    entry = providers.get(provider) or {}
    model_records = catalog_models(entry) if isinstance(entry, dict) else []
    current = {}
    for key, values in models.items():
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            die("config.models entries must be model ID lists")
        current[key] = list(values)
    matching_keys = [key for key in current if provider_id(key) == provider]
    for key in matching_keys:
        model_records.extend((value, []) for value in current[key])
    model = match_identity(model_text, model_records, "model") or model_text
    selected = []
    for key in matching_keys:
        for value in current[key]:
            value = match_identity(value, model_records, "model") or value
            if value not in selected:
                selected.append(value)
    present = model in selected
    if adding == present:
        print("No change: %s:%s %s" % (provider, model, "already participates" if adding else "is not participating"))
        return
    if adding:
        selected.append(model)
    else:
        selected.remove(model)
    # Touch only this provider's selection; all unrelated config is preserved.
    for key in matching_keys:
        del current[key]
    if selected:
        current[provider] = selected
    updated = dict(cfg, models=current)
    save_config(path, updated)
    count = len(flatten_participants(current))
    print("%s %s:%s" % ("Added" if adding else "Removed", provider, model))
    print("config: %s" % path)
    print("participants: %d" % count)
    if count < 2:
        print("WARNING: a round-table needs at least 2 participants before running.")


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


# ---------------------------------------------------------------- CLI participants
#
# A provider entry with kind="cli" is a local agent command (agy, claude, codex ...)
# instead of an HTTP chat endpoint. The engine runs it once per participant per round
# and reads the answer from JSON stdout or, failing that, from the raw stdout text.
#
#   "antigravity-cli": {
#     "kind": "cli",
#     "command": "agy",
#     "fallbackCommands": ["%LOCALAPPDATA%/agy/bin/agy.exe"],
#     "args": ["-p", "{prompt}", "--output-format", "json", "--model", "{model}"],
#     "resumeArgs": ["--conversation", "{session}"],
#     "responseField": "response",
#     "sessionField": "conversation_id",
#     "statusField": "status",
#     "successValue": "SUCCESS"
#   }

CLI_KIND_ALIASES = {"cli", "command", "local", "local-cli"}


def is_cli_provider(entry):
    if not isinstance(entry, dict):
        return False
    kind = str(entry.get("kind") or "http").strip().lower()
    return kind in CLI_KIND_ALIASES


def expand_value(value):
    """Expand ~, $VAR / ${VAR} and %VAR% so Windows install paths work from config."""
    return os.path.expanduser(os.path.expandvars(str(value)))


def resolve_cli(entry):
    """Return the executable path, or None. Absolute paths win, then PATH lookups."""
    names = []
    command = entry.get("command")
    if isinstance(command, str) and command.strip():
        names.append(command)
    fallbacks = entry.get("fallbackCommands") or []
    if isinstance(fallbacks, str):
        fallbacks = [fallbacks]
    names.extend([item for item in fallbacks if isinstance(item, str) and item.strip()])
    for name in names:
        candidate = expand_value(name)
        if os.path.dirname(candidate):
            candidate = os.path.normpath(candidate)
            if os.path.isfile(candidate):
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    return None


def _fill_placeholders(template, model, session, prompt):
    text = str(template)
    return (text.replace("{prompt}", prompt)
                .replace("{model}", str(model))
                .replace("{session}", session or ""))


def build_cli_argv(entry, executable, model, session, prompt, stdin_prompt):
    argv = [executable]
    fill = "" if stdin_prompt else prompt
    for item in entry.get("args") or []:
        filled = _fill_placeholders(item, model, session, fill)
        if stdin_prompt and not str(filled).strip():
            continue
        argv.append(filled)
    if session:
        for item in entry.get("resumeArgs") or []:
            argv.append(_fill_placeholders(item, model, session, prompt))
    return argv


def get_field(data, dotted):
    current = data
    for part in str(dotted).split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def parse_cli_response(entry, stdout):
    """-> (text, data, error). Falls back to raw stdout when no responseField is set."""
    body = (stdout or "").strip()
    if not body:
        return None, None, "CLI printed nothing to stdout"
    field = entry.get("responseField")
    if not field:
        return body, None, None
    data = None
    try:
        data = json.loads(body)
    except ValueError:
        for line in reversed(body.splitlines()):
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                data = json.loads(line)
                break
            except ValueError:
                continue
    if not isinstance(data, dict):
        return None, None, "CLI output is not a JSON object: " + body[-200:]
    status_field = entry.get("statusField")
    success_value = entry.get("successValue")
    if status_field and success_value is not None:
        actual = get_field(data, status_field)
        if str(actual) != str(success_value):
            detail = get_field(data, entry.get("errorField") or "error") or "no error text"
            return None, data, "CLI reported %s=%s (%s)" % (status_field, actual, detail)
    text = get_field(data, field)
    if text is None:
        return None, data, "CLI JSON has no %r field: %s" % (field, body[-200:])
    return str(text).strip(), data, None


def call_cli(entry, model, prompt, timeout, sessions, session_key, provider_id):
    executable = resolve_cli(entry)
    if not executable:
        return None, ("CLI for provider %r not found; set providers.%s.command to an absolute path "
                      "or add fallbackCommands" % (provider_id, provider_id))
    session = sessions.get(session_key)
    stdin_prompt = str(entry.get("promptVia") or "argv").lower() == "stdin"
    argv = build_cli_argv(entry, executable, model, session, prompt, stdin_prompt)
    if os.name == "nt" and executable.lower().endswith((".cmd", ".bat")):
        argv = ["cmd", "/c"] + argv
    extra_env = entry.get("env")
    env = None
    if isinstance(extra_env, dict) and extra_env:
        env = dict(os.environ)
        env.update({str(k): expand_value(v) for k, v in extra_env.items()})
    cwd = expand_value(entry["cwd"]) if entry.get("cwd") else None
    try:
        proc = subprocess.run(argv, input=prompt if stdin_prompt else None,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, cwd=cwd, env=env)
    except subprocess.TimeoutExpired:
        return None, "CLI timed out after %ss" % timeout
    except FileNotFoundError:
        return None, "cannot run CLI: %s not found" % executable
    except OSError as exc:
        return None, "cannot run CLI (%s): %s" % (executable, exc)
    if proc.returncode:
        detail = (proc.stderr or "").strip() or (proc.stdout or "").strip()
        return None, "CLI exited %d: %s" % (proc.returncode, (detail or "no output")[-300:])
    text, data, error = parse_cli_response(entry, proc.stdout)
    if error:
        return None, error
    session_field = entry.get("sessionField")
    if session_field and isinstance(data, dict):
        new_session = get_field(data, session_field)
        if isinstance(new_session, str) and new_session.strip():
            sessions[session_key] = new_session.strip()
    return text, None


def call_participant(entry, person, prompt, temperature, timeout, sessions):
    if is_cli_provider(entry):
        key = person["provider"] + "::" + person["model"]
        return call_cli(entry, person["model"], prompt, timeout, sessions, key, person["provider"])
    return call_model(entry, person["model"], prompt, temperature, timeout)


def provider_diagnostics(cfg, people):
    """Return (providers missing baseURL, CLI providers whose command cannot be resolved)."""
    missing, cli_missing = [], []
    for person in people:
        provider_id, entry = provider_cfg(cfg, person["provider"])
        if is_cli_provider(entry):
            if not resolve_cli(entry):
                label = provider_id or person["provider"]
                if label not in [item[0] for item in cli_missing]:
                    cli_missing.append((label, str(entry.get("command") or "?")))
        elif not entry.get("baseURL"):
            if person["provider"] not in missing:
                missing.append(person["provider"])
    return sorted(missing), cli_missing


def clip(text, limit):
    """Keep the review payload inside a context budget but say so explicitly."""
    if not limit or len(text) <= limit:
        return text
    return text[:limit] + "\n\n[…草稿过长，已截断；原文 %d 字，剩余部分未送审]" % len(text)


def research_block(pack):
    """The shared material block, or '' when no pack is attached."""
    if research_lib is None or not isinstance(pack, dict) or not isinstance(pack.get("items"), list):
        return ""
    return research_lib.format_pack_markdown(pack)


def build_prompt(person, question, round_index, prior, max_words, mode, research=None):
    if mode == MODE_ARTIFACT:
        return _build_artifact_prompt(person, question, round_index, prior, max_words, research)

    lines = [
        "你是圆桌讨论的参与者「%s」，使用的模型是 %s。" % (person["label"], person["model"]),
        "讨论的问题：\n" + question,
    ]
    block = research_block(research)
    if block:
        lines.append("\n" + block)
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


def _build_artifact_prompt(person, question, round_index, prior, max_words, research=None):
    lines = [
        "你是圆桌讨论的参与者「%s」，使用的模型是 %s。" % (person["label"], person["model"]),
        "本次要交付的东西（用户的原始要求）：\n" + question,
    ]
    block = research_block(research)
    if block:
        lines.append("\n" + block)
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


def build_review_prompt(person, question, draft, mode, research=None):
    block = research_block(research)
    context = ("\n" + block) if block else ""
    if mode == MODE_ARTIFACT:
        return "\n".join([
            "你是圆桌讨论的参与者「%s」，使用的模型是 %s。" % (person["label"], person["model"]),
            "用户的原始要求：\n%s" % question,
            context,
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
        context,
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


def cmd_run(cfg, path, question, as_json, rounds_override, out_path, quiet, mode, max_words_override,
            research_file=None):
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

    missing, cli_missing = provider_diagnostics(cfg, people)
    if missing:
        die("these providers have no baseURL in config.providers: " + ", ".join(missing))
    if cli_missing:
        die("these CLI participants cannot be found: "
            + ", ".join("%s (command %s)" % item for item in cli_missing)
            + "\nFix providers.<name>.command or add fallbackCommands with an absolute path.")

    info("discuss: %d participants x %d rounds = %d calls (mode=%s, <=%d words each)"
         % (len(people), rounds, len(people) * rounds, mode, max_words))

    research_pack = None
    research_config = {}
    if research_lib is not None:
        try:
            research_config = research_lib.normalize_research(cfg.get("research"))
        except ValueError as exc:
            die("invalid config.research: %s" % exc)
    if research_file:
        if research_lib is None:
            die("research.py is missing; cannot read --research-file")
        try:
            research_pack = research_lib.load_pack(research_file)
        except (OSError, ValueError) as exc:
            die("cannot read research pack %s (%s)" % (research_file, exc))
        info("research: using %s (%d sources, question=%r)"
             % (research_file, len(research_pack.get("items") or []), research_pack.get("question")))
    elif research_config.get("enabled"):
        if research_lib is None:
            die("config.research is enabled but research.py is missing from this skill")
        info("research: building the shared material pack (region=%s, engines=%s)"
             % (research_config.get("region"), ", ".join(research_config.get("engines") or []) or "auto"))
        research_pack = research_lib.build_pack(question, research_config, path.parent)
        info("research: %d sources; engines: %s"
             % (len(research_pack.get("items") or []),
                ", ".join("%s=%s" % (status["id"], status["count"]) for status in research_pack.get("engines") or [])))
        for warning in research_pack.get("warnings") or []:
            info("research: WARNING " + warning)

    sessions = {}
    history = []
    for round_index in range(1, rounds + 1):
        prior = render_block(history[-1]["answers"]) if history else ""
        prompts = [build_prompt(p, question, round_index, prior, max_words, mode, research_pack) for p in people]

        def work(index):
            person = people[index]
            _, entry = provider_cfg(cfg, person["provider"])
            text, error = call_participant(entry, person, prompts[index], temperature, timeout, sessions)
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
    if research_pack is not None:
        result["research"] = {
            "question": research_pack.get("question"),
            "file": str((path.parent / "last-research.json").resolve()),
            "items": len(research_pack.get("items") or []),
            "engines": research_pack.get("engines") or [],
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

    missing, cli_missing = provider_diagnostics(cfg, people)
    if missing:
        die("these providers have no baseURL in config.providers: " + ", ".join(missing))
    if cli_missing:
        die("these CLI participants cannot be found: "
            + ", ".join("%s (command %s)" % item for item in cli_missing))

    info("review: %d participants confirm the draft in parallel (mode=%s)" % (len(people), mode))

    research_pack = None
    if research_lib is not None:
        try:
            research_config = research_lib.normalize_research(cfg.get("research"))
        except ValueError:
            research_config = {}
        pack_path = path.parent / "last-research.json"
        if research_config.get("enabled") and pack_path.exists():
            try:
                pack = research_lib.load_pack(pack_path)
            except (OSError, ValueError):
                pack = None
            # Reviewers only see material that belongs to this question.
            if pack is not None and pack.get("question") == question:
                research_pack = pack
                info("research: reviewers receive the shared pack (%d sources)" % len(pack.get("items") or []))

    sessions = {}

    def work(index):
        person = people[index]
        _, entry = provider_cfg(cfg, person["provider"])
        text, error = call_participant(entry, person,
                                       build_review_prompt(person, question, draft_for_review, mode, research_pack),
                                       temperature, timeout, sessions)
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


# ---------------------------------------------------------------- configuration wizard support

CONFIG_DEFAULTS = {
    "rounds": DEFAULT_ROUNDS, "mode": "auto", "maxWords": DEFAULT_MAX_WORDS,
    "maxWordsArtifact": DEFAULT_MAX_WORDS_ARTIFACT, "reviewDraftChars": DEFAULT_REVIEW_CHARS,
    "artifactDir": "./discuss-out", "temperature": DEFAULT_TEMPERATURE,
    "timeoutSeconds": DEFAULT_TIMEOUT,
    "research": (research_lib.RESEARCH_DEFAULTS if research_lib is not None else {
        "enabled": False, "engines": [], "region": "auto", "perEngine": 3,
        "total": 8, "timeoutSeconds": 20, "roundExtra": False,
    }),
}


def config_revision(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()


def validate_host_catalog(data):
    """Validate a host adapter snapshot; never discover routes from session permissions."""
    if not isinstance(data, dict) or data.get("complete") is not True:
        die("host catalog is incomplete; refusing model replacement")
    if not isinstance(data.get("source"), str) or not data["source"].strip():
        die("host catalog requires a source description")
    providers = data.get("providers")
    if not isinstance(providers, list):
        die("host catalog providers must be a list")
    def identifier(value):
        return isinstance(value, str) and bool(value.strip())
    provider_ids = set()
    for provider in providers:
        if not isinstance(provider, dict) or not identifier(provider.get("id")):
            die("host catalog provider must have a non-empty ID")
        if provider["id"] in provider_ids:
            die("duplicate host catalog provider ID")
        provider_ids.add(provider["id"])
        if not isinstance(provider.get("models"), list):
            die("host catalog provider models must be a list")
        seen = set()
        for model in provider["models"]:
            if not isinstance(model, dict) or not identifier(model.get("id")):
                die("host catalog model must have a non-empty ID")
            if model["id"] in seen:
                die("duplicate host catalog model ID")
            seen.add(model["id"])
            if "name" in model and not identifier(model["name"]):
                die("host catalog model name must be a non-empty string")
        if "name" in provider and not identifier(provider["name"]):
            die("host catalog provider name must be a non-empty string")
    for field in ("sessionRoutes", "profileRoutes"):
        if field not in data:
            continue
        if not isinstance(data[field], list):
            die("%s must be a list (omit it if authorization is unknown)" % field)
        for route in data[field]:
            if not isinstance(route, dict) or not identifier(route.get("provider")) or not identifier(route.get("model")):
                die("%s must contain provider/model ID pairs" % field)
    if "profileEnabled" in data and type(data["profileEnabled"]) is not bool:
        die("profileEnabled must be boolean or omitted")
    return data


def host_authorization(route, snapshot):
    session = None if "sessionRoutes" not in snapshot else route in {
        (r["provider"], r["model"]) for r in snapshot["sessionRoutes"]}
    enabled = snapshot.get("profileEnabled")
    if enabled is False:
        profile = False
    elif enabled is True and "profileRoutes" in snapshot:
        profile = route in {(r["provider"], r["model"]) for r in snapshot["profileRoutes"]}
    else:
        profile = None
    state = ("current-session" if session is True else
             "new-session-required" if profile is True else
             "not-authorized" if profile is False else "unknown")
    return {"sessionAuthorized": session, "profileAuthorized": profile, "authState": state}


def config_view(cfg, path, host_catalog=None):
    """Safe wizard input: selections, defaults and catalogs, never credential values."""
    if not isinstance(cfg, dict):
        die("configuration must be a JSON object")
    providers = cfg.get("providers") or {}
    models = cfg.get("models") or {}
    if not isinstance(providers, dict) or not isinstance(models, dict):
        die("config.providers and config.models must be objects")
    source = "config.providers (declared API catalog; not full host catalog or authorization)"
    complete = False
    if host_catalog is not None:
        validate_host_catalog(host_catalog)
        source, complete = host_catalog["source"], True
        # A host snapshot is authoritative for directory enumeration; no baseURL required.
        providers = {p["id"]: {"displayName": p.get("name", p["id"]),
                                "models": [{"id": m["id"], "name": m.get("name", m["id"])}
                                           for m in p["models"]]}
                     for p in host_catalog["providers"]}
    records = [(key, [entry.get("displayName"), entry.get("name")])
               for key, entry in providers.items() if isinstance(entry, dict)]
    selected = set()
    for provider, values in models.items():
        canonical = match_identity(provider, records, "provider") or provider
        entry = providers.get(canonical) or {}
        catalog = catalog_models(entry) if isinstance(entry, dict) else []
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            die("config.models entries must be model ID lists")
        for model in values:
            selected.add((canonical, match_identity(model, catalog, "model") or model))
    options = []
    available = set()
    for provider, entry in providers.items():
        if not isinstance(entry, dict) or (
                host_catalog is None and not (entry.get("baseURL") or is_cli_provider(entry))):
            continue
        for model, aliases in catalog_models(entry):
            route = (provider, model)
            if route in available:
                continue
            available.add(route)
            options.append({"provider": provider, "providerName": entry.get("displayName") or entry.get("name") or provider,
                            "model": model, "modelName": next((a for a in aliases if a), model),
                            "selected": route in selected, "available": True})
    for provider, model in sorted(selected - available):
        options.append({"provider": provider, "providerName": provider, "model": model,
                        "modelName": model, "selected": True, "available": False})
    for option in options:
        route = (option["provider"], option["model"])
        option.update(host_authorization(route, host_catalog or {}))
    return {"config": str(path), "revision": config_revision(cfg),
            "settings": {key: {"value": cfg.get(key, default), "explicit": key in cfg}
                         for key, default in CONFIG_DEFAULTS.items()},
            "models": options, "catalogSource": source, "catalogComplete": complete}


def validate_config_patch(patch):
    if not isinstance(patch, dict):
        die("config patch must be a JSON object")
    for key, value in patch.items():
        if key == "models":
            if not isinstance(value, dict):
                die("models must be an object")
            for provider, ids in value.items():
                if not provider.strip() or not isinstance(ids, list) or not ids:
                    die("models must map non-empty provider IDs to non-empty lists (use {} to clear all)")
                if any(not isinstance(model, str) or not model.strip() for model in ids):
                    die("models entries must be non-empty model IDs")
                if len(set(ids)) != len(ids):
                    die("duplicate model IDs in provider %s" % provider)
        elif key == "mode":
            if value not in ("auto", MODE_TEXT, MODE_ARTIFACT):
                die("mode must be auto, text or artifact")
        elif key == "artifactDir":
            if not isinstance(value, str) or not value.strip():
                die("artifactDir must be a non-empty path string")
        elif key in ("rounds", "maxWords", "maxWordsArtifact", "reviewDraftChars"):
            if type(value) is not int or value < 1 or (key == "rounds" and value > MAX_ROUNDS):
                die("%s must be a positive integer%s" % (key, " between 1 and 8" if key == "rounds" else ""))
        elif key in ("temperature", "timeoutSeconds"):
            if type(value) not in (int, float) or not math.isfinite(value):
                die("%s must be a finite number" % key)
            if (key == "temperature" and not 0 <= value <= 2) or (key == "timeoutSeconds" and value <= 0):
                die("temperature must be 0-2; timeoutSeconds must be greater than zero")
        elif key == "research":
            if research_lib is None:
                die("research.py is missing; cannot validate a research setting")
            try:
                research_lib.validate_research_patch(value)
            except ValueError as exc:
                die("invalid research setting: %s" % exc)
        else:
            die("unsupported wizard setting: %s" % key)


def cmd_config(cfg, path, raw=None, expected=None, catalog_file=None):
    if not isinstance(cfg, dict):
        die("configuration must be a JSON object")
    snapshot = None
    if catalog_file is not None:
        try:
            snapshot = json.loads(Path(catalog_file).expanduser().read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            die("cannot read host catalog (%s)" % exc)
        validate_host_catalog(snapshot)
    if raw is None:
        print(json.dumps(config_view(cfg, path, snapshot), ensure_ascii=True, indent=2))
        return
    if raw == "-":
        raw = sys.stdin.read()
    try:
        patch = json.loads(raw)
    except ValueError as exc:
        die("invalid config patch JSON: %s" % exc)
    validate_config_patch(patch)
    # Re-read so a wizard doesn't silently overwrite edits made while it was open.
    latest = load_config(path)
    if not isinstance(latest, dict):
        die("configuration must be a JSON object")
    if expected is not None and config_revision(latest) != expected:
        die("configuration changed while the wizard was open; reload and confirm again")
    if snapshot is not None and "models" in patch:
        visible = config_view(latest, path, snapshot)
        known = {(row["provider"], row["model"]) for row in visible["models"]}
        proposed = {(p, m) for p, ids in patch["models"].items() for m in ids}
        if proposed - known:
            die("selection includes models outside the host catalog and existing selection; reload the catalog")
    updated = dict(latest, **patch)
    if updated == latest:
        print("No change: configuration not written.")
        return
    save_config(path, updated)
    print("Saved configuration: %s" % path)
    print("Changed settings: %s" % ", ".join(sorted(patch)))
    if "models" in patch and len(flatten_participants(patch["models"])) < 2:
        print("WARNING: a round-table needs at least 2 participants before running.")


# ---------------------------------------------------------------- CLI

def cmd_research(cfg, path, args):
    if research_lib is None:
        die("research.py is missing from this skill")
    if args.detect:
        print(json.dumps(research_lib.detect(), ensure_ascii=False, indent=2))
        return
    question = args.question or question_from_last_run(path)
    if not question:
        die("cannot tell which question to research; pass --question \"<问题>\" or run a discussion first")
    try:
        research = research_lib.normalize_research(cfg.get("research"))
    except ValueError as exc:
        die("invalid config.research: %s" % exc)
    if args.region:
        research["region"] = args.region
    pack = research_lib.build_pack(
        question, research, path.parent,
        queries=args.query or None,
        engines=research_lib.split_engine_list(args.engines),
        host_results=args.host_results,
    )
    if args.json:
        print(json.dumps(pack, ensure_ascii=False, indent=2))
        return
    print("RESEARCH_FILE: %s" % (path.parent / "last-research.json").resolve())
    print("RESEARCH_MD: %s" % (path.parent / "last-research.md").resolve())
    print("items: %d" % len(pack["items"]))
    for status in pack["engines"]:
        suffix = " - " + status["error"] if status.get("error") else ""
        print("  - %s: %s (%s)%s" % (status["id"], status["status"], status["count"], suffix))


def write_stdout(text):
    """Console encodings differ (GBK on zh-CN Windows); never crash on unprintable chars."""
    stream = sys.stdout
    try:
        stream.write(text)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "utf-8"
        payload = text.encode(encoding, "replace")
        buffer = getattr(stream, "buffer", None)
        if buffer is not None:
            buffer.write(payload)
        else:
            stream.write(payload.decode(encoding, "replace"))
    stream.flush()


def cmd_help():
    """Read the installed README, independent of cwd and discussion configuration."""
    path = Path(__file__).resolve().parent.parent / "README.md"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        die("cannot read skill README: %s" % exc)
    write_stdout(text)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="discuss", description="multi-model round-table engine")
    parser.add_argument("--config", help="path to config.json")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("help", help="print the installed skill README (also the default command)")
    sub.add_parser("update", help="fast-forward this skill from its official GitHub origin")
    sub.add_parser("show", help="show config, participants and credential state")
    p_config = sub.add_parser("config", help="wizard JSON view or validated partial settings save")
    p_config.add_argument("--set", dest="patch", help="confirmed settings patch JSON; '-' reads stdin")
    p_config.add_argument("--expect", help="revision from config view, to reject concurrent edits")
    p_config.add_argument("--catalog-file", help="trusted full host model catalog JSON snapshot; never grants authorization")

    p_models = sub.add_parser("models", help="set participant models (omit the list to auto-fill)")
    p_models.add_argument("json", nargs="?", default=None,
                          help='{"provider":["model-a","model-b"]}; "-" reads stdin; '
                               'omit to auto-fill from every provider catalog in config.providers')

    for command, help_text in (("model-add", "add one participant"),
                               ("model-remove", "remove one participant")):
        p_model = sub.add_parser(command, help=help_text)
        p_model.add_argument("selector", help="provider:model (IDs or catalog display names)")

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
    p_run.add_argument("--research-file", help="use a pre-built material pack instead of running research first")

    p_research = sub.add_parser("research", help="detect search engines or build the pre-discussion material pack")
    p_research.add_argument("--detect", action="store_true", help="print detected engines and readiness as JSON")
    p_research.add_argument("--question", help="question to research (default: last-run.json question)")
    p_research.add_argument("--query", action="append", default=[], help="query to run; repeatable (default: the question)")
    p_research.add_argument("--engines", help="comma-separated engine ids overriding config.research.engines")
    p_research.add_argument("--region", choices=["auto", "cn", "intl", "both"], help="override config.research.region")
    p_research.add_argument("--host-results", help="JSON list of sources collected by the host web_search tool")
    p_research.add_argument("--json", action="store_true", help="print the whole pack as JSON")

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
    if args.command in (None, "help"):
        cmd_help()
        return 0
    if args.command == "update":
        cmd_update()
        return 0
    path = resolve_config_path(args.config)
    cfg = load_config(path)

    if args.command == "config":
        cmd_config(cfg, path, args.patch, args.expect, args.catalog_file)
    elif args.command == "show":
        cmd_show(cfg, path)
    elif args.command == "models":
        cmd_models(cfg, path, args.json)
    elif args.command in ("model-add", "model-remove"):
        cmd_model_change(cfg, path, args.selector, adding=args.command == "model-add")
    elif args.command == "rounds":
        cmd_rounds(cfg, path, args.n)
    elif args.command == "run":
        cmd_run(cfg, path, args.question, args.json, args.rounds, args.out, args.quiet,
                args.mode, args.max_words, args.research_file)
    elif args.command == "research":
        cmd_research(cfg, path, args)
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
