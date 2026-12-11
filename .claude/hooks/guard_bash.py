"""Claude Code PreToolUse hook for Bash: block commands that break a Must-never rule.

Reads the tool call as JSON on stdin; exit 2 blocks it and stderr says why
(https://code.claude.com/docs/en/hooks, "Exit code output"). Anything that goes
wrong in here also exits 2, so the hook fails closed.

It matches text, so it's a backstop: the action guard, the repo-data check and
gitleaks are the main controls (docs/workflow.md, Appendix A).

Besides `LIVE_HOST` in src/po_agent/core/config.py and config/live.toml, this
file and tests/test_hooks.py are the only places the live host may appear
(CLAUDE.md Must never #3; decisions, 10 Nov 2026, live profile). Claude never
runs the agent or the wrapper on live, and never reads or sets a live secret:
only Joey does, on the Mac Mini.

The parser (decisions, 3 Dec 2026, guard_bash parser): a shell keyword or a
brace before a command (`then`, `do`, `else`, `!`, `{`, ...) is not the
program, so `if x; then git push origin main; fi` is a push. A push of the
current branch is checked in the folder it runs in: a plain `cd` or `pushd`
before it, and `git -C`, are followed; a folder change it can't follow (one
in a subshell, a pipe, an `if` or a function, one that may not have run,
`popd`, `cd -`, `--git-dir`, `GIT_DIR=`, `env --chdir`) leaves the folder
unknown, and then such a push is blocked.

Applied by Joey from tasks/guard-bash-parser.patch; tests: tests/test_hooks.py.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

HOOK = "guard_bash"
TEST_ORIGIN = "https://test-prompt.mysys.com.au"

# Rules checked against the whole command text: (rule, why, pattern).
TEXT_RULES = [
    (
        "live site",
        "the MVP is test site only (Must never #3)",
        # Appendix A's pattern; hostnames ignore case, so the match does too.
        re.compile(r"(?<!test-)prompt\.mysys\.com\.au", re.IGNORECASE),
    ),
    (
        "agent on live",
        "only Joey runs the agent on live, on the Mac Mini (Must never #3)",
        # --site live, --site=live, --site "live", ['--site', 'live']: only
        # non-word characters between, in any program or string.
        re.compile(r"--site\W*live\b", re.IGNORECASE),
    ),
    (
        "wrapper on live",
        "only launchd runs macmini-run.sh on live (Must never #3)",
        # macmini-run.sh <mode> live, quoted or as list items too
        re.compile(r"macmini-run(\.sh)?\W+[\w-]+\W+live\b", re.IGNORECASE),
    ),
    (
        "live secret",
        "live secrets are only in poagent's Keychain, set by Joey (Must never #3, #5)",
        re.compile(r"mysys_live_", re.IGNORECASE),
    ),
    (
        "Anthropic key",
        "secrets never go in a command (Must never #5)",
        re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    ),
    (
        "environment dump",
        "it can print secrets (Must never #5)",
        re.compile(
            r"\bprintenv\b"
            r"|/proc/[^\s/]+/environ"
            r"|PO_AGENT_"
            r"|\bexport\s+-p\b"
            r"|\bdeclare\s+-x\b"
            r"|\bos\.environ\b"
            r"|\benv:",  # PowerShell's env: drive and $env:NAME
            re.IGNORECASE,
        ),
    ),
    (
        "gh pr merge",
        "only `gh pr merge <n> --merge --match-head-commit <sha>`, alone, "
        "after /verify-pr (Must never #9)",
        re.compile(r"\bpr\s+merge\b", re.IGNORECASE),
    ),
    (
        "gh alias",
        "an alias could hide a forbidden merge (Must never #9)",
        re.compile(r"\bgh(\.exe)?\s+alias\b", re.IGNORECASE),
    ),
    (
        "API merge",
        "a merge through the GitHub API skips the pinned form (Must never #9)",
        re.compile(r"pulls/\d+/merge\b|\bmergePullRequest\b", re.IGNORECASE),
    ),
]
# The one merge Claude may run, as the whole command (decisions, 2 Nov 2026),
# pinned to the full commit /verify-pr checked so a later push can't slip in.
# Spaces and tabs only: the shell runs each line alone, so a pin on a second
# line would pin nothing.
ALLOWED_MERGE = re.compile(
    r"gh(\.exe)?[ \t]+pr[ \t]+merge[ \t]+\d+[ \t]+--merge"
    r"[ \t]+--match-head-commit[ \t]+[0-9a-f]{40}"
)

# Tokens made only of these end a simple command (`;`, `&&`, `|`, `(`, ...).
# A newline is one too, and so is a brace word (`{`, `}`): bash's groups and
# function bodies, and PowerShell's blocks (`try { ... }`).
SEPARATOR_CHARS = set(";&|()`\n")
BRACES = {"{", "}"}
SUBSHELL_CHARS = set("()`")
# Words before the program that aren't it (bash's reserved words and `!`).
KEYWORDS = {
    "if",
    "then",
    "else",
    "elif",
    "fi",
    "while",
    "until",
    "do",
    "done",
    "esac",
    "!",
    "coproc",
    "{",
    "}",
}
# They open and close a body that may run never, or more than once.
OPENERS = {"if", "while", "until", "for", "select", "case", "{"}
CLOSERS = {"fi", "done", "esac", "}"}
# Dropped keywords after which a folder change may not happen, or not here.
UNSURE_KEYWORDS = {"!", "coproc"}
PLAYWRIGHT_OBSERVE = {
    "snapshot",
    "screenshot",
    "find",
    "generate-locator",
    "tab-list",
    "list",
    "close",  # closes the CLI's own browser, not a MySys control
    "--version",
    "--help",
}
REAL_DATA_DIRS = {"private", "state", ".state", "logs"}
TOOLS = {"Bash", "PowerShell"}
# Programs that run the command after them: `npx playwright-cli ...`.
WRAPPERS = {
    "npx",
    "uvx",
    "env",
    "sudo",
    "xargs",
    "command",
    "builtin",
    "exec",
    "time",
    "nohup",
}
# Wrapper options that take the next word as their value.
WRAPPER_VALUES = {
    "env": {"-u", "--unset", "-C", "--chdir"},
    "sudo": {"-u", "--user", "-g", "--group", "-D", "--chdir", "-h", "--host"},
    "xargs": {"-I", "-n", "-L", "-P", "-d", "-E", "-s", "-a", "--arg-file"},
    "time": {"-f", "--format", "-o", "--output"},
}
# Wrapper options that move the command to another folder.
CHDIR_OPTIONS = re.compile(r"-C|-D|--chdir(=.*)?")
# git's global options that take the next word as their value.
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
GIT_VALUE_OPTIONS |= {"--config-env", "--super-prefix"}
# Variables that point git at another repo or work tree.
GIT_ENV = re.compile(r"(export\s+)?GIT_(DIR|WORK_TREE|COMMON_DIR)=", re.IGNORECASE)
# The programs each shell changes its own folder with and that are followed
# (`popd` and `Pop-Location` aren't: the stack isn't tracked). In bash,
# PowerShell's names aren't builtins, so they only make the folder unknown.
FOLLOWED_CD = {
    "bash": {"cd", "pushd"},
    "powershell": {"cd", "chdir", "sl", "set-location", "pushd", "push-location"},
    "cmd": {"cd", "chdir", "pushd"},
}
FOLDER_CHANGERS = set().union(*FOLLOWED_CD.values()) | {"popd", "pop-location"}
# Words before `cd` after which the shell itself still runs it.
SHELL_RUNS = {"builtin", "command"}
# `<(` and `>(` open a subshell (process substitution).
PROCESS_SUBSTITUTION = re.compile(r"[<>]\(")
# Programs that may change the folder in ways the text doesn't show.
UNKNOWN_FOLDER_AFTER = {"eval", "source", "."}
CD_OPTIONS = {"-p", "-l", "-e", "-@", "--", "-path", "-literalpath"}
DECLARE = {"export", "declare", "typeset", "readonly", "local"}
GIT_BASH_DRIVE = re.compile(r"/([A-Za-z])(?=/|$)")
# Operators after which the next command runs whatever happened before it.
SEQUENCE = {";", "\n"}
SHELLS = {"bash", "sh", "zsh", "dash"}
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")
CONTINUATION = re.compile(r"\\\r?\n")
# A heredoc's start in raw text (`<<<` is a here-string). command_tokens reads
# it from the tokens instead, so a `<<EOF` inside quotes isn't one; this is
# kept for guard_merged_push.py.
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*['\"]?([A-Za-z_]\w*)['\"]?")
DELIMITER = re.compile(r"[A-Za-z_]\w*")
SHELL_WORD = re.compile(r"\b(bash|sh|zsh|dash|pwsh|powershell)\b", re.IGNORECASE)
MAX_DEPTH = 3  # how deep `bash -c "..."` inside `bash -c "..."` is checked
# protect_paths.ASK_FILES (tests/test_hooks.py keeps the two equal): a Bash
# command naming one together with a write pattern asks first, as an Edit
# of it would (friction log, 25 Nov 2026). A backstop, not complete: it
# asks, never blocks.
ASK_FILES = {"config/live.toml", "docs/macmini-setup.md", "scripts/macmini-run.sh"}
WRITE_PATTERN = re.compile(
    r">|\bsed\s+(-\w+\s+)*-\w*i|--in-place|\btee\b|\b(cp|mv)\b"
    r"|\bwrite_|\bopen\("
)


class Blocked(Exception):
    def __init__(self, rule: str, why: str):
        super().__init__(f"{rule}: {why}")


def shell_lexer(text: str) -> shlex.shlex:
    """A lexer for shell words: quotes respected, backslashes kept (Windows
    paths); `;`, `&`, `|`, `(`, `)` and backticks come out as their own tokens.
    https://docs.python.org/3.12/library/shlex.html#shlex.shlex.punctuation_chars
    """
    lexer = shlex.shlex(text, posix=True, punctuation_chars="();<>|&`")
    lexer.whitespace_split = True
    lexer.escape = ""
    # shlex would drop the rest of the line from a `#` inside a word
    # (`true#; git push origin main`); bash wouldn't. Comment text is then
    # checked as words, which can only block more.
    lexer.commenters = ""
    return lexer


def quotes_closed(text: str) -> bool:
    """True when every quote in `text` is closed."""
    try:
        list(shell_lexer(text))
    except ValueError:
        return False
    return True


def line_tokens(line: str) -> list[str]:
    """Shell words of one line (a quoted string may span lines inside it)."""
    try:
        return list(shell_lexer(line))
    except ValueError:  # unbalanced quotes: split on separators and spaces
        return re.sub(r"([;&|()`])", r" \1 ", line).split()


def heredoc_delimiter(tokens: list[str]) -> str | None:
    """The word that ends the heredoc these tokens of one line start, or None.

    Only a `<<` token outside an arithmetic `((...))` counts, so a
    here-string (`<<<`), a `<<EOF` inside quotes and a shift (`$((1<<x))`)
    don't hide the lines after them. A delimiter that isn't a plain name
    (`<<$X`) isn't followed either: its body is then checked as commands.
    """
    arithmetic = 0
    for i, token in enumerate(tokens):
        if is_separator(token):
            arithmetic += token.count("((") - token.count("))")
        if token != "<<" or arithmetic > 0:
            continue
        after = tokens[i + 1 : i + 3]
        if after[:1] == ["-"]:  # `<<- EOF`
            after = after[1:]
        word = after[0].removeprefix("-").removeprefix("\\") if after else ""
        return word if DELIMITER.fullmatch(word) else None
    return None


def command_tokens(command: str) -> list[str]:
    """The command's words and separators, a newline after each line.

    A backslash-newline continues the line. A heredoc's body is text (a
    commit message, say) and is skipped, unless a shell on that line reads it.
    A quoted string spanning lines is one word, as bash reads it; a quote
    never closed falls back to splitting each line on its own.
    """
    tokens: list[str] = []
    heredoc_end = None
    pending = ""
    for line in CONTINUATION.sub(" ", command).splitlines():
        if heredoc_end is not None:
            if line.strip() == heredoc_end:
                heredoc_end = None
            continue
        line = pending + line
        if not quotes_closed(line):
            pending = line + "\n"
            continue
        pending = ""
        words = line_tokens(line)
        if not SHELL_WORD.search(line) and "\\<<" not in line:
            heredoc_end = heredoc_delimiter(words)  # `\<<EOF` is a word
        tokens += words + ["\n"]
    for line in pending.splitlines():  # a quote never closed: the old split
        tokens += line_tokens(line) + ["\n"]
    return tokens


def is_separator(token: str) -> bool:
    return set(token) <= SEPARATOR_CHARS or token in BRACES


def simple_commands(command: str) -> list[list[str]]:
    """The command's simple commands, one list of words each."""
    found: list[list[str]] = []
    words: list[str] = []
    for token in command_tokens(command):
        if is_separator(token):
            found.append(words)
            words = []
        else:
            words.append(token)
    found.append(words)
    return [words for words in found if words]


