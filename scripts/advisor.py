"""The advisor session's fixed workflows, as one command with short, fixed
output: `uv run scripts/advisor.py <subcommand>`.

The advisor only orchestrates; redoing these by hand (gh calls, the
mechanical half of /verify-pr, the alert watch, the tag commands) filled its
context. Every subcommand prints at most 40 plain lines (`verify`: 9,
plus one for each verify_pr FAIL after the first, so none hides).

- `state`: print `private/advisor/state.md` (bullets `- **Label:** text`).
  `state set "<Label>" "<text>"` replaces that bullet (and its indented
  continuation lines); a missing label is an error, `--add` appends a new one.
- `log "<text>"`: append `- <YYYY-MM-DD HH:MM AWST> text` to
  `private/advisor/log.md`.
- `startup`: first the detach steps (`DETACH`: the new advisor moves itself to
  top level; decisions, 15 Dec 2026, detach the new advisor), then the workflow
  map (`WORKFLOW`: which skill each build-loop step uses; decisions, 11 Dec
  2026, workflow gates), both outside the 40-line cap so nothing cuts them,
  then open PRs (number, head sha 12, title), open `po-agent-alert` issues
  counted by client and type, the state, the last 5 log lines.
- `alerts --since <ISO, or HH:MM [AWST] today>`: alert issues created since:
  number, client, type, state, time.
- `alerts-watch`: endless, for the advisor's Monitor. Seeds the issues seen
  (retrying until gh answers, so old issues are never reported as new), then
  every 60 s prints one line per new alert issue: Summit any type, B1 any type
  but `--quiet-types` (default MORE_PAGES).
- `verify <N> [--wait]`: the mechanical half of /verify-pr, read-only: PR open
  on main, its commits and files, `verify_pr.py`, `risk.py`, guard/hooks/CI
  files (Joey merges those), a `local check: REQUIRED` line when it touches
  `pyproject.toml`, `uv.lock`, `scripts/check.py` or `.github/workflows/` (CI
  alone can't vouch for those; /verify-pr step 5), the `check` job on the head
  commit (`--wait`: up to 25 min), mergeable. The last line is the pinned
  merge command or why not. It never merges.
- `tag-cmds [<sha>]` (default origin/main): if the commit is on origin/main
  and its main `check` job passed, Joey's three laptop lines that move the
  `production` tag (docs/macmini-setup.md, Moving the production tag). It
  never moves the tag.

The state files are git-ignored (`private/`) and live in the main checkout,
found through git's common dir, so every worktree shares them. A client is
`summit` when the issue title says so, else `b1`; a type is the word after
`ALERT ` on the body's first line. Nothing else of an issue body is printed.

Standard library, git and gh only; every call goes through one runner, so the
tests fake them all.
"""

import argparse
import fnmatch
import io
import json
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

AWST = timezone(timedelta(hours=8))
REPO = "PromptEngineeringAI01/po-agent"
SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
LAPTOP_REPO = r"C:\Users\JoeyWu\po-agent"

MAX_LINES = 40
# A session started from another nests under it and is archived with it. The
# script can't see the app's sessions, so it prints the steps, checks nothing.
DETACH = (
    "DO FIRST (not checked by this script): you are the new advisor. Call"
    ' mcp__ccd_session_mgmt__get_session "self"; if it has a parentSessionId and'
    ' detached is false, call mcp__ccd_session_mgmt__detach_session "self" now,'
    " before anything else; don't pin it.",
    "HANDING OVER: after start_session for the next advisor, call detach_session"
    " on its id in the same turn, then report to Joey.",
)
# docs/workflow.md's build loop, step -> skill, for a fresh advisor.
WORKFLOW = (
    "== workflow (docs/workflow.md; feat/fix only in a task worktree) ==",
    "plan: grilling -> /agent-skills:spec, /agent-skills:plan"
    " -> doubt-driven-development",
    "task: /start-task <N> (linked session, own worktree and branch)",
    "build: incremental-implementation + test-driven-development;"
    " diagnosing-bugs; /quick-check",
    "gate: uv run scripts/check.py; a run's behaviour: /verify-po-agent",
    "review: low none; medium code-review-and-quality sub-agent; high pr-reviewer",
    "merge: /verify-pr <n> in a sub-agent; a feat/fix PR names its Task",
    "release: Joey moves production; /verify-po-agent after-the-tag checklist",
)
WATCH_EVERY_S = 60
FAILS_TO_SAY = 5  # failed polls in a row before the watch says so (once)
CHECK_POLL_S = 30
CHECK_WAIT_S = 25 * 60
UNKNOWN_RETRIES = 3  # GitHub computes mergeable lazily
UNKNOWN_WAIT_S = 5

