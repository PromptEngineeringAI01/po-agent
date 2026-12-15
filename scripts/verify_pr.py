"""The mechanical half of /verify-pr.

Run: `uv run scripts/verify_pr.py origin/<branch> --pr <n>`.

Audit fix #2 (24 Nov 2026): the rules in .claude/skills/verify-pr/SKILL.md
steps 2-4 that need no judgement, run as code, so the LLM verifier keeps only
the judgement calls. It diffs the ref (default HEAD) against its merge base
with origin/main (fetch first), like scripts/risk.py, and prints one line per
finding:

- FAIL: a commit not starting `test:` touches `tests/`, or a `test:` commit
  touches `src/`; a subject that isn't a Conventional Commit of type feat,
  fix, test, docs, chore or refactor (merge commits skipped); an em dash in
  an added line; in an added line, a Playwright action outside the guard
  (in every file but prose: .md, .markdown, .txt, .rst, any case, since
  prose can't call anything), the live host outside its allowed files, or
  the Anthropic key's variable name outside tests/test_config_secrets.py
  (both in every file type); real client data in an added line of any
  commit (scripts/real_data.py: a postcode that isn't a fake, and with the
  main checkout's private/ in reach, a value from it); a PR body without
  Intent, What changed, Risk or Testing, or whose stated risk is below
  risk.py's; a Risk that says "high, dormant" on a PR that changes a path
  that is never dormant (docs/workflow.md step 6: anything under `src/`,
  `scripts/` or `config/`, or any other high file, except Agent 3's
  `src/po_agent/summit_variation/`); a PR with a feat or fix commit whose
  body has no Task section naming a task from the branch's tasks/todo.md
  (its `**<id>**`) or `none: <why>` (decisions, 11 Dec 2026, workflow gates);
  and the rule audit's four (docs/rule-audit.md top 1-4; decisions, 11 Dec
  2026): a PR touching the guard, `scripts/guard_check.py`, `.claude/hooks/`,
  `.claude/settings*.json` or `.github/workflows/` (Joey merges it); a PR
  that changes an ask-first file, the hook's own `ASK_FILES`
  (`.claude/hooks/protect_paths.py`), by whatever route (merged only on
  Joey's OK; decisions, 15 Dec 2026); a PR that changes or deletes lines
  under `tests/` that are on main and adds no `docs/decisions.md` lines; a PR
  touching a reader or address rule with no `false PROCEED: 0` in its Testing
  section (or no body); a PR touching `core/output.py`, the guard,
  `scripts/guard_check.py` or `config/` that adds no `docs/decisions.md`
  lines; a skip or xfail marker (or a deselect marker, `SkipTest`,
  `collect_ignore`) in an added line of a test file, in a merge commit or
  one not starting `test:`, or in a `test:` commit of a PR that adds no
  `docs/decisions.md` lines (decisions, 14 Dec 2026).
- WARN: `uv.lock` or `pyproject.toml` changed (the PR must say Joey approved
  the dependency); no PR body given.
- REVIEW: a safety-sensitive file changed (the LLM reads its diff); a skip
  or xfail marker added in a `test:` commit of a PR with a decisions entry;
  or more than 400 lines changed.

Every path rule reads git's raw path (`-z`, or a diff header unquoted). The
rule-audit rules, rule 1, the markers and the REVIEW list match it resolved
and case-folded, also unquoted when git C-quoted it (decisions, 14 Dec
2026); the dormant rule and risk.py's levels still match it as given.

The last line is `verify_pr: <n> fail, <n> warn`; exit 1 on any FAIL, 2 when
git or gh fails or the hook has no `ASK_FILES`. The PR body comes from
`gh pr view <n> --json body` with `--pr`, or from a file with
`--body-file`. Standard library, git and gh, plus LIVE_HOST from
po_agent.core.config and scripts/real_data.py.

The live host is never written here: it comes from LIVE_HOST in
po_agent.core.config (CLAUDE.md Must never #3). The Anthropic key's variable
name is built from parts, so this file never holds it whole.
"""

import argparse
import fnmatch
import functools
import posixpath
import re
import runpy
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

import real_data
import risk
from real_data import added_lines, unquote_path

from po_agent.core.config import LIVE_HOST

TYPES = ("feat", "fix", "test", "docs", "chore", "refactor")
SUBJECT = re.compile(rf"^({'|'.join(TYPES)}): \S")
EM_DASH = chr(0x2014)  # never the character itself (CLAUDE.md)