def program(word: str) -> str:
    """`/usr/bin/git` and `git.exe` are both `git`."""
    name = re.split(r"[\\/]", word)[-1].lower()
    return name.removesuffix(".exe")


def is_bare(words: list[str], name: str) -> bool:
    """`name` with no arguments, apart from a redirect."""
    return program(words[0]) == name and (len(words) == 1 or words[1][0] in "<>")


def drop_keywords(words: list[str]) -> list[str]:
    """Drop leading shell keywords (`then`, `do`, `!`, ...): not the program.
    Any case, so a quoted `"if"` or PowerShell's `If` is dropped too, which
    can only make more of the command checked."""
    while words and words[0].lower() in KEYWORDS:
        words = words[1:]
    return words


def unwrap(words: list[str]) -> list[str]:
    """Drop leading keywords, `VAR=value`s and wrappers (`npx`, `sudo`,
    `uv run`), with their options, so the program that really runs comes
    first. Always a tail of `words`."""
    while words:
        words = drop_keywords(words)
        if not words:
            break
        first = program(words[0])
        if ASSIGNMENT.match(words[0]) or first in WRAPPERS:
            words = words[1:]
        elif first == "uv" and words[1:2] == ["run"]:
            words = words[2:]
        else:
            return words
        values = WRAPPER_VALUES.get(first, set())
        while words and words[0].startswith("-"):
            if words[0] == "--":
                words = words[1:]
                break
            words = words[2:] if words[0] in values else words[1:]
    return words


