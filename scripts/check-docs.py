#!/usr/bin/env python3
"""Check repository Markdown: relative links and anchors, word budgets, no commit hashes.

With --staged or --base, only the documents this change touches are checked, plus links
that the change itself breaks by removing their target. Word budgets always apply.
"""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
BUDGETS = ROOT / "scripts/doc-budgets.json"
LINK = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]*>|[^)\s]+)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*$")
HASH = re.compile(r"(?<![\w-])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*[0-9])[0-9a-f]{7,40}(?![\w-])")


def prose(text):
    """Lines outside fenced code blocks, with inline code removed."""
    fence = ""
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group().count("\n"), text, flags=re.DOTALL)
    for number, line in enumerate(text.splitlines(), 1):
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if mark and (not fence or mark.group(1).startswith(fence)):
            fence = "" if fence else mark.group(1)
        elif not fence:
            yield number, line, re.sub(r"`[^`]*`", "", line)


def anchors(path):
    text = path.read_text(encoding="utf-8")
    found = set(re.findall(r'<a (?:id|name)="([^"]+)"', text))
    for _, line, _ in prose(text):
        heading = HEADING.match(line)
        if heading:
            plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.group(1))
            slug = re.sub(r"[^\w\- ]", "", plain.lower()).replace(" ", "-")
            name, count = slug, 0
            while name in found:
                count += 1
                name = f"{slug}-{count}"
            found.add(name)
    return found


def is_commit(token):
    result = subprocess.run(["git", "cat-file", "-t", token], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() == "commit"


def changed(args):
    """(documents touched, paths removed) for this change, or None to check everything."""
    if not (args.staged or args.base):
        return None
    revision = ["--cached"] if args.staged else [f"{args.base}...HEAD"]
    output = subprocess.check_output(
        ["git", "diff", "--name-status", "-z", "--no-renames", *revision, "--"], cwd=ROOT).decode()
    fields = output.split("\0")
    pairs = list(zip(fields[::2], fields[1::2]))
    removed = {(ROOT / name).resolve() for status, name in pairs if status == "D"}
    return {name for status, name in pairs if status != "D"}, removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--staged", action="store_true")
    modes.add_argument("--base")
    scope = changed(parser.parse_args())
    listed = subprocess.check_output(["git", "ls-files", "-z", "--", "*.md"], cwd=ROOT).decode()
    errors = []
    for name in filter(None, listed.split("\0")):
        path = ROOT / name
        if name.startswith(("vendor/", "docs/fsd/", "docs/handoff/", "docs/postmortem/")) or path.is_symlink() or not path.is_file():
            continue
        touched = scope is None or name in scope[0]
        if not touched and not scope[1]:
            continue
        for number, _, line in prose(path.read_text(encoding="utf-8", errors="strict" if touched else "replace")):
            for raw in LINK.findall(line) + re.findall(r"^\s{0,3}\[[^\]^]+\]:\s*(\S+)", line):
                link = raw.strip("<>")
                if re.match(r"[a-z][a-z0-9+.-]*:|/", link, re.IGNORECASE):
                    continue
                file, _, fragment = link.partition("#")
                target = path.parent / unquote(file.split("?")[0]) if file else path
                if not touched and target.resolve() not in scope[1]:
                    continue
                if not target.exists():
                    errors.append(f"{name}:{number}: broken link {link}")
                elif fragment and target.suffix == ".md" and unquote(fragment) not in anchors(target):
                    errors.append(f"{name}:{number}: no heading for #{fragment}")
            for token in HASH.findall(re.sub(r"https?://\S+", "", line)) if touched else ():
                if is_commit(token):
                    errors.append(f"{name}:{number}: commit hash {token} in a maintained document")
    if BUDGETS.is_file():
        for name, ceiling in json.loads(BUDGETS.read_text(encoding="utf-8")).items():
            path = ROOT / name
            if type(ceiling) is not int or ceiling <= 0:
                errors.append(f"{name}: budget must be a positive whole number")
                continue
            if not path.is_file():
                errors.append(f"{name}: has a budget but does not exist")
                continue
            words = len(path.read_text(encoding="utf-8").split())
            if words > ceiling:
                errors.append(f"{name}: {words} words, budget {ceiling}")
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print("Documents passed.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
