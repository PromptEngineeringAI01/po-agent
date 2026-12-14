"""Real client data in added lines.

Run: `uv run scripts/real_data.py --staged` (the pre-commit hook, on the
staged lines) or `uv run scripts/real_data.py <ref>` (every commit in
origin/main..<ref>; /verify-pr runs it through scripts/verify_pr.py).

Decisions, 2 Dec 2026, process (real data checked, not only reviewed): a lot
number and a postcode from a live Note title reached a public test in PR 230,
and only review caught it (CLAUDE.md Must never #6). Two rules, on added
lines only (existing lines stay):

- shape, needs nothing: a state and postcode (`WA` and 4 digits) whose
  postcode isn't one of FAKE_POSTCODES, the fakes the tests already use;
- private values, when the main checkout's `private/` is in reach (Joey's
  laptop; a worktree finds it through git's common dir; `--private` names
  another folder): a number of 4 or more digits or a lot number (`Lot 1`)
  from any text file in `private/`, or a word of 3 or more letters from an
  address, Note title or Note body in its `.toml` files. A value already in
  the base tree (HEAD for `--staged`, else the merge base with origin/main)
  doesn't count: it is public already, as the 3 trial POs' numbers are. Nor
  does a bare number that is an obvious fake: one digit repeated, a run up
  or down (1234, 4321), or a year 1900-2099; a lot number is never excused
  (lots run 1 up, and estates use 1900-2099). `uv.lock` is skipped
  (generated), and its hashes make nothing public. A new file's name counts
  like a line, masked in the output, and a finding's path is masked the
  same way. A postcode counts in either order ("WA 6xxx" or "6xxx WA"), a
  number only as a whole run not after a letter, and a lot number with or
  without a space ("Lot61").

Each finding prints as `real-data: FAIL: [<sha> ]<path>:<line>: <what>`,
never the value, then `real-data: <n> found`; exit 1 on any finding, 2 when
git fails. Without `private/` it says so and runs the shape rule only (CI,
the Mac Mini). Each commit of a branch counts on its own: a value added and
then replaced is still in the pushed history; a merge commit counts for
the lines new to all its parents (typed while resolving a conflict). PDFs
aren't read (pypdf takes about 8 s over `private/`'s, on every commit):
their values reach the check through the fixtures and captures that copy
them. Standard library and git.
"""

import argparse
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Iterator
from pathlib import Path

FAKE_POSTCODES = ("6000", "6998", "6999")
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
# Upper case only, as addresses and PO PDFs write them: "Act 2001" isn't one.
# Either order: "Suburb WA 6xxx" or, as MySys writes it, "Suburb 6xxx WA".
_STATE = rf"\b(?:{'|'.join(STATES)})\b"
POSTCODES = (
    re.compile(rf"{_STATE}[ \t]*,?[ \t]*(\d{{4}})(?!\d)"),
    re.compile(rf"(?<![0-9A-Za-z])(\d{{4}})[ \t]*,?[ \t]*{_STATE}"),
)
# Not after a letter or digit: a run inside a hash or an id isn't a value.
NUMBER = re.compile(r"(?<![0-9A-Za-z])\d{4,}(?!\d)")
# One file name part to mask: a word, or any digit run (a lot can be short).
NAME_PART = re.compile(r"[A-Za-z]{3,}|\d+")
# Any length, with or without a space or "_" ("Lot 7", "Lot61", "x_lot23"),
# but not inside a word ("pilot 12").
LOT = re.compile(r"(?<![A-Za-z])lot[ \t.:#_-]*(\d+)(?!\d)", re.IGNORECASE)
WORD = re.compile(r"[A-Za-z]{3,}")

TEXT_SUFFIXES = (
    ".toml",
    ".yml",
    ".yaml",
    ".json",
    ".md",
    ".txt",
    ".csv",
    ".html",
    ".log",
)
ADDRESS_KEYS = ("address", "note_title", "note_body")
# Generated, never hand-edited (CLAUDE.md): its package sizes are 4+ digit
# numbers that matched private/ by chance (22 false hits in one PR of the
# last 60), and its hashes hold digit runs of every kind.
SKIPPED = ("uv.lock",)

POSTCODE_FOUND = "a postcode that is not a fake (use " + (
    ", ".join(FAKE_POSTCODES[:-1]) + f" or {FAKE_POSTCODES[-1]})"
)
NUMBER_FOUND = "a number from private/"
LOT_FOUND = "a lot number from private/"
WORD_FOUND = "an address or Note-title word from private/"

# Explicit, so diff.noprefix or diff.mnemonicPrefix can't hide every path.
DIFF_PREFIXES = ("--src-prefix=a/", "--dst-prefix=b/")

HUNK = re.compile(r"@@ -\S+ \+(\d+)")
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # git's, in every repo

Token = tuple[str, str]  # (kind, value): ("number", ...), ("lot", ...), ("word", ...)


class ToolError(Exception):
    """git failed; the message says which command."""


def git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",  # a non-UTF-8 file must not crash it
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ToolError(f"git {' '.join(args[:2])} failed: {exc}") from exc


# --- diffs --------------------------------------------------------------------