# --- the folder a command runs in -------------------------------------------
# None is unknown. Only a push of the current branch needs the folder (to
# read the branch), so an unknown folder blocks only such a push.


def folder_of(base: Path | None, arg: str) -> Path | None:
    """The folder `cd arg` lands in from `base`; None if unknown."""
    if base is None or arg == "-" or re.fullmatch(r"[+-]\d+", arg):
        return None  # `cd -`, `pushd +1`
    if "$" in arg or "%" in arg or "`" in arg:
        return None  # a folder the shell expands
    if arg.startswith("~"):
        return Path(arg).expanduser()
    drive = GIT_BASH_DRIVE.match(arg)
    if os.name == "nt" and drive:
        arg = f"{drive.group(1)}:/{arg[drive.end() :]}"
    return base / arg


def cd_target(args: list[str], folder: Path | None) -> Path | None:
    """Where `cd`/`pushd` (bash, PowerShell or cmd) with `args` lands."""
    options = [a for a in args if a.startswith("-") and a != "-"]
    targets = [a for a in args if not a.startswith("-") or a == "-"]
    if len(targets) != 1 or any(o.lower() not in CD_OPTIONS for o in options):
        return None  # a bare `cd`, a redirect, an option it doesn't know
    return folder_of(folder, targets[0])


