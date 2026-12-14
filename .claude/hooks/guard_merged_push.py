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
follow, a folder that isn't there, a refspec or folder the shell expands
(`$`, backticks), a quote it can't read, an answer that isn't a count) blocks
too, so the hook fails closed like the others.

A quote that opens on one line and closes on a later one (a multi-line commit
message) leaves the parser reading each line on its own, quote characters
still in the words; a whole quoted folder or refspec is read without them
(14 Dec 2026: `cd "<worktree>"` kept its quotes, so gh didn't run). A
redirection (`2>&1`, `>log`) and its target are not refspecs.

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
QUOTES = "\"'"
# A redirection word: `>`, `2>`, `>&`, `&>`, `>>`, `<`, its target maybe glued
# on (`>log`). guard_bash's parser splits `2>&1` into `2`, `>&`, `1`.
REDIRECT = re.compile(r"(\d*)&?[<>]+[&|]?")
# Where a shell word starts: the line's start, a space or a separator.
WORD_START = r"(?<![^\s;&|()])"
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


def unquoted(gb: ModuleType, word: str) -> str | None:
    """`word` as the shell reads it; None if its quotes can't be read.

    A word from a line whose quotes don't close (guard_bash.SplitWord) still
    holds its quote characters: a whole quoted one (`"C:/x"`) loses them,
    any other quote in it is unknown. Other words are already unquoted.
    """
    if not isinstance(word, gb.SplitWord):
        return word
    if len(word) >= 2 and word[0] == word[-1] and word[0] in QUOTES:
        word = word[1:-1]
        if word.startswith("~"):
            return None  # bash doesn't expand a quoted `~`
    return None if any(quote in word for quote in QUOTES) else str(word)


def plain(word: str) -> str:
    """`word` without quotes or backslashes: `git "pu"sh` and `git pu\\sh`
    push too. Only for spotting git and push, where it can only see more."""
    return re.sub(r"[\"'\\\\]", "", word)


def folder_of(gb: ModuleType, base: Path | None, arg: str) -> Path | None:
    """The folder `cd arg` or `git -C arg` lands in; None if unknown."""
    arg = unquoted(gb, arg)
    if base is None or arg is None or arg == "-" or "$" in arg:
        return None  # `cd -`, or a folder the shell expands
    if arg.startswith("~"):
        return Path(arg).expanduser()
    drive = GIT_BASH_DRIVE.match(arg)
    if os.name == "nt" and drive:
        arg = f"{drive.group(1)}:/{arg[drive.end() :]}"
    return base / arg


def without_redirections(
    gb: ModuleType, args: list[str], line: str
) -> tuple[list[str], bool]:
    """`args` unquoted, redirections and their targets dropped; and whether
    the current branch must be checked too, when it's unclear whether a
    number before a redirection is its file descriptor (`2>&1`) or a refspec.
    """
    words: list[str] = []
    unsure, target = False, False
    for raw in args:
        arg = unquoted(gb, raw)
        if arg is None:
            raise Blocked(f"a quote it can't read ({raw})")
        if target:
            target = False
            continue
        redirect = REDIRECT.match(arg)
        if redirect is None:
            words.append(arg)
            continue
        target = redirect.end() == len(arg)  # the target is the next word
        if redirect.group(1) or not (words and words[-1].isdigit()):
            continue
        number, operator = re.escape(words[-1]), re.escape(arg)
        glued = re.search(WORD_START + number + operator, line)
        spaced = re.search(WORD_START + number + r"\s+" + operator, line)
        if glued and not spaced:
            words.pop()  # `2>&1`: a file descriptor
        elif glued or not spaced:
            unsure = True  # keep it as a refspec and check HEAD too
    return words, unsure


def pushed_branches(gb: ModuleType, args: list[str], line: str) -> set[str | None]:
    """The branches `git push <args>` pushes (CURRENT for the checked-out one)."""
    words, unsure = without_redirections(gb, args, line)
    positional, skip = [], False
    for arg in words:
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
    if unsure:
        branches.add(CURRENT)
    return branches or {CURRENT}


def all_pushes(
    gb: ModuleType, command: str, folder: Path
) -> list[tuple[Path | None, str | None]]:
    """The pushes read line by line and read with lines joined, each once.

    Read line by line, a line of a multi-line quote is split on spaces, so a
    `cd` in a commit message looks like a real one; read joined, a quote in
    a comment can hide a push (the parser doesn't skip comments). Checking
    the pushes of both readings is never looser than either.
    """
    found = pushes(gb, command, folder) + pushes(gb, command, folder, joined=True)
    return list(dict.fromkeys(found))


def pushes(
    gb: ModuleType,
    command: str,
    folder: Path | None,
    depth: int = 0,
    joined: bool = False,
) -> list[tuple[Path | None, str | None]]:
    """(folder, branch) for each push in `command`, a `cd` before it followed."""
    found = []
    for line, words in code_words(gb, command, joined):
        words = gb.unwrap(words)
        if not words:
            continue
        if gb.program(words[0]) == "cd":
            targets = [w for w in words[1:] if not w.startswith("-") or w == "-"]
            folder = folder_of(gb, folder, targets[0]) if targets else None
            continue
        inner = gb.nested_command(words)
        if inner is not None:
            if depth >= gb.MAX_DEPTH:
                raise Blocked("too deeply nested to check")
            found += pushes(gb, inner, folder, depth + 1, joined)
            continue
        if gb.program(plain(words[0])) != "git":
            continue
        here, i = folder, 1
        while i < len(words) and words[i].startswith("-"):
            if words[i] == "-C":
                value = words[i + 1] if i + 1 < len(words) else None
                here = folder_of(gb, here, value) if value is not None else None
            i += 2 if words[i] in ("-C", "-c") else 1
        if i >= len(words) or plain(words[i]) != "push":
            continue
        if "`" in line:
            # The parser splits a backtick off as a separator, so its
            # expansion would look like no refspec at all.
            raise Blocked("a push on a line with backticks")
        branches = sorted(pushed_branches(gb, words[i + 1 :], line), key=str)
        found += [(here, branch) for branch in branches]
    return found


def code_words(gb: ModuleType, command: str, joined: bool = False):
    """(line, words) for each simple command, skipping a heredoc's body.

    Line by line, or `joined`: lines joined while a quote is open across
    them, as bash reads them (a quote that never closes: line by line).
    """
    lines = gb.CONTINUATION.sub(" ", command).splitlines()
    heredoc_end, i = None, 0
    while i < len(lines):
        line, i = lines[i], i + 1
        if heredoc_end is not None:
            if line.strip() == heredoc_end:
                heredoc_end = None
            continue
        if not joined:
            start = gb.HEREDOC.search(line)
            if start and not gb.SHELL_WORD.search(line):
                heredoc_end = start.group(1)
            for words in gb.simple_commands(line):
                yield line, words
            continue
        text, tokens, end = line, gb.line_tokens(line), i
        while quote_open(gb, tokens) and end < len(lines):
            text, end = f"{text}\n{lines[end]}", end + 1
            tokens = gb.line_tokens(text)
        if quote_open(gb, tokens):  # never closes: this line alone
            tokens = gb.line_tokens(line)
        else:
            line, i = text, end
        if not gb.SHELL_WORD.search(line) and "\\<<" not in line:
            heredoc_end = gb.heredoc_delimiter(tokens)
        yield from ((line, words) for words in split_commands(gb, tokens))


def quote_open(gb: ModuleType, tokens: list[str]) -> bool:
    return any(isinstance(token, gb.SplitWord) for token in tokens)


def split_commands(gb: ModuleType, tokens: list[str]) -> list[list[str]]:
    """The simple commands in one line's tokens."""
    found: list[list[str]] = [[]]
    for token in tokens:
        if gb.is_separator(token):
            found.append([])
        else:
            found[-1].append(token)
    return [words for words in found if words]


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
    if not folder.is_dir():
        raise Blocked(f"no folder {folder}")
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
        for folder, branch in all_pushes(load_guard_bash(), command, cwd):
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