GUARD = "src/po_agent/mysys/guard.py"
ACTIONS = ("click", "fill", "check", "set_input_files", "evaluate", "dispatch_event")
# Whole names only: `guard_check(` or `checked(` is not a Playwright action.
ACTION = re.compile(rf"\b({'|'.join(ACTIONS)})\(")
# Prose can't call anything, so the action rule skips it (the verify-pr skill
# names the calls). A denylist, so a new runnable type (.sh, .js, no
# extension) stays checked.
PROSE_SUFFIXES = (".md", ".markdown", ".txt", ".rst")
# The test host ends in the live host's name, so it is excluded, as in
# .claude/hooks/guard_bash.py.
LIVE = re.compile(rf"(?<!test-){re.escape(LIVE_HOST)}", re.IGNORECASE)
LIVE_HOST_FILES = (
    "src/po_agent/core/config.py",
    "config/live.toml",
    ".claude/hooks/guard_bash.py",
    "tests/test_hooks.py",
)
KEY_NAME = "ANTHROPIC" + "_API_KEY"
KEY_FILE = "tests/test_config_secrets.py"

DEPENDENCY_FILES = ("uv.lock", "pyproject.toml")
# Decisions, 2 Dec 2026, leaner process: a "high, dormant" PR gets the medium
# review, so it may change only code no run reaches yet. Agent 3's folder is
# that code until the PR that first lifts any part of its run's refusal;
# that PR touches the run path, so it is never dormant itself.
# Right after the stated level: "**High, dormant**" or "High**, dormant".
DORMANT = re.compile(r"\W{0,4}dormant\b", re.IGNORECASE)
DORMANT_ELIGIBLE = ("src/po_agent/summit_variation/",)
NEVER_DORMANT_PREFIXES = ("src/", "scripts/", "config/")
SECTIONS = ("Intent", "What changed", "Risk", "Testing")

# verify-pr step 3: the files whose diff the LLM must read and judge.
SAFETY_FILES = (
    GUARD,
    "scripts/guard_check.py",
    "scripts/check.py",
    # The scripts that grade a PR, so a PR can't loosen them unseen.
    "scripts/risk.py",
    "scripts/verify_pr.py",
    "scripts/real_data.py",
    "config/test.toml",
    "docs/macmini-setup.md",
    "scripts/macmini-run.sh",
    "src/po_agent/b1/address.py",
)
SAFETY_PREFIXES = (".claude/", ".github/workflows/")
SAFETY_GLOBS = ("*.plist",)


class ToolError(Exception):
    """git or gh failed; the message says which command."""