def command_folder(words: list[str], ran: list[str], folder: Path | None):
    """The folder the program `ran` (the tail of `words` unwrap left) runs
    in: unknown after `GIT_DIR=` or a wrapper's `--chdir`; `git -C` and its
    repo options are read as git does."""
    prefix = words[: len(words) - len(ran)]
    if any(GIT_ENV.match(w) or CHDIR_OPTIONS.fullmatch(w) for w in prefix):
        return None
    if not ran or program(ran[0]) != "git":
        return folder
    i = 1
    while i < len(ran) and ran[i].startswith("-"):
        option = ran[i].split("=", 1)[0]
        if option == "-C":
            folder = folder_of(folder, ran[i + 1]) if i + 1 < len(ran) else None
        elif option in ("--git-dir", "--work-tree"):
            folder = None
        i += 2 if ran[i] in GIT_VALUE_OPTIONS else 1
    return folder


def located_commands(
    command: str, cwd: Path | None, shell: str = "bash"
) -> list[tuple[list[str], Path | None]]:
    """Each simple command with the folder it starts in (None: unknown).

    `shell` is "bash", "powershell" or "cmd": which names change the folder.
    A `cd` or `pushd` is followed when it surely ran and stays: run by the
    shell itself (no wrapper but `builtin` or `command`), at the top or in
    its own subshell, not in a pipe or the background, not inside an `if`,
    a loop, a `case`, a brace group or function body, not after `!` or `||`,
    and only into an `&&` chain after it when it was itself after `&&`. Any
    other folder change makes the folder unknown from there on; a subshell's
    (`(...)`, `$(...)`, `<(...)`, backticks) is undone when it ends, and a
    `)` it can't pair (a `case` pattern) makes the folder unknown.
    """
    walker = FolderWalker(cwd, shell)
    for token in command_tokens(command):
        walker.take(token)
    return walker.found