ALERT_LABEL = "po-agent-alert"
ALERT_FIELDS = "number,title,body,state,createdAt"
ALERT_WORD = re.compile(r"^ALERT ([A-Z][A-Z0-9_]{0,39})(?=\s|$)")
BULLET = re.compile(r"^- \*\*(.+?):\*\*")
COMMIT_TYPE = re.compile(r"^([a-z]+)(?:\([^)]*\))?!?:")

# Joey merges these PRs himself (CLAUDE.md Must never 9; verify-pr skill).
JOEY_FILES = ("src/po_agent/mysys/guard.py", "scripts/guard_check.py")
JOEY_PREFIXES = (".claude/hooks/", ".github/workflows/")
JOEY_GLOBS = (".claude/settings*.json",)

# CI alone can't vouch for these: /verify-pr step 5 runs the check locally.
LOCAL_CHECK_FILES = ("pyproject.toml", "uv.lock", "scripts/check.py")
LOCAL_CHECK_PREFIXES = (".github/workflows/",)

PENDING = {"none yet", "queued", "in_progress", "waiting", "pending", "requested"}

Runner = Callable[[Sequence[str]], tuple[int, str]]


def run_cmd(cmd: Sequence[str]) -> tuple[int, str]:
    """Run a command in the repo; its exit code and stdout (plus stderr on
    failure). A command that can't start or hangs counts as failed."""
    try:
        result = subprocess.run(
            list(cmd),
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)
    out = result.stdout
    if result.returncode != 0:
        out += result.stderr
    return result.returncode, out


def emit(lines: Sequence[str], cap: int = MAX_LINES) -> None:
    if len(lines) > cap:
        lines = [*lines[: cap - 1], f"... (+{len(lines) - cap + 1} lines)"]
    for line in lines:
        print(line, flush=True)


def awst(moment: datetime) -> str:
    return f"{moment.astimezone(AWST):%Y-%m-%d %H:%M} AWST"


def one_line(text: str) -> str:
    return " ".join(text.replace("\r", " ").split("\n")).strip()


def gh_json(runner: Runner, cmd: Sequence[str]) -> Any:
    """gh's JSON output, or None when gh fails or prints no JSON."""
    code, out = runner(cmd)
    if code != 0:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


# --- state and log ---


def bullet_label(line: str) -> str | None:
    match = BULLET.match(line)
    return match.group(1) if match else None


def set_bullet(text: str, label: str, value: str, *, add: bool = False) -> str:
    """The state text with `label`'s bullet replaced (LookupError if missing),
    or with a new bullet appended (`add`; ValueError if it exists)."""
    new = f"- **{label}:** {one_line(value)}".rstrip()
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if bullet_label(line) == label]
    if add:
        if starts:
            raise ValueError(label)
        lines.append(new)
    else:
        if not starts:
            raise LookupError(label)
        first = starts[0]
        end = first + 1
        while end < len(lines) and lines[end][:1] in (" ", "\t") and lines[end].strip():
            end += 1
        lines[first:end] = [new]
    return "\n".join(lines) + "\n"


def log_line(now: datetime, text: str) -> str:
    return f"- {awst(now)} {one_line(text)}"


def read_lines(path: Path) -> list[str] | None:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None


def cmd_state(state_dir: Path, args: argparse.Namespace) -> int:
    path = state_dir / "state.md"
    if args.state_cmd != "set":
        lines = read_lines(path)
        if lines is None:
            print(f"state: {path} not found")
            return 1
        emit(lines)
        return 0
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if not args.add:
            print(f"state: {path} not found")
            return 1
        text = ""
    try:
        new = set_bullet(text, args.label, args.text, add=args.add)
    except LookupError:
        print(f'state: no bullet "{args.label}" (use --add)')
        return 1
    except ValueError:
        print(f'state: bullet "{args.label}" exists (drop --add)')
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new, encoding="utf-8")
    print(f"state: {'added' if args.add else 'set'} {args.label}")
    return 0


