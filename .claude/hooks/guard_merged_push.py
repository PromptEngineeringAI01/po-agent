"""Claude Code PreToolUse hook for Bash: no push from a branch whose PR is merged.

Once a task's PR is merged, its session pushes nothing more; a later change is
a new branch from `main` that the advisor starts (decisions, 3 Dec 2026:
sessions stop at merge or handover). A push after the merge lands on a branch
nobody merges, so the change misses `main`.

Reads the tool call as JSON on stdin; exit 2 blocks it and stderr says why
(https://code.claude.com/docs/en/hooks, "Exit code output"). The command is
split into simple commands by guard_bash.py's own parser, so only the `push`
subcommand counts (`git stash push`, `push.default` or a branch named
`*-push-*` don't). For each push it takes the branch being pushed: a
refspec's destination, or for none, `HEAD` or `@` the current branch
(`git rev-parse --abbrev-ref HEAD`, in the folder a leading `cd` or `git -C`
names, `~` and Git Bash `/c/...` paths included). It asks GitHub how many of
that branch's PRs are merged (`gh pr list --head <branch> --state merged`);
any merged PR blocks the push. Anything that leaves the answer unknown (no git
or gh, no network, not signed in, not a repo, a detached HEAD, a `cd` it can't
follow, a refspec or folder the shell expands (`$`, backticks), an answer
that isn't a count) blocks too, so the hook fails closed like the others.

It reads text, so it's a backstop: a push hidden from the text (an alias, a
script) isn't seen. guard_bash.py still blocks force pushes and pushes to main.

Proposed in PR 250, moved here by Joey (decisions, 3 Dec 2026, merged-branch
push hook); tests: tests/test_hooks.py, guard_merged_push.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

HOOK = "guard_merged_push"
TOOLS = {"Bash", "PowerShell"}
MERGED = "this branch's PR is merged - start a new branch from main via the advisor"
# Two folders down from the repo root both here and in .claude/hooks/.
GUARD_BASH = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "guard_bash.py"

COUNT = re.compile(r"\d+")
GIT_BASH_DRIVE = re.compile(r"/([A-Za-z])(?=/|$)")
# git push options that take the next word as their value.
PUSH_VALUE_OPTIONS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
CURRENT = None  # the branch checked out in the push's folder


class Blocked(Exception):
    def __init__(self, reason: str, merged: bool = False):
        super().__init__(reason)
        self.merged = merged  # False: the answer is unknown


def load_guard_bash() -> ModuleType:
    spec = importlib.util.spec_from_file_location("guard_bash", GUARD_BASH)
    if spec is None or spec.loader is None:
        raise Blocked(f"can't load {GUARD_BASH.name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def folder_of(base: Path | None, arg: str) -> Path | None:
    """The folder `cd arg` or `git -C arg` lands in; None if unknown."""
    if base is None or arg == "-" or "$" in arg:
        return None  # `cd -`, or a folder the shell expands
    if arg.startswith("~"):
        return Path(arg).expanduser()
    drive = GIT_BASH_DRIVE.match(arg)
    if os.name == "nt" and drive:
        arg = f"{drive.group(1)}:/{arg[drive.end() :]}"
    return base / arg


def pushed_branches(args: list[str]) -> set[str | None]:
    """The branches `git push <args>` pushes (CURRENT for the checked-out one)."""
    positional, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in PUSH_VALUE_OPTIONS:
            skip = True
        elif not arg.startswith("-"):
            positional.append(arg)
    # positional[0] is the remote; the rest are refspecs.
    branches: set[str | None] = set()
    for refspec in positional[1:]:
        if "$" in refspec:
            raise Blocked(f"a refspec the shell expands ({refspec})")
        source, _, dest = refspec.removeprefix("+").partition(":")
        target = (dest or source).removeprefix("refs/heads/")
        branches.add(CURRENT if target in ("", "HEAD", "@") else target)
    return branches or {CURRENT}


def pushes(
    gb: ModuleType, command: str, folder: Path | None, depth: int = 0
) -> list[tuple[Path | None, str | None]]:
    """(folder, branch) for each push in `command`, a `cd` before it followed."""
    found = []
    for line, words in code_words(gb, command):
        words = gb.unwrap(words)
        if not words:
            continue
        if gb.program(words[0]) == "cd":
            targets = [w for w in words[1:] if not w.startswith("-") or w == "-"]
            folder = folder_of(folder, targets[0]) if targets else None
            continue
        inner = gb.nested_command(words)
        if inner is not None:
            if depth >= gb.MAX_DEPTH:
                raise Blocked("too deeply nested to check")
            found += pushes(gb, inner, folder, depth + 1)
            continue
        if gb.program(words[0]) != "git":
            continue
        here, i = folder, 1
        while i < len(words) and words[i].startswith("-"):
            if words[i] == "-C":
                here = folder_of(here, words[i + 1]) if i + 1 < len(words) else None
            i += 2 if words[i] in ("-C", "-c") else 1
        # `git pu\sh` is a push too: the shell drops the backslash.
        if i >= len(words) or words[i].replace("\\", "") != "push":
            continue
        if "`" in line:
            # The parser splits a backtick off as a separator, so its
            # expansion would look like no refspec at all.
            raise Blocked("a push on a line with backticks")
        branches = sorted(pushed_branches(words[i + 1 :]), key=str)
        found += [(here, branch) for branch in branches]
    return found


def code_words(gb: ModuleType, command: str):
    """(line, words) for each simple command, line by line, skipping a
    heredoc's body as guard_bash.simple_commands does."""
    heredoc_end = None
    for line in gb.CONTINUATION.sub(" ", command).splitlines():
        if heredoc_end is not None:
            if line.strip() == heredoc_end:
                heredoc_end = None
            continue
        start = gb.HEREDOC.search(line)
        if start and not gb.SHELL_WORD.search(line):
            heredoc_end = start.group(1)
        for words in gb.simple_commands(line):
            yield line, words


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


def check_push(folder: Path | None, branch: str | None) -> None:
    if folder is None:
        raise Blocked("a cd it can't follow")
    if branch is CURRENT:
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
        for folder, branch in pushes(load_guard_bash(), command, cwd):
            check_push(folder, branch)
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
            f"({reason}), so the push is not run. Fix that and retry; if the "
            "PR is merged, start a new branch from main via the advisor.\n"
        )
    sys.stderr.write(message)
    sys.exit(2)


if __name__ == "__main__":
    main()