class FolderWalker:
    def __init__(self, cwd: Path | None, shell: str):
        self.found: list[tuple[list[str], Path | None]] = []
        self.folder = cwd
        self.followed = FOLLOWED_CD.get(shell, set())
        self.saved: list[tuple[Path | None, bool]] = []  # outside each subshell
        self.in_backtick = False
        self.bodies = 0  # open if/loop/case/brace bodies
        self.cases = 0  # open `case`s, whose patterns end in `)`
        self.before = ";"  # the operator before the current command
        self.chained = False  # the folder is from a cd that ran after `&&`
        self.words: list[str] = []

    def take(self, token: str) -> None:
        if PROCESS_SUBSTITUTION.fullmatch(token):
            self.open_subshell()  # `<(`, `>(`
            return
        if not is_separator(token):
            self.words.append(token)
            return
        if token == "\n" and not self.words:
            return  # a newline after `&&`, `|`, `(` or another newline
        operator = "".join(c for c in token if c not in SUBSHELL_CHARS)
        operator = operator.replace("\n", ";")
        if self.words:
            self.end_command(operator)
        if operator and operator != "&&" and self.chained:
            self.folder, self.chained = None, False  # the && chain ended
        if token in BRACES:
            self.bodies = self.bodies + 1 if token == "{" else max(self.bodies - 1, 0)
        for char in token:
            if char == "(" or (char == "`" and not self.in_backtick):
                self.open_subshell()
            elif char in ")`":
                self.close_subshell()
            if char == "`":
                self.in_backtick = not self.in_backtick
        if operator:
            self.before = operator

    def open_subshell(self) -> None:
        if self.cases:
            return  # `case x in (a)`: a pattern, not a subshell
        self.saved.append((self.folder, self.chained))
        self.before = ";"

    def close_subshell(self) -> None:
        if self.cases or not self.saved:
            self.folder = None  # a `case` pattern or a `)` it can't pair
            return
        self.folder, self.chained = self.saved.pop()

    def end_command(self, after: str) -> None:
        words, self.words = self.words, []
        self.found.append((words, self.folder))
        keywords = words[: len(words) - len(drop_keywords(words))]
        first = (keywords or words)[0].lower()
        if first in OPENERS:
            self.bodies += 1
        if first in CLOSERS:
            self.bodies = max(self.bodies - 1, 0)
        body = words[len(keywords) :]
        if body and body[0].lower() == "case":
            self.cases += 1
        if first == "esac":
            self.cases = max(self.cases - 1, 0)
        changed = self.folder_after(words, keywords, after)
        if changed is not self.folder:
            self.chained = changed is not None and self.before == "&&"
            self.folder = changed

    def folder_after(
        self, words: list[str], keywords: list[str], after: str
    ) -> Path | None:
        """The folder after the simple command `words` ran, before the
        operator `after`."""
        folder = self.folder
        ran = unwrap(words)
        if not ran:
            # `GIT_DIR=...` alone sets it for the rest of the shell.
            return None if any(GIT_ENV.match(w) for w in words) else folder
        name = program(ran[0])
        if "$" in name or "`" in name:
            return None  # a program the shell expands (`$c`, `$(echo cd)`)
        if name in DECLARE and any(GIT_ENV.match(w) for w in ran[1:]):
            return None
        if name in UNKNOWN_FOLDER_AFTER:
            return None
        if any(program(w) in FOLDER_CHANGERS for w in ran[1:]):
            return None  # `xargs cd`, PowerShell `try { cd A }`, ...
        if name not in FOLDER_CHANGERS:
            return folder
        prefix = words[len(keywords) : len(words) - len(ran)]
        sure = (
            name in self.followed
            and all(ASSIGNMENT.match(w) or w in SHELL_RUNS for w in prefix)
            and self.bodies == 0
            and not any(k.lower() in UNSURE_KEYWORDS for k in keywords)
            and self.before in SEQUENCE | {"&&"}
            and after in SEQUENCE | {"&&"}
        )
        return cd_target(ran[1:], folder) if sure else None