def cmd_log(state_dir: Path, now: datetime, text: str) -> int:
    path = state_dir / "log.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        old = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        old = ""
    if old and not old.endswith("\n"):
        old += "\n"
    path.write_text(old + log_line(now, text) + "\n", encoding="utf-8")
    print("log: added")
    return 0


# --- alerts ---


def alert_type(issue: dict[str, Any]) -> str:
    """The word after `ALERT ` on the body's first line; the heartbeat
    check's own issue is HEARTBEAT_MISSED; anything else OTHER."""
    if "heartbeat missed" in str(issue.get("title") or "").lower():
        return "HEARTBEAT_MISSED"
    body = str(issue.get("body") or "")
    first = next((line.strip() for line in body.splitlines() if line.strip()), "")
    match = ALERT_WORD.match(first)
    return match.group(1) if match else "OTHER"


def alert_client(issue: dict[str, Any]) -> str:
    return "summit" if "summit" in str(issue.get("title") or "").lower() else "b1"


def created(issue: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(str(issue["createdAt"]).replace("Z", "+00:00"))


def list_alerts(runner: Runner, state: str, limit: int) -> list[dict[str, Any]] | None:
    issues = gh_json(
        runner,
        [
            "gh", "issue", "list", "--repo", REPO, "--label", ALERT_LABEL,
            "--state", state, "--limit", str(limit), "--json", ALERT_FIELDS,
        ],
    )  # fmt: skip
    return issues if isinstance(issues, list) else None


def parse_since(text: str, now: datetime) -> datetime:
    """`HH:MM` (today, AWST) or an ISO time (AWST when it has no zone); an
    `AWST` suffix is allowed. ValueError otherwise."""
    value = text.strip()
    if value.upper().endswith("AWST"):
        value = value[:-4].strip()
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", value)
    if match:
        return now.astimezone(AWST).replace(
            hour=int(match.group(1)),
            minute=int(match.group(2)),
            second=0,
            microsecond=0,
        )
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=AWST)


def cmd_alerts(runner: Runner, now: datetime, since_text: str) -> int:
    try:
        since = parse_since(since_text, now)
    except ValueError:
        print(f"alerts: bad --since {since_text!r} (ISO time or HH:MM AWST)")
        return 2
    issues = list_alerts(runner, "all", 100)
    if issues is None:
        print("alerts: gh failed")
        return 2
    recent = sorted(
        (i for i in issues if created(i) >= since), key=created, reverse=True
    )
    if not recent:
        print(f"alerts: none since {awst(since)}")
        return 0
    emit(
        [
            f"#{i['number']} {alert_client(i)} {alert_type(i)} "
            f"{str(i.get('state', '')).lower()} {awst(created(i))}"
            for i in recent
        ]
    )
    return 0


def watch(
    runner: Runner,
    sleep: Callable[[float], None],
    quiet: set[str],
    max_polls: int | None = None,
) -> int:
    fails = 0

    def failed() -> None:
        nonlocal fails
        fails += 1
        if fails == FAILS_TO_SAY:
            print(f"alerts-watch: gh failing for {FAILS_TO_SAY} polls", flush=True)

    seed = list_alerts(runner, "all", 50)
    while seed is None:  # never treat old issues as new (7 Dec: #282 again)
        failed()
        sleep(WATCH_EVERY_S)
        seed = list_alerts(runner, "all", 50)
    fails = 0
    seen = {i["number"] for i in seed}
    print(
        f"alerts-watch: seeded {len(seen)} issues; "
        f"quiet b1 types: {', '.join(sorted(quiet)) or 'none'}",
        flush=True,
    )
    polls = 0
    while max_polls is None or polls < max_polls:
        sleep(WATCH_EVERY_S)
        polls += 1
        issues = list_alerts(runner, "all", 50)
        if issues is None:
            failed()
            continue
        fails = 0
        for i in sorted(issues, key=lambda i: int(i["number"])):
            if i["number"] in seen:
                continue
            seen.add(i["number"])
            client, kind = alert_client(i), alert_type(i)
            if client == "b1" and kind in quiet:
                continue
            print(
                f"ALERT #{i['number']} {client} {kind} {awst(created(i))}", flush=True
            )
    return 0


# --- startup ---


