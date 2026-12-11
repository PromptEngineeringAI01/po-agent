"""Keep feat and fix commits in a /start-task worktree (the commit-msg hook).

Run by pre-commit at the commit-msg stage: `commit_place.py <message file>`.
A commit whose subject is `feat` or `fix` (any scope, `!` too) passes only in
a linked git worktree on a branch other than `main`, the way `/start-task`
builds every task; the main checkout, where the advisor works, takes docs,
chore, test and refactor commits only (decisions, 11 Dec 2026, workflow
gates: the commit layer). Install once per clone: `uv run pre-commit install`
(`default_install_hook_types` in `.pre-commit-config.yaml` adds commit-msg).
"""

import re
import subprocess
import sys
from pathlib import Path

FEATURE = re.compile(r"(feat|fix)(\([^)]*\))?!?:")
REFUSED = (
    "commit_place: a feat or fix commit belongs in a /start-task worktree"
    " (its own branch, under .claude/worktrees/); {why}"
)


def subject(message: str) -> str:
    """The first line git keeps: comment lines and blank lines dropped."""
    for line in message.removeprefix("﻿").splitlines():
        if line.strip() and not line.startswith("#"):
            return line.strip()
    return ""


def rev_parse(*args: str) -> str:
    return subprocess.run(
        ["git", "rev-parse", *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()


def place_problem() -> str | None:
    """Why this checkout can't take a feat or fix commit, or None."""
    git_dir, common_dir = rev_parse(
        "--path-format=absolute", "--git-dir", "--git-common-dir"
    ).splitlines()
    if Path(git_dir).resolve() == Path(common_dir).resolve():
        return "this is the main checkout"
    if rev_parse("--abbrev-ref", "HEAD") in ("main", "HEAD"):
        return "this worktree is on main or a detached HEAD"
    return None


def main(argv: list[str]) -> int:
    # A file in another code page (PowerShell 5's -F file) must not crash the
    # hook; the subject's type is ASCII either way.
    message = Path(argv[0]).read_text(encoding="utf-8", errors="replace")
    if not FEATURE.match(subject(message)):
        return 0
    why = place_problem()
    if why is None:
        return 0
    print(REFUSED.format(why=why))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