def nested_command(words: list[str]) -> str | None:
    """The command a shell is given as text: `bash -c "..."`, `cmd /c ...`,
    `powershell -Command ...`, `eval ...`."""
    first, rest = program(words[0]), words[1:]
    for i, word in enumerate(rest):
        lower = word.lower()
        if first in SHELLS and re.fullmatch(r"-[a-z]*c[a-z]*", word):
            return " ".join(rest[i + 1 : i + 2])
        if first == "cmd" and lower in ("/c", "/k"):
            return " ".join(rest[i + 1 :])
        if first in ("powershell", "pwsh") and lower in ("-c", "-command"):
            return " ".join(rest[i + 1 :])
    if first == "eval":
        return " ".join(rest)
    return None


def check_playwright(words: list[str]) -> None:
    if program(words[0]) != "playwright-cli":
        return
    sub = words[1] if len(words) > 1 else ""
    if sub in PLAYWRIGHT_OBSERVE:
        return
    if sub == "open":
        check_playwright_open(words[2:])
        return
    raise Blocked(
        f"playwright-cli {sub}".strip(),
        "only observe commands are allowed (Must never #1)",
    )


def check_playwright_open(args: list[str]) -> None:
    if any(a.startswith(("--persistent", "--profile")) for a in args):
        raise Blocked("playwright-cli open", "no persistent profile (it saves state)")
    urls = [a for a in args if "://" in a]
    test_urls = [u for u in urls if u == TEST_ORIGIN or u.startswith(TEST_ORIGIN + "/")]
    if not test_urls or len(test_urls) != len(urls):
        raise Blocked("playwright-cli open", "only the test-site URL may be opened")


def git_args(words: list[str], verbs: tuple[str, ...]) -> tuple[str, list[str]] | None:
    """(verb, args after it) if `words` is `git [opts] <verb> ...`."""
    if program(words[0]) != "git":
        return None
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in GIT_VALUE_OPTIONS else 1
    if i < len(words) and words[i] in verbs:
        return words[i], words[i + 1 :]
    return None