def cmd_startup(runner: Runner, state_dir: Path) -> int:
    emit(DETACH)
    emit(WORKFLOW)
    lines: list[str] = []
    prs = gh_json(
        runner,
        [
            "gh", "pr", "list", "--repo", REPO, "--state", "open", "--limit", "30",
            "--json", "number,headRefOid,title",
        ],
    )  # fmt: skip
    if not isinstance(prs, list):
        lines.append("open PRs: gh failed")
    else:
        lines.append(f"open PRs: {len(prs) or 'none'}")
        lines += [
            f"#{p['number']} {str(p['headRefOid'])[:12]} {str(p['title'])[:70]}"
            for p in prs
        ]
    alerts = list_alerts(runner, "open", 100)
    if alerts is None:
        lines.append("open alerts: gh failed")
    elif not alerts:
        lines.append("open alerts: none")
    else:
        counts = Counter((alert_client(i), alert_type(i)) for i in alerts)
        parts = ", ".join(f"{c} {k} {n}" for (c, k), n in sorted(counts.items()))
        lines.append(f"open alerts: {len(alerts)} ({parts})")
    state = read_lines(state_dir / "state.md")
    lines.append("== state ==")
    lines += state if state is not None else ["(no state.md)"]
    log = [line for line in read_lines(state_dir / "log.md") or [] if line.strip()]
    lines.append("== log (last 5) ==")
    lines += log[-5:] or ["(no log)"]
    emit(lines)
    return 0


# --- verify and tag-cmds ---


def joey_only(paths: Iterable[str]) -> list[str]:
    """The changed paths that make a PR Joey's to merge: the guard, the hooks
    and settings, CI."""
    return [
        p
        for p in paths
        if p in JOEY_FILES
        or p.startswith(JOEY_PREFIXES)
        or any(fnmatch.fnmatchcase(p, g) for g in JOEY_GLOBS)
    ]


def local_check_only(paths: Iterable[str]) -> list[str]:
    """The changed paths that need a local check besides CI: the check
    script, CI and the dependencies."""
    return [
        p for p in paths if p in LOCAL_CHECK_FILES or p.startswith(LOCAL_CHECK_PREFIXES)
    ]


def merge_line(number: int, sha: str) -> str:
    return f"gh pr merge {number} --merge --match-head-commit {sha}"


def check_job(runner: Runner, sha: str, event: str) -> str:
    """The `check` job of check.yml's newest `event` run on exactly `sha`:
    its conclusion once completed, else its status; `none yet` without one."""
    found = gh_json(
        runner,
        [
            "gh", "run", "list", "--repo", REPO, "--workflow", "check.yml",
            "--commit", sha, "--limit", "20",
            "--json", "databaseId,event,status,conclusion,headSha,createdAt",
        ],
    )  # fmt: skip
    if not isinstance(found, list):
        return "unknown (gh failed)"
    ours = [r for r in found if r.get("event") == event and r.get("headSha") == sha]
    if not ours:
        return "none yet"
    newest = max(ours, key=lambda r: str(r.get("createdAt", "")))
    view = gh_json(
        runner,
        [
            "gh",
            "run",
            "view",
            str(newest["databaseId"]),
            "--repo",
            REPO,
            "--json",
            "jobs",
        ],
    )
    if not isinstance(view, dict):
        return "unknown (gh failed)"
    job = next((j for j in view.get("jobs", []) if j.get("name") == "check"), None)
    if job is None:
        return str(newest.get("status") or "none yet")
    if job.get("status") != "completed":
        return str(job.get("status") or "queued")
    return str(job.get("conclusion") or "unknown")


def commits_line(log: str) -> str:
    groups: list[tuple[str, str, int]] = []
    for line in log.splitlines():
        if line.startswith(">"):
            short, _, subject = line[1:].partition(" ")
            match = COMMIT_TYPE.match(subject)
            groups.append((short, match.group(1) if match else "?", 0))
        elif line.strip() and groups:
            short, kind, files = groups[-1]
            groups[-1] = (short, kind, files + 1)
    parts = ", ".join(f"{s} {k} {n}f" for s, k, n in groups)
    return f"commits: {len(groups)} ({parts})"[:200]