def _hunk_start(line: str) -> int:
    match = HUNK.match(line)
    return int(match.group(1)) if match else 0


# git C-quotes a path holding `"`, a backslash, a control character or (with
# core.quotepath on) a non-ASCII byte: `"a\"b.py"`, `"\303\251.py"`.
C_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13}
C_ESCAPES |= {'"': 34, "\\": 92}
OCTAL = re.compile(r"[0-3][0-7]{2}")


def unquote_path(path: str) -> str:
    """A path as git C-quotes it, back to the raw name; any other unchanged."""
    if len(path) < 2 or path[0] != '"' or path[-1] != '"':
        return path
    body = path[1:-1]
    raw = bytearray()
    i = 0
    while i < len(body):
        if body[i] == "\\":
            code = C_ESCAPES.get(body[i + 1 : i + 2])
            if code is not None:
                raw.append(code)
                i += 2
                continue
            if OCTAL.fullmatch(body, i + 1, i + 4):
                raw.append(int(body[i + 1 : i + 4], 8))
                i += 4
                continue
        raw += body[i].encode("utf-8")
        i += 1
    return raw.decode("utf-8", errors="replace")


def diff_target(line: str) -> str:
    """The path in a `+++ ` header line, "" for /dev/null. git ends the line
    with a tab when the name has a space (a tab in a name is quoted, `\\t`)
    and quotes a name it must escape."""
    target = unquote_path(line[4:].removesuffix("\t"))
    return target[2:] if target.startswith("b/") else ""


def new_paths(diff: str) -> list[str]:
    """The files a `git diff` adds (with --no-renames, a rename's new name too)."""
    found = []
    is_new = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            is_new = False
        elif line.startswith("new file mode"):
            is_new = True
        elif is_new and line.startswith("+++ "):
            if path := diff_target(line):
                found.append(path)
            is_new = False
    return found


def added_lines(diff: str) -> Iterator[tuple[str, int, str]]:
    """(path, line number, text) for each added line of a `git diff -U0`
    run with DIFF_PREFIXES."""
    path = ""
    number = 0
    in_header = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            in_header = True
        elif in_header:
            if line.startswith("+++ "):
                path = diff_target(line)
            elif line.startswith("@@"):
                in_header = False
                number = _hunk_start(line)
        elif line.startswith("@@"):
            number = _hunk_start(line)
        elif line.startswith("+"):
            if path:
                yield path, number, line[1:]
            number += 1


# --- tokens -------------------------------------------------------------------


def obvious_fake(number: str) -> bool:
    """One digit repeated, a run up or down, or a 4-digit year 1900-2099."""
    steps = {int(b) - int(a) for a, b in zip(number, number[1:], strict=False)}
    if len(steps) == 1 and steps <= {-1, 0, 1}:
        return True
    return len(number) == 4 and 1900 <= int(number) <= 2099


def value_tokens(text: str) -> set[Token]:
    """The numbers and lot numbers in `text`."""
    found = {("number", n) for n in NUMBER.findall(text)}
    return found | {("lot", n) for n in LOT.findall(text)}


def word_tokens(text: str) -> set[Token]:
    return {("word", w.lower()) for w in WORD.findall(text)}


def _strings(value: object, key: str | None = None) -> Iterator[tuple[str | None, str]]:
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v, key)
    elif isinstance(value, str):
        yield key, value


def address_words(toml_text: str) -> set[Token]:
    """The words of every address, Note title and Note body in a .toml file."""
    try:
        data = tomllib.loads(toml_text)
    except tomllib.TOMLDecodeError:
        return set()
    found: set[Token] = set()
    for key, value in _strings(data):
        if key in ADDRESS_KEYS:
            found |= word_tokens(value)
    return found


def private_tokens(private: Path) -> set[Token]:
    found: set[Token] = set()
    for path in sorted(private.rglob("*")):
        suffix = path.suffix.lower()
        if not path.is_file():
            continue
        if suffix not in TEXT_SUFFIXES:
            continue
        try:
            text = path.read_text("utf-8", "replace")
        except OSError:
            # Never the path: a capture's file name can hold a PO number.
            print("real-data: a private/ file could not be read; skipped")
            continue
        found |= value_tokens(text)
        if suffix == ".toml":
            found |= address_words(text)
    return found


def tree_tokens(rev: str | None) -> set[Token]:
    """Every number, lot number and word in the text files of `rev`."""
    if rev is None:
        return set()
    excluded = [f":(exclude){path}" for path in SKIPPED]
    text = git("grep", "-I", "-h", "--no-color", "-e", "", rev, "--", ".", *excluded)
    return value_tokens(text) | word_tokens(text)


def default_private() -> Path:
    """The main checkout's private/, from this checkout or any of its worktrees."""
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    return Path(common).parent / "private"


def secret_tokens(private: Path, base: str | None) -> set[Token]:
    """private/'s values not already in the base tree; empty without private/."""
    if not private.is_dir():
        return set()
    return private_tokens(private) - tree_tokens(base)


# --- findings -----------------------------------------------------------------


