#!/usr/bin/env python3
"""Remove build outputs. Only folders that Git ignores and that a build recreates."""

from pathlib import Path
import argparse
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
NAMES = {"target", ".next", "dist", "build", "__pycache__", ".typecheck", "coverage"}
DEPENDENCIES = {"node_modules", ".venv"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="list without removing")
    parser.add_argument("--dependencies", action="store_true", help="also remove installed dependencies")
    args = parser.parse_args()
    names = NAMES | DEPENDENCIES if args.dependencies else NAMES
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"], cwd=ROOT)
    for entry in filter(None, output.decode().split("\0")):
        path = ROOT / entry.rstrip("/")
        if entry.endswith("/") and path.name in names and not path.is_symlink():
            print(("Would remove " if args.dry_run else "Removed ") + entry)
            if not args.dry_run:
                shutil.rmtree(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
