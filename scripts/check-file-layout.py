#!/usr/bin/env python3
"""Check where added or moved repository files are placed."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "scripts/file-layout.json"
TEST_NAME = re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$", re.IGNORECASE)
CODE_NAME = re.compile(r"\.[cm]?[jt]sx?$", re.IGNORECASE)


def changed_paths(base):
    # Treat moves as a removal and an addition so the destination gets checked.
    revision = ["--cached"]
    if base is not None:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"],
            cwd=ROOT,
            text=True,
        ).strip()
        revision = [f"{commit}...HEAD"]
    output = subprocess.check_output(
        ["git", "diff", "--name-only", "-z", "--diff-filter=A", "--no-renames", *revision, "--"],
        cwd=ROOT,
    )
    return [path for path in output.decode().split("\0") if path]


def violation(path, policy):
    parts = PurePosixPath(path).parts
    if len(parts) == 1:
        if path not in policy["root_files"]:
            return "unregistered file at the repository root"
        return None
    if parts[0] not in policy["root_directories"]:
        return f"unregistered top-level folder {parts[0]}"
    owners = policy["owned_directories"].get(parts[0])
    if owners is not None and (len(parts) < 3 or parts[1] not in owners):
        return f"unregistered folder under {parts[0]}"

    if TEST_NAME.search(parts[-1]):
        section = "test_paths"
        reason = "test is outside the configured test locations"
    elif CODE_NAME.search(parts[-1]):
        section = "code_paths"
        reason = "code is outside its source or tooling directory"
    elif path.lower().endswith(".mdx"):
        section = "mdx_paths"
        reason = "MDX is outside its documentation location"
    elif path.lower().endswith(".md"):
        section = "markdown_paths"
        reason = "Markdown is outside its documentation or scoped guidance location"
    else:
        return None
    if not any(re.fullmatch(pattern, path) for pattern in policy[section]):
        return reason
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--staged", action="store_true", help="check additions in the Git index")
    modes.add_argument("--base", help="check committed additions relative to this base")
    args = parser.parse_args()

    try:
        policy_ref = "" if args.staged else "HEAD"
        policy = json.loads(subprocess.check_output(
            ["git", "show", f"{policy_ref}:{POLICY.relative_to(ROOT).as_posix()}"],
            cwd=ROOT,
        ))
        paths = changed_paths(args.base)
        errors = [(path, reason) for path in paths if (reason := violation(path, policy))]
    except (OSError, ValueError, KeyError, re.error, subprocess.CalledProcessError) as error:
        print(f"File placement check could not run: {error}", file=sys.stderr)
        return 2
    for path, reason in errors:
        print(f"{path}: {reason}", file=sys.stderr)
    if errors:
        print("Move the file, or register its place in scripts/file-layout.json in the same commit.", file=sys.stderr)
        return 1
    print(f"File placement passed for {len(paths)} new or moved files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