def verify_pr_lines(out: str) -> list[str]:
    """verify_pr's last line with the first FAIL, then every other FAIL, whole:
    an ask-first FAIL stays until Joey's OK and must not hide another
    (decisions, 15 Dec 2026)."""
    rows = [line.strip() for line in out.splitlines() if line.strip()]
    if not rows:
        return ["verify_pr: no output"]
    fails = [r for r in rows if r.startswith("FAIL")]
    if not fails:
        return [rows[-1][:200]]
    return [f"{rows[-1]} | {fails[0]}", *fails[1:]]


def risk_line(out: str) -> str:
    fields = dict(line.split(": ", 1) for line in out.splitlines() if ": " in line)
    level = fields.get("risk", "unknown")
    why = fields.get("why", "?")
    warn = "; over 400 lines" if "warning" in fields else ""
    return f"risk: {level} ({why}){warn}"[:200]


def pr_view(runner: Runner, number: int) -> dict[str, Any] | None:
    view = gh_json(
        runner,
        [
            "gh", "pr", "view", str(number), "--repo", REPO, "--json",
            "number,title,state,baseRefName,headRefName,headRefOid,mergeable",
        ],
    )  # fmt: skip
    return view if isinstance(view, dict) else None


def cmd_verify(
    runner: Runner, sleep: Callable[[float], None], number: int, wait: bool
) -> int:
    lines: list[str] = []

    def finish(reason: str) -> int:
        lines.append(f"not mergeable: {reason}")
        emit(lines, cap=len(lines))
        return 1

    if runner(["git", "fetch", "-q", "origin"])[0] != 0:
        return finish("git fetch failed")
    view = pr_view(runner, number)
    if view is None:
        return finish(f"gh pr view {number} failed")
    sha = str(view["headRefOid"])
    lines.append(
        f"PR #{number} {view['state']} base {view['baseRefName']} "
        f"head {sha[:12]}: {str(view['title'])[:60]}"
    )
    if view["state"] != "OPEN":
        return finish(f"PR is {view['state']}")
    if view["baseRefName"] != "main":
        return finish(f"base is {view['baseRefName']}, not main")

    code, log = runner(
        [
            "git",
            "log",
            "--reverse",
            "--format=>%h %s",
            "--name-only",
            f"origin/main..{sha}",
        ]
    )
    lines.append(commits_line(log) if code == 0 else "commits: git log failed")

    vcode, vout = runner(
        [sys.executable, str(SCRIPTS / "verify_pr.py"), sha, "--pr", str(number)]
    )
    lines += verify_pr_lines(vout)

    rcode, rout = runner([sys.executable, str(SCRIPTS / "risk.py"), sha])
    lines.append(risk_line(rout) if rcode == 0 else "risk: unknown (risk.py failed)")

    dcode, diff = runner(
        ["git", "diff", "--name-only", "--no-renames", f"origin/main...{sha}"]
    )
    paths = [p for p in diff.splitlines() if p.strip()] if dcode == 0 else []
    joey = joey_only(paths)
    if dcode != 0:
        lines.append("files: git diff failed")
    elif joey:
        named = ", ".join(joey)
        lines.append(
            f"files: {len(paths)} changed; JOEY MERGES (guard/hooks/CI): {named}"[:200]
        )
    else:
        lines.append(f"files: {len(paths)} changed; Joey merges: no")
    local = local_check_only(paths)
    if local:
        named = ", ".join(local)
        lines.append(f"local check: REQUIRED ({named}); CI alone is not enough"[:200])

    status = check_job(runner, sha, "pull_request")
    waited = 0
    while wait and status in PENDING and waited < CHECK_WAIT_S:
        sleep(CHECK_POLL_S)
        waited += CHECK_POLL_S
        status = check_job(runner, sha, "pull_request")
    lines.append(f"check: {status} on {sha[:12]}")

    latest = pr_view(runner, number) or view
    tries = 0
    while latest.get("mergeable") == "UNKNOWN" and tries < UNKNOWN_RETRIES:
        sleep(UNKNOWN_WAIT_S)
        tries += 1
        latest = pr_view(runner, number) or latest
    mergeable = str(latest.get("mergeable"))
    lines.append(f"mergeable: {mergeable}")

    if latest.get("headRefOid") != sha:
        return finish(
            f"head moved to {str(latest.get('headRefOid'))[:12]}, verify again"
        )
    if vcode != 0:
        return finish(
            "verify_pr.py failed" if vcode == 1 else f"verify_pr.py exit {vcode}"
        )
    if dcode != 0:
        return finish("git diff failed")
    if status != "success":
        late = " after 25 min" if wait and status in PENDING else ""
        return finish(f"check job not passed on head ({status}{late})")
    if mergeable != "MERGEABLE":
        return finish(f"mergeable is {mergeable}")
    if joey:
        lines.append("not mergeable here: touches guard/hooks/CI, Joey merges")
        emit(lines, cap=len(lines))
        return 1
    lines.append(merge_line(number, sha))
    emit(lines, cap=len(lines))
    return 0


