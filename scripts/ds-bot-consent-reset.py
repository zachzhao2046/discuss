#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Clear a stale DS Bot plugin-consent record so an upgraded bundle can run again.

DS Bot fingerprint-checks every plugin bundle and stops one whose content changed
since it was approved. After `dsh-discuss` is upgraded, that check disables the
bundle until it is approved again in the Plugins page. Removing the stored
consent record turns the next activation into a first-time activation, which
records a fresh baseline for the bytes that are installed now.

DS Bot's store adopts an outside edit of `state.json` on its next load, and
keeps its own in-memory state aside as `state.json.replaced-<timestamp>`, so
this is safe to run while DS Bot is running.

Usage:
  python3 scripts/ds-bot-consent-reset.py                 # dsh-discuss, default home
  python3 scripts/ds-bot-consent-reset.py --bundle modsearch
  python3 scripts/ds-bot-consent-reset.py --home ~/.dsh --dry-run
"""

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

DEFAULT_BUNDLE = "dsh-discuss"


def state_path(home):
    return Path(home).expanduser() / "bot" / "state.json"


def reset(home, bundle, dry_run=False):
    path = state_path(home)
    if not path.is_file():
        print("error: %s does not exist; is DS Bot installed in this profile?" % path, file=sys.stderr)
        return 1
    try:
        state = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print("error: cannot read %s (%s)" % (path, exc), file=sys.stderr)
        return 1
    consent = state.get("plugins", {}).get("consent", {})
    if not isinstance(consent, dict):
        print("error: %s has no plugins.consent object" % path, file=sys.stderr)
        return 1
    key = "dsh:%s" % bundle
    record = consent.get(key)
    if record is None and dry_run:
        print("no consent record for %s; nothing to clear" % key)
        return 0
    if dry_run:
        print("would clear %s (fingerprint %s)" % (key, record.get("fingerprint")))
        return 0
    backup = path.with_suffix(".json.before-consent-reset-%d" % int(time.time()))
    shutil.copy2(path, backup)
    consent.pop(key, None)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if record is None:
        print("no consent record for %s; rewrote the file so DS Bot adopts it" % key)
    else:
        print("cleared the consent record for %s" % key)
    print("backup: %s" % backup)
    print("now re-enable the bundle so DS Bot records a fresh baseline:")
    print("  dsh plugin --profile <profile> add -w %s@<version>" % bundle)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ds-bot-consent-reset", description=__doc__)
    parser.add_argument("--bundle", default=DEFAULT_BUNDLE, help="bundle package name (default: dsh-discuss)")
    parser.add_argument("--home", default=os.environ.get("DSH_HOME") or (Path.home() / ".dsh"),
                        help="DSH home directory (default: ~/.dsh)")
    parser.add_argument("--dry-run", action="store_true", help="report what would change")
    args = parser.parse_args(argv)
    return reset(args.home, args.bundle, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
