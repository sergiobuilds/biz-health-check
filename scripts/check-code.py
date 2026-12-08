#!/usr/bin/env python3
"""Source rules for added or changed files: empty catch, unknown casts, filenames, vendor log, doc paths."""

import argparse
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
EMPTY_CATCH = re.compile(r"\bcatch\s*(\([^)]*\))?\s*\{\s*\}")
DOC_PATH = re.compile(r"(?<![\w./-])docs/[\w./-]+\.md\b")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8", errors="replace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--staged", action="store_true")
    modes.add_argument("--base")
    args = parser.parse_args()
    revision = ["--cached"] if args.staged else [f"{args.base}...HEAD"]
    names = [n for n in git("diff", "--name-only", "-z", "--diff-filter=AMR", *revision).split("\0") if n]
    errors = []
    for name in names:
        if name.startswith("vendor/"):
            if not name.endswith("README.md") and "vendor/README.md" not in names:
                errors.append(f"{name}: vendored files changed without logging it in vendor/README.md")
            continue
        if "golden" in Path(name).name.lower():
            errors.append(f"{name}: name expected output for what it holds, not 'golden'")
        if not name.endswith(SOURCE + (".py", ".rs", ".go", ".sh")) or name.startswith("scripts/check-"):
            continue
        text = git("show", f"{'' if args.staged else 'HEAD'}:{name}")
        for path in sorted(set(DOC_PATH.findall(text))):
            if not (ROOT / path).is_file():
                errors.append(f"{name}: refers to {path}, which does not exist")
        if not name.endswith(SOURCE):
            continue
        for match in EMPTY_CATCH.finditer(text):
            errors.append(f"{name}:{text.count(chr(10), 0, match.start()) + 1}: empty catch needs a comment "
                          "naming the error and why it is ignored")
        added = git("diff", "-U0", *revision, "--", name).splitlines()
        if any(line.startswith("+") and re.search(r"\bas unknown\b", line) for line in added):
            errors.append(f"{name}: new 'as unknown' assertion; use a typed value or validate it")
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print("Source rules passed.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