def cmd_tag(runner: Runner, ref: str | None) -> int:
    def refuse(reason: str) -> int:
        print(f"tag-cmds: refused: {reason}")
        return 1

    if runner(["git", "fetch", "-q", "origin"])[0] != 0:
        return refuse("git fetch failed")
    ref = ref or "origin/main"
    code, out = runner(["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
    sha = out.strip()
    if code != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        return refuse(f"unknown commit {ref}")
    code, _ = runner(["git", "merge-base", "--is-ancestor", sha, "origin/main"])
    if code == 1:
        return refuse(f"{sha[:12]} is not on origin/main")
    if code != 0:
        return refuse("git merge-base failed")
    status = check_job(runner, sha, "push")
    if status != "success":
        return refuse(f"main check on {sha[:12]} is {status}")
    emit(
        [
            f"tag: {sha[:12]} is on origin/main and its main check passed",
            f"git -C {LAPTOP_REPO} fetch --force --tags origin",
            f"git -C {LAPTOP_REPO} tag -f production {sha}",
            f"git -C {LAPTOP_REPO} push --force origin refs/tags/production",
        ]
    )
    return 0


# --- entry ---


def default_state_dir(runner: Runner) -> Path:
    """private/advisor in the main checkout (a worktree finds it through
    git's common dir), else in this checkout."""
    code, out = runner(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]
    )
    if code == 0 and out.strip():
        return Path(out.strip()).parent / "private" / "advisor"
    return ROOT / "private" / "advisor"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="The advisor's fixed workflows.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    state = sub.add_parser("state", help="print state.md; `state set` changes a bullet")
    state_sub = state.add_subparsers(dest="state_cmd")
    set_p = state_sub.add_parser("set", help="replace a bullet (--add: append one)")
    set_p.add_argument("label")
    set_p.add_argument("text")
    set_p.add_argument("--add", action="store_true", help="append a new bullet")
    log = sub.add_parser("log", help="append a dated line to log.md")
    log.add_argument("text")
    sub.add_parser("startup", help="open PRs and alerts, state, last 5 log lines")
    alerts = sub.add_parser("alerts", help="alert issues created since a time")
    alerts.add_argument("--since", required=True, help="ISO time or HH:MM [AWST]")
    watch_p = sub.add_parser("alerts-watch", help="endless: one line per new alert")
    watch_p.add_argument(
        "--quiet-types",
        default="MORE_PAGES",
        help="comma-separated B1 types not reported (default MORE_PAGES; '' for none)",
    )
    verify = sub.add_parser(
        "verify", help="mechanical half of /verify-pr; never merges"
    )
    verify.add_argument("number", type=int)
    verify.add_argument(
        "--wait", action="store_true", help="wait up to 25 min for check"
    )
    tag = sub.add_parser("tag-cmds", help="Joey's production tag lines")
    tag.add_argument("sha", nargs="?", help="commit (default origin/main)")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Runner = run_cmd,
    state_dir: Path | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
    max_polls: int | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd in ("state", "log", "startup") and state_dir is None:
        state_dir = default_state_dir(runner)
    if args.cmd == "state":
        assert state_dir is not None
        return cmd_state(state_dir, args)
    if args.cmd == "log":
        assert state_dir is not None
        return cmd_log(state_dir, now(), args.text)
    if args.cmd == "startup":
        assert state_dir is not None
        return cmd_startup(runner, state_dir)
    if args.cmd == "alerts":
        return cmd_alerts(runner, now(), args.since)
    if args.cmd == "alerts-watch":
        quiet = {t.strip() for t in args.quiet_types.split(",") if t.strip()}
        return watch(runner, sleep, quiet, max_polls)
    if args.cmd == "verify":
        return cmd_verify(runner, sleep, args.number, args.wait)
    return cmd_tag(runner, args.sha)


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