def line_kinds(text: str, secret: set[Token]) -> list[str]:
    """What an added line holds, one entry per kind, in a fixed order."""
    kinds = []
    postcodes = [m.group(1) for regex in POSTCODES for m in regex.finditer(text)]
    if any(code not in FAKE_POSTCODES for code in postcodes):
        kinds.append(POSTCODE_FOUND)
    numbers = NUMBER.findall(text)
    if any(("number", n) in secret and not obvious_fake(n) for n in numbers):
        kinds.append(NUMBER_FOUND)
    # Never excused as a fake: lots run 1 up, and estates use 1900-2099.
    if any(("lot", n) in secret for n in LOT.findall(text)):
        kinds.append(LOT_FOUND)
    if any(token in secret for token in word_tokens(text)):
        kinds.append(WORD_FOUND)
    return kinds


def masked(path: str, secret: set[Token]) -> str:
    """`path` with each part that is a private/ value replaced by `***`."""

    def mask(match: re.Match[str]) -> str:
        part = match.group(0)
        if part.isdigit():
            hidden = ("lot", part) in secret or (
                ("number", part) in secret and not obvious_fake(part)
            )
        else:
            hidden = ("word", part.lower()) in secret
        return "***" if hidden else part

    return NAME_PART.sub(mask, path)


def _findings(
    paths: Iterable[str],
    lines: Iterable[tuple[str, int, str]],
    secret: set[Token],
    prefix: str,
) -> list[str]:
    found = [
        f"{prefix}{masked(path, secret)}: {kind} (in the file name)"
        for path in paths
        if path not in SKIPPED
        for kind in line_kinds(path, secret)
    ]
    return found + [
        f"{prefix}{masked(path, secret)}:{number}: {kind}"
        for path, number, text in lines
        if path not in SKIPPED
        for kind in line_kinds(text, secret)
    ]


def findings(diff: str, secret: set[Token], prefix: str = "") -> list[str]:
    """`[<prefix> ]<path>: <what> (in the file name)` per kind found in each new
    file's name; then `[<prefix> ]<path>:<line>: <what>` per kind found in each
    added line; the path masked in both. `diff` is a `git diff -U0` run with
    DIFF_PREFIXES."""
    return _findings(new_paths(diff), added_lines(diff), secret, prefix)


def merge_findings(diffs: list[str], secret: set[Token], prefix: str) -> list[str]:
    """`findings` for a merge: only what is new to every parent (`diffs` holds
    one `git diff -U0 <parent> <merge>` per parent), the lines typed while
    resolving a conflict."""
    paths = set.intersection(*(set(new_paths(d)) for d in diffs))
    common = set.intersection(
        *({(path, text) for path, _, text in added_lines(d)} for d in diffs)
    )
    lines = [
        (path, number, text)
        for path, number, text in added_lines(diffs[0])
        if (path, text) in common
    ]
    return _findings(sorted(paths), lines, secret, prefix)


def _head() -> str | None:
    try:
        return git("rev-parse", "--verify", "-q", "HEAD").strip() or None
    except ToolError:
        return None  # no commit yet


def staged_findings(private: Path) -> list[str]:
    secret = secret_tokens(private, _head())
    diff = git(
        "diff",
        "--cached",
        "-U0",
        "--no-color",
        "--no-renames",
        "--no-ext-diff",
        *DIFF_PREFIXES,
    )
    return findings(diff, secret)


def _diff(old: str, new: str) -> str:
    return git(
        "diff",
        "-U0",
        "--no-color",
        "--no-renames",
        "--no-ext-diff",
        *DIFF_PREFIXES,
        old,
        new,
    )


def branch_findings(ref: str, private: Path) -> list[str]:
    """Each commit in origin/main..ref on its own, prefixed by its short sha;
    a merge commit for what is new to all its parents."""
    base = git("merge-base", "origin/main", ref).strip()
    secret = secret_tokens(private, base)
    found = []
    for row in git(
        "rev-list", "--reverse", "--parents", f"origin/main..{ref}"
    ).splitlines():
        sha, *parents = row.split()
        prefix = f"{sha[:7]} "
        if len(parents) > 1:
            diffs = [_diff(parent, sha) for parent in parents]
            found += merge_findings(diffs, secret, prefix)
        else:
            # A root commit has no parent: diff against the empty tree.
            old = parents[0] if parents else EMPTY_TREE
            found += findings(_diff(old, sha), secret, prefix)
    return found


# --- main ---------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Real client data in added lines.")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--staged", action="store_true", help="the staged lines")
    target.add_argument("ref", nargs="?", help="every commit in origin/main..<ref>")
    parser.add_argument(
        "--private", help="the private/ folder (default: the main checkout's)"
    )
    args = parser.parse_args(argv)
    try:
        private = Path(args.private) if args.private else default_private()
        if not private.is_dir():
            print(f"real-data: private/ not found ({private}); shape rule only")
        found = (
            staged_findings(private)
            if args.staged
            else branch_findings(args.ref, private)
        )
    except ToolError as exc:
        print(f"real-data: {exc}")
        return 2
    for line in found:
        print(f"real-data: FAIL: {line}")
    print(f"real-data: {len(found)} found")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