def _run(args: list[str]) -> str:
    try:
        return subprocess.run(
            args,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",  # a non-UTF-8 file in the diff must not crash it
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ToolError(f"{' '.join(args[:3])} failed: {exc}") from exc


def git(*args: str) -> str:
    return _run(["git", "-c", "core.quotepath=false", *args])


# --- commits ------------------------------------------------------------------


def commit_findings(ref: str) -> list[str]:
    """Rules 1 and 2, per commit in origin/main..ref."""
    findings = []
    log = git("log", "--reverse", "--format=%H%x00%P%x00%s", f"origin/main..{ref}")
    for row in log.splitlines():
        sha, parents, subject = row.split("\x00", 2)
        if len(parents.split()) > 1:
            continue  # a merge commit
        short = sha[:7]
        if not SUBJECT.match(subject):
            findings.append(
                f"FAIL: not a Conventional Commit ({', '.join(TYPES)}):"
                f" {short} {subject}"
            )
        is_test = subject.startswith("test:")
        # -z: the raw path, never git's C-quoted `"tests/a\"b.py"`.
        files = git(
            *("diff-tree", "-r", "-z", "--no-renames", "--no-commit-id"),
            *("--name-only", sha),
        )
        for path in filter(None, files.split("\0")):
            if not is_test and _matches(path, prefixes=("tests/",)):
                findings.append(
                    f"FAIL: tests/ changed outside a test: commit: {short} {path}"
                )
            if is_test and _matches(path, prefixes=("src/",)):
                findings.append(f"FAIL: src/ changed in a test: commit: {short} {path}")
    return findings


# --- added lines --------------------------------------------------------------


def line_findings(diff: str) -> list[str]:
    """Rules 3 and 4, on added lines only (existing lines stay)."""
    findings = []
    for path, number, text in added_lines(diff):
        where = f"{path}:{number}"
        if EM_DASH in text:
            findings.append(f"FAIL: em dash in an added line: {where}")
        prose = path.lower().endswith(PROSE_SUFFIXES)
        if not prose and path != GUARD and ACTION.search(text):
            findings.append(f"FAIL: Playwright action outside {GUARD}: {where}")
        if path not in LIVE_HOST_FILES and LIVE.search(text):
            findings.append(f"FAIL: live host outside its allowed files: {where}")
        if path != KEY_FILE and KEY_NAME in text:
            findings.append(f"FAIL: Anthropic key variable outside {KEY_FILE}: {where}")
    return findings


# --- changed files ------------------------------------------------------------


def is_safety_sensitive(path: str) -> bool:
    """Unquoted, resolved and case-folded first, like the rule audit's paths
    (decisions, 14 Dec 2026); `*.plist` matches in any folder."""
    return (
        _matches(path, SAFETY_FILES, SAFETY_PREFIXES, SAFETY_GLOBS)
        or needs_seam(path)  # readers, address rules (rule audit item 3)
    )


def file_findings(paths: list[str], lines: int) -> list[str]:
    """Rules 5 and 7."""
    findings = [
        f"WARN: dependency file changed (the PR must say Joey approved it): {path}"
        for path in paths
        if path in DEPENDENCY_FILES
    ]
    findings += [
        f"REVIEW: safety-sensitive file changed: {path}"
        for path in paths
        if is_safety_sensitive(path)
    ]
    if lines > risk.LARGE:
        findings.append(
            f"REVIEW: {lines} lines changed (over {risk.LARGE}); consider splitting"
            " the PR"
        )
    return findings


# --- the PR body --------------------------------------------------------------


def sections(body: str) -> dict[str, str]:
    """Each markdown heading's title (lowercased) and the text under it."""
    found: dict[str, str] = {}
    title = None
    for line in body.splitlines():
        heading = re.match(r"#{1,6}\s+(.+?)\s*#*\s*$", line)
        if heading:
            title = heading.group(1).lower()
            found[title] = ""
        elif title is not None:
            found[title] += line + "\n"
    return found


def never_dormant(path: str) -> bool:
    """True when a "high, dormant" PR may not change `path`."""
    path = path.replace("\\", "/")
    if path.startswith(DORMANT_ELIGIBLE):
        return False
    return risk.classify(path) == "high" or path.startswith(NEVER_DORMANT_PREFIXES)


def body_findings(body: str, computed: str, paths: Iterable[str] = ()) -> list[str]:
    """Rule 6: the four sections, a stated risk no lower than computed, and no
    never-dormant path under a "high, dormant" Risk."""
    found = sections(body)
    findings = [
        f"FAIL: PR body lacks the {name} section"
        for name in SECTIONS
        if name.lower() not in found
    ]
    if "risk" in found:
        level = re.search(r"\b(low|medium|high)\b", found["risk"], re.IGNORECASE)
        if not level:
            findings.append(
                "FAIL: the Risk section states no level (low, medium or high)"
            )
        else:
            stated = level.group(1).lower()
            if risk.LEVELS.index(stated) < risk.LEVELS.index(computed):
                findings.append(
                    f"FAIL: stated risk {stated} is below the computed {computed}"
                )
            # The stated level only: prose that names the rule isn't a claim.
            if stated == "high" and DORMANT.match(found["risk"], level.end()):
                findings += [
                    f"FAIL: Risk says high, dormant, but {path} is never dormant"
                    " (docs/workflow.md step 6)"
                    for path in sorted(paths)
                    if never_dormant(path)
                ]
    return findings


# Rule 7 (decisions, 11 Dec 2026, workflow gates): a feat or fix PR names the
# task it builds, so a fresh advisor can't ship feature work off the plan.
FEATURE = re.compile(r"(feat|fix)(\([^)]*\))?!?:")
TODO_ID = re.compile(r"^\s*- \[[ xX]\] \*\*(.+?)\*\*", re.MULTILINE)
NONE_WHY = re.compile(r"none\s*:\s*\S", re.IGNORECASE)
NO_TASK = (
    "FAIL: a feat or fix PR names no task: add a Task section with a task"
    " from tasks/todo.md, or 'none: <why>'"
)
WRONG_TASK = (
    "FAIL: the Task section names no task from tasks/todo.md (or 'none: <why>')"
)


def task_findings(body: str, subjects: Iterable[str], todo: str) -> list[str]:
    """Rule 7: with a feat or fix commit, a Task section that names an id from
    `todo` (as a whole word) or says `none: <why>`."""
    if not any(FEATURE.match(subject) for subject in subjects):
        return []
    found = sections(body)
    if "task" not in found:
        return [NO_TASK]
    text = found["task"].strip()
    if NONE_WHY.match(text):
        return []
    for task_id in TODO_ID.findall(todo):
        if re.search(rf"(?<![\w.]){re.escape(task_id)}(?![\w.])", text):
            return []
    return [WRONG_TASK]


def branch_subjects(ref: str) -> list[str]:
    return git("log", "--no-merges", "--format=%s", f"origin/main..{ref}").splitlines()


def branch_todo(ref: str) -> str:
    """The branch's own tasks/todo.md, so a task it adds counts; "" if none."""
    try:
        return git("show", f"{ref}:tasks/todo.md")
    except ToolError:
        return ""


# --- the rule audit's conversions 1-4 (decisions, 11 Dec 2026) ----------------
# docs/rule-audit.md "Top conversions": rules /verify-pr read by hand. A path
# is resolved first (`\`, `./`, `..`, and case, since the Mac Mini's disk
# ignores it), then matched as a whole file, folder or glob: so
# `config/../src/x.py` is not under config/ and `guard.py.orig` is not the
# guard. A path in git's C-quotes (`"a\"b.py"`) is matched both as given and
# unquoted, so either form trips a rule (decisions, 14 Dec 2026). The
# patterns are lower case to match.

DECISIONS = "docs/decisions.md"  # exact: a look-alike file is no entry
JOEY_FILES = (GUARD, "scripts/guard_check.py")
JOEY_PREFIXES = (".claude/hooks/", ".github/workflows/")
JOEY_GLOBS = (".claude/settings*.json",)
# The hooks ask Joey before Claude edits one of these, but they see only how it
# is edited: a script run from Bash hides the path, so no prompt appears. Here
# the PR's diff is the evidence. Read from the hook, the one list, which only
# Joey changes (decisions, 15 Dec 2026).
PROTECT_PATHS = Path(__file__).resolve().parents[1] / ".claude/hooks/protect_paths.py"
SEAM_FILES = ("src/po_agent/b1/readers.py",)
SEAM_GLOBS = ("src/po_agent/*/reader_rules.py", "src/po_agent/*/address.py")
SEAM_LINE = "false PROCEED: 0"
DECIDE_FILES = ("src/po_agent/core/output.py", GUARD, "scripts/guard_check.py")
DECIDE_PREFIXES = ("config/",)


def resolved(path: str) -> str:
    return posixpath.normpath(path.replace("\\", "/")).casefold()


def _forms(path: str) -> set[str]:
    """The path resolved as given and, if git quoted it, unquoted first; each
    also with `\\` kept as a name character, as git on Linux and macOS keeps
    it (`tests/..\\x.py` is a file in tests/). A raw -z path that starts and
    ends with `"` is unquoted too: deliberate, since a form only adds
    matches, never removes one."""
    found = set()
    for name in (path, unquote_path(path)):
        found |= {resolved(name), posixpath.normpath(name).casefold()}
    return found


def _matches(
    path: str,
    files: tuple[str, ...] = (),
    prefixes: tuple[str, ...] = (),
    globs: tuple[str, ...] = (),
) -> bool:
    return any(
        form in files
        or form.startswith(prefixes)
        or any(fnmatch.fnmatchcase(form, glob) for glob in globs)
        for form in _forms(path)
    )


def joey_merges(path: str) -> bool:
    """Must never 9c: the guard, hooks and CI are Joey's to merge."""
    return _matches(path, JOEY_FILES, JOEY_PREFIXES, JOEY_GLOBS)


@functools.cache
def hook_ask_files(hook: Path = PROTECT_PATHS) -> tuple[str, ...]:
    """The hook's `ASK_FILES`; a missing hook, or a missing or empty list,
    stops the script (exit 2), since no file would be asked about."""
    found = runpy.run_path(str(hook)).get("ASK_FILES")
    if not found:
        raise ToolError(f"no ASK_FILES in {hook.name}")
    return tuple(sorted(found))


def needs_joeys_ok(path: str) -> bool:
    """SPEC Boundaries, Ask Joey first: a file the hooks ask about."""
    return _matches(path, hook_ask_files())


def needs_seam(path: str) -> bool:
    """Done means 2: a reader or address rule needs seam 1's line."""
    return _matches(path, SEAM_FILES, globs=SEAM_GLOBS)


def needs_decisions(path: str) -> bool:
    """How we work: run output, the guard or config/ need a decisions entry."""
    return _matches(path, DECIDE_FILES, DECIDE_PREFIXES)


def adds_decisions(diff: str) -> bool:
    """True when the PR adds a non-blank line to docs/decisions.md."""
    return any(
        path == DECISIONS and text.strip() for path, _, text in added_lines(diff)
    )


def rewritten_tests(ref: str) -> list[str]:
    """Each file under tests/ whose lines on main the PR changes or deletes:
    anything but a new file or pure additions (a changed binary file counts,
    since numstat can't tell). Only test: commits touch tests/ (rule 1), and
    a test the PR itself added may change freely before it merges."""
    # -z: the raw path, never git's C-quoted `"tests/a\"b.py"`.
    diff = ("diff", "-z", "--no-renames", f"origin/main...{ref}")
    fields = git(*diff, "--name-status").split("\0")
    # "M\0path\0..." -> {path: A, M, D or T}; the trailing "" is dropped.
    status = dict(zip(fields[1::2], fields[0::2], strict=False))
    found = []
    for record in git(*diff, "--numstat").split("\0"):
        if not record:
            continue
        _, deleted, path = record.split("\t", 2)
        kind = status.get(path, "?")  # unknown: counted, fails closed
        if not _matches(path, prefixes=("tests/",)) or kind == "A":
            continue
        if kind != "M" or deleted != "0":
            found.append(path)
    return found


# Must never 8: a skip or xfail added to a test file hides it from the gate,
# so the PR says why in docs/decisions.md and the LLM reads it (decisions,
# 14 Dec 2026, safe side). Whole names only: `note_skip(` or `skipped` is
# not a marker; a comment or string naming one is (fails closed).
# The deselect markers are scripts/check.py's PYTEST_MARKERS: CI drops a test
# that carries one, as a skip would (a test keeps the two lists equal).
SKIP_MARKER = re.compile(
    r"\bmark\.(?:skip|skipif|xfail|live_claude|testsite|real_data)\b"
    r"|\b(?:skip|skipif|xfail|importorskip|skipTest|skipIf|skipUnless)\("
    r"|\b(?:expectedFailure|SkipTest|collect_ignore)|\bskip\.Exception\b"
)
TEST_PREFIXES = ("tests/",)
TEST_GLOBS = ("conftest.py", "*/conftest.py", "test_*.py", "*/test_*.py", "*_test.py")


def is_test_file(path: str) -> bool:
    return _matches(path, prefixes=TEST_PREFIXES, globs=TEST_GLOBS)


def marker_findings(ref: str, diff: str, decided: bool) -> list[str]:
    """Each skip or xfail marker an added line of a test file holds, commit
    by commit (one added and then removed still counts): FAIL outside a
    test: commit, FAIL in one when the PR adds no docs/decisions.md lines,
    else REVIEW. Then each one in the PR's whole `diff` that no such commit
    added: a merge commit's, FAIL."""
    findings = []
    seen = set()
    log = git(
        "log", "--reverse", "--no-merges", "--format=%H%x00%s", f"origin/main..{ref}"
    )
    for row in log.splitlines():
        sha, subject = row.split("\x00", 1)
        patch = git(
            *("diff-tree", "-p", "--root", "-U0", "--no-renames", "--no-color"),
            *("--no-commit-id", *real_data.DIFF_PREFIXES, sha),
        )
        for path, number, text in added_lines(patch):
            if not is_test_file(path) or not SKIP_MARKER.search(text):
                continue
            seen.add((path, text))
            where = f"{sha[:7]} {path}:{number}"
            if not subject.startswith("test:"):
                findings.append(
                    f"FAIL: skip or xfail marker added outside a test: commit: {where}"
                )
            elif not decided:
                findings.append(
                    "FAIL: skip or xfail marker added in a test: commit, but the PR"
                    f" adds no {DECISIONS} lines: {where}"
                )
            else:
                findings.append(
                    "REVIEW: skip or xfail marker added (its docs/decisions.md entry"
                    f" must say why): {where}"
                )
    findings += [
        f"FAIL: skip or xfail marker added in a merge commit: {path}:{number}"
        for path, number, text in added_lines(diff)
        if is_test_file(path) and SKIP_MARKER.search(text) and (path, text) not in seen
    ]
    return findings


def changed_paths(ref: str) -> list[str]:
    """The PR's changed paths, raw (-z), as git sorts them."""
    names = git("diff", "--name-only", "-z", "--no-renames", f"origin/main...{ref}")
    return [path for path in names.split("\0") if path]


def audit_findings(
    ref: str, paths: list[str], diff: str, body: str | None
) -> list[str]:
    """The rule audit's four FAILs, in its order, each naming the file;
    after rule 1, the ask-first files (decisions, 15 Dec 2026); after rule 2,
    the skip and xfail markers (decisions, 14 Dec 2026)."""
    findings = [
        f"FAIL: Joey merges this PR (guard, hooks or CI): {path}"
        for path in paths
        if joey_merges(path)
    ]
    findings += [
        f"FAIL: needs Joey's OK before the merge (ask-first file): {path}"
        for path in paths
        if needs_joeys_ok(path)
    ]
    decided = adds_decisions(diff)
    if not decided:
        findings += [
            "FAIL: the PR changes or deletes lines under tests/ that are on"
            f" main, but adds no {DECISIONS} lines: {path}"
            for path in rewritten_tests(ref)
        ]
    findings += marker_findings(ref, diff, decided)
    testing = sections(body).get("testing", "") if body is not None else ""
    if SEAM_LINE not in testing:
        findings += [
            "FAIL: readers or address rules changed, but Testing shows no"
            f" '{SEAM_LINE}' (uv run pytest tests/seam1 -s): {path}"
            for path in paths
            if needs_seam(path)
        ]
    if not decided:
        findings += [
            "FAIL: run output, guard or config changed, but the PR adds no"
            f" {DECISIONS} lines: {path}"
            for path in paths
            if needs_decisions(path)
        ]
    return findings


def read_body(args: argparse.Namespace) -> str | None:
    if args.body_file:
        return Path(args.body_file).read_text(encoding="utf-8")
    if args.pr:
        return _run(["gh", "pr", "view", str(args.pr), "--json", "body", "-q", ".body"])
    return None


# --- main ---------------------------------------------------------------------


def verify(ref: str, body: str | None) -> list[str]:
    numstat = git("diff", "--numstat", "--no-renames", f"origin/main...{ref}")
    _, lines = risk.parse_numstat(numstat)
    # The raw paths (-z): numstat's are C-quoted when git must escape a name.
    paths = changed_paths(ref)
    diff = git(
        "diff",
        "-U0",
        "--no-renames",
        "--no-color",
        *real_data.DIFF_PREFIXES,
        f"origin/main...{ref}",
    )
    findings = commit_findings(ref) + line_findings(diff)
    # Every commit on its own: a value added and then replaced is still in
    # the pushed history (decisions, 2 Dec 2026, process).
    findings += [
        f"FAIL: real client data in an added line: {line}"
        for line in real_data.branch_findings(ref, real_data.default_private())
    ]
    if body is None:
        findings.append("WARN: PR body not checked (give --pr or --body-file)")
    else:
        findings += body_findings(body, risk.assess(paths), paths)
        findings += task_findings(body, branch_subjects(ref), branch_todo(ref))
    findings += audit_findings(ref, paths, diff, body)
    return findings + file_findings(paths, lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="The mechanical checks of /verify-pr on a PR branch."
    )
    parser.add_argument("ref", nargs="?", default="HEAD", help="e.g. origin/<branch>")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--pr", type=int, help="read the PR body with gh")
    source.add_argument("--body-file", help="read the PR body from this file")
    args = parser.parse_args(argv)
    try:
        findings = verify(args.ref, read_body(args))
    except (ToolError, real_data.ToolError, OSError) as exc:
        print(f"verify_pr: {exc}")
        return 2
    for line in findings:
        print(line)
    fail = sum(line.startswith("FAIL:") for line in findings)
    warn = sum(line.startswith("WARN:") for line in findings)
    print(f"verify_pr: {fail} fail, {warn} warn")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