def current_branch(folder: Path | None) -> str | None:
    """The branch checked out in `folder`; None if unknown."""
    if folder is None:
        return None
    try:
        result = subprocess.run(
            ["git", "symbolic-ref", "--short", "-q", "HEAD"],
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except OSError:  # no such folder
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def check_push(args: list[str], folder: Path | None) -> None:
    """`folder`: where the push runs, for its current branch (None: unknown)."""
    flags = [a for a in args if a.startswith("-")]
    positional = [a for a in args if not a.startswith("-")]
    for flag in flags:
        short_force = not flag.startswith("--") and "f" in flag[1:]
        if flag.startswith("--force") or short_force:
            raise Blocked("force push", "never force-push (Must never #9)")
        if flag in ("--all", "--mirror"):
            raise Blocked("push to main", f"{flag} pushes main too (Must never #9)")
    # positional[0] is the remote; the rest are refspecs.
    for refspec in positional[1:]:
        if refspec.startswith("+"):
            raise Blocked("force push", "a + refspec forces (Must never #9)")
        source, _, dest = refspec.partition(":")
        target = dest or source
        if target in ("HEAD", "@"):
            target = current_branch(folder)
            if target is None:
                raise Blocked(
                    "push to main",
                    "HEAD on an unknown branch or in an unknown folder (Must never #9)",
                )
        if target in ("main", "refs/heads/main"):
            raise Blocked("push to main", "never push to main (Must never #9)")
    if len(positional) <= 1:
        branch = current_branch(folder)
        if branch is None or branch == "main":
            raise Blocked(
                "push to main",
                "a bare push from main, or from an unknown branch or folder "
                "(Must never #9)",
            )


def check_rm(words: list[str]) -> None:
    if program(words[0]) != "rm":
        return
    letters = "".join(
        w[1:] for w in words if w.startswith("-") and not w.startswith("--")
    )
    recursive = "r" in letters.lower() or "--recursive" in words
    force = "f" in letters or "--force" in words
    if recursive and force:
        raise Blocked("rm -rf", "delete by hand if it's really needed")


def check_stage(args: list[str]) -> None:
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if arg in ("-m", "--message", "-F", "--file", "-C", "-c"):
            skip_next = True  # the next word is a message or a file, not a path
            continue
        parts = [p for p in re.split(r"[\\/]", arg.lower()) if p]
        if any(p in REAL_DATA_DIRS or p.startswith(".env") for p in parts):
            raise Blocked(
                "staging real data or secrets",
                f"{arg} never goes in git (Must never #5, #6)",
            )


def shell_of(words: list[str], shell: str) -> str:
    """The shell that runs a nested command (`bash -c`, `pwsh -c`, `cmd /c`;
    `eval` runs in the same one)."""
    first = program(words[0])
    if first in SHELLS:
        return "bash"
    if first in ("powershell", "pwsh"):
        return "powershell"
    return "cmd" if first == "cmd" else shell


def check(command: str, cwd: Path | None, depth: int = 0, shell: str = "bash") -> None:
    """`cwd`: the folder the command starts in (None: unknown); `shell`:
    "bash", "powershell" or "cmd"."""
    if depth == 0 and ALLOWED_MERGE.fullmatch(command.strip()):
        return
    for rule, why, pattern in TEXT_RULES:
        if pattern.search(command):
            raise Blocked(rule, why)
    for raw, start in located_commands(command, cwd, shell):
        bare = drop_keywords(raw)
        if bare and (is_bare(bare, "env") or is_bare(bare, "set")):
            raise Blocked(f"bare {bare[0]}", "it prints every variable (Must never #5)")
        words = unwrap(raw)
        if not words:
            continue
        folder = command_folder(raw, words, start)
        inner = nested_command(words)
        if inner is not None:
            if depth >= MAX_DEPTH:
                raise Blocked("nested command", "too deeply nested to check")
            check(inner, folder, depth + 1, shell_of(words, shell))
            continue
        check_playwright(words)
        check_rm(words)
        push = git_args(words, ("push",))
        if push:
            check_push(push[1], folder)
        stage = git_args(words, ("add", "commit"))
        if stage:
            check_stage(stage[1])


def ask_first(command: str) -> str | None:
    """Why to ask before `command`, or None."""
    text = command.replace("\\", "/").lower()
    named = sorted(name for name in ASK_FILES if name in text)
    if named and WRITE_PATTERN.search(text):
        return f"a Bash write may change ask-first {', '.join(named)}"
    return None


def block(message: str) -> None:
    sys.stderr.write(
        f"{HOOK}: blocked - {message}. Joey does this by hand, outside Claude Code.\n"
    )
    sys.exit(2)


def main() -> None:
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        tool = payload.get("tool_name")
        if tool not in TOOLS:
            raise Blocked("unexpected tool", f"{tool!r} isn't Bash or PowerShell")
        command = payload["tool_input"]["command"]
        if not isinstance(command, str):
            raise TypeError("tool_input.command is not text")
        shell = "powershell" if tool == "PowerShell" else "bash"
        check(command, Path(payload.get("cwd") or "."), shell=shell)
        reason = ask_first(command)
    except Blocked as exc:
        block(str(exc))
    except Exception as exc:  # fail closed
        block(f"hook error ({type(exc).__name__}), so the command is not run")
    if reason:
        decision = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": f"{HOOK}: {reason}",
            }
        }
        sys.stdout.write(json.dumps(decision))


if __name__ == "__main__":
    main()
