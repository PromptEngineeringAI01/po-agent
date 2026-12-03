"""Claude Code PreToolUse hook for Bash: no push from a branch whose PR is merged.

Once a task's PR is merged, its session pushes nothing more; a later change is
a new branch from `main` that the advisor starts (decisions, 3 Dec 2026:
sessions stop at merge or handover). A push after the merge lands on a branch
nobody merges, so the change misses `main`.

Reads the tool call as JSON on stdin; exit 2 blocks it and stderr says why
(https://code.claude.com/docs/en/hooks, "Exit code output"). For a command
with a `git push` it reads the branch (`git rev-parse --abbrev-ref HEAD`, in
the command's folder or its `git -C` folder) and asks GitHub how many of that
branch's PRs are merged (`gh pr list --head <branch> --state merged`). Any
merged PR blocks the push. Anything that leaves the answer unknown (no git or
gh, no network, not signed in, not a repo, a detached HEAD, an answer that
isn't a count) blocks too, so the hook fails closed like the others.

It matches text, so it's a backstop: a `cd` earlier in the same command, or a
push spelled so the text doesn't show it, isn't seen. guard_bash.py still
blocks force pushes and pushes to main.

Proposed in tasks/merged-push-hook/ (Joey moves it into .claude/hooks/ by
hand); tests: tests/test_hooks.py, guard_merged_push.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOOK = "guard_merged_push"
TOOLS = {"Bash", "PowerShell"}
MERGED = "this branch's PR is merged - start a new branch from main via the advisor"

CONTINUATION = re.compile(r"\\\r?\n")
# `git`, then anything but a command separator, then the word `push`: catches
# `git -C dir push`, `git -c k=v push`, `/usr/bin/git push`, `git.exe push`.
# A message like `git commit -m "push"` matches too and costs one check.
GIT_PUSH = re.compile(r"\bgit(?:\.exe)?\b(?P<between>[^;&|\n]*?)\bpush\b", re.I)
DASH_C = re.compile(r"(?:^|\s)-C\s+(\"[^\"]*\"|'[^']*'|\S+)")
COUNT = re.compile(r"\d+")


class Blocked(Exception):
    def __init__(self, reason: str, merged: bool = False):
        super().__init__(reason)
        self.merged = merged  # False: the answer is unknown


def push_folders(command: str, cwd: Path) -> list[Path]:
    """The folder each `git push` in `command` runs in (its `-C` folders
    applied in order, as git does)."""
    folders = []
    for push in GIT_PUSH.finditer(CONTINUATION.sub(" ", command)):
        folder = cwd
        for match in DASH_C.finditer(push.group("between")):
            folder = folder / match.group(1).strip("\"'")
        folders.append(folder)
    return folders


def run(tool: str, args: list[str], folder: Path) -> str:
    """`tool args` in `folder`, its output; Blocked if it can't give one."""
    found = shutil.which(tool)  # finds gh.exe, gh.cmd and gh alike
    if found is None:
        raise Blocked(f"{tool} not found")
    try:
        result = subprocess.run(
            [found, *args],
            cwd=folder,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Blocked(f"{tool} didn't run ({type(exc).__name__})") from exc
    if result.returncode != 0:
        raise Blocked(f"{tool} {args[0]} failed (exit {result.returncode})")
    return result.stdout.strip()


def check_branch(folder: Path) -> None:
    branch = run("git", ["rev-parse", "--abbrev-ref", "HEAD"], folder)
    if not branch or branch == "HEAD":
        raise Blocked("no branch to check (detached HEAD)")
    count = run(
        "gh",
        ["pr", "list", "--head", branch, "--state", "merged"]
        + ["--json", "number", "-q", "length"],
        folder,
    )
    if not COUNT.fullmatch(count):
        raise Blocked(f"gh gave no count of merged PRs for {branch}")
    if int(count) > 0:
        raise Blocked(f"{branch}: {MERGED}", merged=True)


def main() -> None:
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        tool = payload.get("tool_name")
        if tool not in TOOLS:
            raise Blocked(f"unexpected tool {tool!r}, not Bash or PowerShell")
        command = payload["tool_input"]["command"]
        if not isinstance(command, str):
            raise TypeError("tool_input.command is not text")
        cwd = Path(payload.get("cwd") or ".")
        for folder in push_folders(command, cwd):
            check_branch(folder)
    except Blocked as exc:
        block(str(exc), merged=exc.merged)
    except Exception as exc:  # fail closed
        block(f"hook error ({type(exc).__name__})", merged=False)


def block(reason: str, merged: bool) -> None:
    if merged:
        message = f"{HOOK}: blocked - {reason}.\n"
    else:
        message = (
            f"{HOOK}: blocked - couldn't tell whether this branch's PR is merged "
            f"({reason}), so the push is not run. Retry once gh works; if the "
            "PR is merged, start a new branch from main via the advisor.\n"
        )
    sys.stderr.write(message)
    sys.exit(2)


if __name__ == "__main__":
    main()
