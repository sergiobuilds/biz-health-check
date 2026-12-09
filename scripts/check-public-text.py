#!/usr/bin/env python3
"""Keep personal details and private links out of what a public repository publishes.

Checks the pull request title and body (PR_TITLE, PR_BODY) and, with --base, the commit
messages of this change. Reports the kind of finding and where, never the value.
"""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = {
    "private conversation link": re.compile(r"claude\.ai/(?:code|chat|share)/\S+|chatgpt\.com/(?:c|share)/\S+"),
    "email address": re.compile(r"[\w.+-]+@(?!users\.noreply\.github\.com|anthropic\.com|example\.)[\w-]+(?:\.[\w-]+)+"),
    "device path": re.compile(r"/Users/[A-Za-z][\w.-]*|/home/(?!runner\b)[a-z][\w-]*|[A-Z]:\\Users\\"),
    "internal address": re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+|\b192\.168\.\d+\.\d+|[\w-]+\.ts\.net"),
}
# A header that Claude project sessions are required to put on their pull requests.
HEADER = re.compile(r"\A<!-- claude-projects-attribution:[^\n]*-->\r?\n_Requested by [^\n]*_\r?\n")


def findings(where, text):
    return [f"{where}: {kind}" for kind, pattern in PRIVATE.items() if pattern.search(text)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base")
    args = parser.parse_args()
    errors = findings("pull request title", os.environ.get("PR_TITLE", ""))
    errors += findings("pull request body", HEADER.sub("", os.environ.get("PR_BODY", "")))
    if args.base:
        log = subprocess.check_output(["git", "log", "--format=%h%x00%B%x01", f"{args.base}..HEAD"], cwd=ROOT).decode(
            "utf-8", errors="replace")
        for entry in filter(str.strip, log.split("\x01")):
            commit, _, message = entry.strip().partition("\x00")
            errors += findings(f"commit {commit}", message)
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print("Public text passed.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
