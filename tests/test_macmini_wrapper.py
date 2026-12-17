"""Tests for the Mac Mini wrapper `scripts/macmini-run.sh` and its launchd
plist (plan task 1.9; `docs/macmini-setup.md` section 8), its release
pinning (plan task 7.4): it runs the `production` tag, with `enabled` read
from `origin/main`, and the live profile (G.3): the site is a required
argument, `enabled` comes from that site's config, and alert issues carry
no Note ID (audit N4). Nothing here runs the agent: `uv` is a stub.

The wrapper runs under bash (CI on Linux, Git Bash on Windows) with stub
`git`, `uv` and `gh` first on its PATH via MACMINI_RUN_PATH_PREFIX. The stub
`uv` runs a fake agent script for `uv run po-agent ...`. The wrapper is
copied into a temp folder first, so even if a stub were missed, the real
`git`, `uv` and `gh` would run outside any repo and fail.
"""

import itertools
import os
import plistlib
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WRAPPER = ROOT / "scripts" / "macmini-run.sh"
PLIST = ROOT / "scripts" / "au.com.prompteng.po-agent.plist"
BASH = shutil.which("bash")

RUN_ID = "20261105T000700Z-3fa2"
TAG_SHA = "0123456789abcdef0123456789abcdef01234567"
REAL_CONFIG = (ROOT / "config" / "test.toml").read_text()
SUMMIT_CONFIG = (ROOT / "config" / "clients" / "summit.toml").read_text()
SUMMIT_PLIST = ROOT / "scripts" / "au.com.prompteng.po-agent.summit.plist"
VARIATION_CONFIG = (ROOT / "config" / "clients" / "summit_variation.toml").read_text()
VARIATION_PLIST = ROOT / "scripts" / "au.com.prompteng.po-agent.summit_variation.plist"


def live_config() -> str:
    return (ROOT / "config" / "live.toml").read_text()


INFO = "INFO  config loaded"
NOTE = 'NOTE  {"note_id": "1001", "outcome": "skipped", "reason": "NOT_B1"}'
# ALERT lines as the agent prints them: the Note ID is a JSON key and, from
# str(error), part of the detail too (core/errors.py).
ALERT_1 = (
    'ALERT UNEXPECTED_SCREEN {"note_id": "1002", "step": null, '
    '"detail": "Note window did not open (note_id=1002)"}'
)
ALERT_2 = (
    'ALERT GUARD_REFUSAL {"note_id": "1003", "step": "W2", "detail": '
    '"guard refused the action (action=submit_task, step=W2, note_id=1003, '
    'reason=target_ambiguous)"}'
)
ALERT_3 = 'ALERT CONFIG {"note_id": null, "step": null, "detail": "secret not set"}'
# Anything still naming a Note ID after the strip keeps only its kind.
ALERT_ODD = 'ALERT PARTIAL_WRITE {"step": "W3", "detail": "NOTE_ID=1004"}'
STDERR_TEXT = "stderr text that must not be kept"


def summary(exit_code: int) -> str:
    return f'RUN_SUMMARY {{"run_id": "{RUN_ID}", "exit_code": {exit_code}}}'


# `git show` prints STUB_MAIN_CONFIG if set, else main.toml (the real
# config/test.toml): config on origin/main. `git rev-parse` prints TAG_SHA,
# the production tag's commit, unless STUB_TAG_MISSING is set.
STUB_GIT = """#!/bin/bash
echo "git $*" >> "$STUB_DIR/calls"
case "$1" in
  fetch) exit "${STUB_FETCH_EXIT:-0}" ;;
  rev-parse)
    [ -z "${STUB_TAG_MISSING:-}" ] || exit 1
    echo "$STUB_TAG_SHA" ;;
  show)
    [ "${STUB_SHOW_EXIT:-0}" = 0 ] || exit "$STUB_SHOW_EXIT"
    if [ "$2" = origin/main:config/clients/summit.toml ]; then
      if [ -n "${STUB_CLIENT_CONFIG+set}" ]; then
        printf '%s\\n' "$STUB_CLIENT_CONFIG"
      else
        cat "$STUB_DIR/client.toml"
      fi
    elif [ "$2" = origin/main:config/clients/summit_variation.toml ]; then
      if [ -n "${STUB_VARIATION_CONFIG+set}" ]; then
        printf '%s\\n' "$STUB_VARIATION_CONFIG"
      else
        cat "$STUB_DIR/variation.toml"
      fi
    elif [ -n "${STUB_MAIN_CONFIG+set}" ]; then
      printf '%s\\n' "$STUB_MAIN_CONFIG"
    else
      cat "$STUB_DIR/main.toml"
    fi ;;
  checkout) exit "${STUB_CHECKOUT_EXIT:-0}" ;;
esac
exit 0
"""
STUB_UV = """#!/bin/bash
echo "uv $*" >> "$STUB_DIR/calls"
echo "uv $1 $2: ${PLAYWRIGHT_BROWSERS_PATH-unset}" >> "$STUB_DIR/uv.browsers"
if [ "$1" = run ] && [ "$2" = po-agent ]; then
  exec bash "$STUB_DIR/agent.sh"
fi
if [ "$1" = sync ]; then exit "${STUB_SYNC_EXIT:-0}"; fi
if [ "$1" = run ] && [ "$2" = playwright ]; then exit "${STUB_PLAYWRIGHT_EXIT:-0}"; fi
exit 0
"""
# Playwright starts Chromium detached (its own process group), so the group
# kill can't reach it; the wrapper also kills this user's Playwright browsers.
STUB_PKILL = """#!/bin/bash
echo "pkill $*" >> "$STUB_DIR/pkill.calls"
exit 1
"""
# Each `gh <a> <b> ...` call's arguments go to gh.<a>-<b>.args. The heartbeat
# ping (`issue list`, then `issue edit`) fails with STUB_PING_EXIT; `issue
# list` prints STUB_HEARTBEAT_ISSUE (default 7), the open heartbeat issue.
# STUB_GH_HANG makes every call hang (exec, so the kill reaches the sleep).
STUB_GH = """#!/bin/bash
echo "gh $1 $2" >> "$STUB_DIR/calls"
printf '%s\\0' "$@" > "$STUB_DIR/gh.$1-$2.args"
if [ -n "${STUB_GH_HANG:-}" ]; then exec sleep 300; fi
if [ "$2" = list ] || [ "$2" = edit ]; then
  [ "${STUB_PING_EXIT:-0}" = 0 ] || exit "$STUB_PING_EXIT"
fi
if [ "$2" = list ]; then printf '%s\\n' "${STUB_HEARTBEAT_ISSUE-7}"; fi
exit 0
"""
PING_CALLS = ["gh issue list", "gh issue edit"]
# The Healthchecks.io ping (decisions, 19 Nov 2026). They log to their own
# files, not `calls`. `security` prints STUB_KEYCHAIN_URL for the one item the
# wrapper reads, else fails as macOS does for a missing item (exit 44). `curl`
# keeps its arguments and its stdin (the wrapper passes the URL as curl
# config on stdin) and fails with STUB_CURL_EXIT, saying the URL on stderr as
# the real curl can.
STUB_SECURITY = """#!/bin/bash
printf '%s\\0' "$@" >> "$STUB_DIR/security.args"
if [ -n "${STUB_KEYCHAIN_URL:-}" ] && [ "$*" = \\
  "find-generic-password -s po-agent -a healthchecks_ping_url -w" ]; then
  printf '%s\\n' "$STUB_KEYCHAIN_URL"
  exit 0
fi
if [ -n "${STUB_KEYCHAIN_URL_SUMMIT:-}" ] && [ "$*" = \\
  "find-generic-password -s po-agent -a healthchecks_ping_url_summit -w" ]; then
  printf '%s\\n' "$STUB_KEYCHAIN_URL_SUMMIT"
  exit 0
fi
if [ -n "${STUB_KEYCHAIN_URL_SUMMIT_VARIATION:-}" ] && [ "$*" = \\
  "find-generic-password -s po-agent -a healthchecks_ping_url_summit_variation \\
-w" ]; then
  printf '%s\\n' "$STUB_KEYCHAIN_URL_SUMMIT_VARIATION"
  exit 0
fi
echo "security: SecKeychainSearchCopyNext: The specified item could not be found." >&2
exit 44
"""
STUB_CURL = """#!/bin/bash
printf '%s\\0' "$@" > "$STUB_DIR/curl.args"
cat > "$STUB_DIR/curl.stdin"
echo ping >> "$STUB_DIR/curl.calls"
if [ "${STUB_CURL_EXIT:-0}" != 0 ]; then
  echo "curl: (22) error 404 for $(cat "$STUB_DIR/curl.stdin")" >&2
  exit "$STUB_CURL_EXIT"
fi
echo OK
"""
HC_URL = "https://hc-ping.example/00000000-fake-uuid-not-a-real-check"
FETCH_CALLS = [
    "git fetch --force --prune --prune-tags origin",
    "git show origin/main:config/test.toml",
    "git rev-parse --verify --quiet refs/tags/production^{commit}",
]
SETUP_CALLS = [
    *FETCH_CALLS,
    f"git checkout --quiet --detach {TAG_SHA}",
    "uv sync --locked",
    "uv run playwright install chromium",
]
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def posix(path: Path) -> str:
    """The path as bash sees it (Git Bash on Windows wants /c/...)."""
    if os.name != "nt":
        return str(path)
    return subprocess.run(
        [BASH, "-c", 'cygpath -u "$1"', "_", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def alive(pid: str) -> bool:
    """Whether a process (by bash's pid) still exists."""
    result = subprocess.run([BASH, "-c", f"kill -0 {pid} 2>/dev/null"])
    return result.returncode == 0


class Box:
    """A temp copy of the wrapper with stub commands and a fake HOME."""

    def __init__(self, tmp: Path):
        self.repo = tmp / "repo"
        (self.repo / "scripts").mkdir(parents=True)
        shutil.copy(WRAPPER, self.repo / "scripts" / "macmini-run.sh")
        self.stubs = tmp / "stubs"
        self.stubs.mkdir()
        for name, body in (
            ("git", STUB_GIT),
            ("uv", STUB_UV),
            ("gh", STUB_GH),
            ("pkill", STUB_PKILL),
            ("security", STUB_SECURITY),
            ("curl", STUB_CURL),
        ):
            stub = self.stubs / name
            stub.write_text(body, newline="\n")
            stub.chmod(0o755)
        (self.stubs / "main.toml").write_text(REAL_CONFIG, newline="\n")
        # config/clients/summit.toml on origin/main: the committed file.
        (self.stubs / "client.toml").write_text(SUMMIT_CONFIG, newline="\n")
        (self.stubs / "variation.toml").write_text(VARIATION_CONFIG, newline="\n")
        # The checkout's own config (an old tag's) still says enabled = true.
        (self.repo / "config").mkdir()
        (self.repo / "config" / "test.toml").write_text(REAL_CONFIG, newline="\n")
        self.home = tmp / "home"
        self.home.mkdir()
        environ = dict(os.environ)
        environ.pop("PO_AGENT_HEALTHCHECKS_PING_URL", None)
        environ.pop("PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT", None)
        environ.pop("PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT_VARIATION", None)
        environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
        self.env = {
            **environ,
            "MACMINI_RUN_PATH_PREFIX": posix(self.stubs),
            "STUB_DIR": posix(self.stubs),
            "STUB_TAG_SHA": TAG_SHA,
            "HOME": posix(self.home),
        }

    def agent(self, lines: list[str], exit_code: int) -> None:
        printed = "".join(f"echo '{line}'\n" for line in lines)
        self.agent_script(f"{printed}echo '{STDERR_TEXT}' >&2\nexit {exit_code}\n")

    def agent_script(self, body: str) -> None:
        (self.stubs / "agent.sh").write_text("#!/bin/bash\n" + body, newline="\n")

    def run(self, *args: str, timeout: float = 60, **env: str):
        script = posix(self.repo / "scripts" / "macmini-run.sh")
        return subprocess.run(
            [BASH, script, *args],
            env={**self.env, **env},
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def calls(self) -> list[str]:
        path = self.stubs / "calls"
        return path.read_text().splitlines() if path.exists() else []

    def gh_args(self, call: str = "issue-create") -> list[str] | None:
        path = self.stubs / f"gh.{call}.args"
        if not path.exists():
            return None
        return path.read_bytes().decode().split("\0")[:-1]

    def runs_log(self) -> str:
        path = self.home / "Library" / "Logs" / "po-agent" / "runs.log"
        return path.read_text() if path.exists() else ""


def issue(args: list[str]) -> tuple[str, str]:
    """(title, body) of a `gh issue create --label po-agent-alert` call."""
    assert args[:2] == ["issue", "create"]
    assert args[args.index("--label") + 1] == "po-agent-alert"
    return args[args.index("--title") + 1], args[args.index("--body") + 1]


pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


@pytest.fixture
def box(tmp_path) -> Box:
    return Box(tmp_path)


def test_an_address_that_differs_is_logged_and_opens_no_issue(box):
    # B1, decisions, 17 Dec 2026: a line for a person in runs.log, no alert.
    line = (
        "INFO  booked with another lot or street number than MySys: "
        '{"note_id": "1002", "fields": ["lot"]}'
    )
    box.agent([INFO, line, NOTE, summary(0)], 0)

    result = box.run("run", "test")

    assert result.returncode == 0
    assert box.gh_args() is None
    assert line in box.runs_log()


def test_clean_run_logs_stdout_and_opens_no_issue(box):
    box.agent([INFO, NOTE, summary(0)], 0)

    result = box.run("run", "test")

    assert result.returncode == 0
    assert box.gh_args() is None
    assert box.calls() == [
        *SETUP_CALLS,
        "uv run po-agent run --site test",
        *PING_CALLS,
    ]
    log = box.runs_log()
    assert all(line in log for line in (INFO, NOTE, summary(0)))
    assert f"wrapper: running production {TAG_SHA[:12]}" in log.splitlines()
    assert STDERR_TEXT not in log
    assert log.splitlines()[0] not in (INFO, NOTE, summary(0))  # timestamp line


@pytest.mark.parametrize(
    ("mode", "agent_call"),
    (
        ("spike", "uv run po-agent spike --site test"),
        ("decide-only", "uv run po-agent run --decide-only --site test"),
    ),
)
def test_modes_map_to_the_cli(box, mode, agent_call):
    box.agent([summary(0)], 0)

    result = box.run(mode, "test")

    assert result.returncode == 0
    assert box.calls()[-3:] == [agent_call, *PING_CALLS]


@pytest.mark.parametrize(
    "args",
    (
        ("run",),  # the site is required: no default (decisions, 10 Nov 2026)
        ("run", "staging"),
        ("run", "LIVE"),
        ("run", ""),
        ("run", "test", "summit", "extra"),
        ("demo", "test"),
        ("demo", "live"),
        ("demo", "live", "summit"),
        ("",),
        (),
        ("run", "--detailed-log"),
    ),
)
def test_other_arguments_run_nothing(box, args):
    box.agent([summary(0)], 0)

    result = box.run(*args)

    assert result.returncode == 2
    assert box.calls() == []


# A third argument names the client (task 9.15): only `summit` is one. Any
# other refuses and alerts (plan 9.15 acceptance), with nothing fetched or
# run and no client's ping (it is no client's scheduled run).
@pytest.mark.parametrize(
    "args",
    (
        ("run", "live", "summit2"),
        ("run", "live", "Summit"),
        ("spike", "live", ""),
        ("run", "test", "extra"),
        ("run", "test", "--detailed-log"),
    ),
)
def test_unknown_client_refuses_and_alerts(box, args):
    box.agent([summary(0)], 0)

    result = box.run(*args, PO_AGENT_HEALTHCHECKS_PING_URL=HC_URL)

    assert result.returncode == 2
    assert box.calls() == ["gh issue create"]
    title, body = issue(box.gh_args())
    assert title == "po-agent alert no run_id"
    line = "wrapper: unknown client, agent not run"
    assert body.splitlines() == [line, "exit code: 2"]
    assert line in box.runs_log().splitlines()
    assert hc_pings(box) == 0


def test_alert_run_opens_an_issue_with_only_the_alert_lines(box):
    box.agent([INFO, ALERT_1, NOTE, ALERT_2, ALERT_3, ALERT_ODD, summary(1)], 1)

    result = box.run("run", "test")

    assert result.returncode == 1
    title, body = issue(box.gh_args())
    assert title == f"po-agent alert {RUN_ID}"
    # The repo is public: no Note ID in the issue (audit N4; decisions,
    # 9 Nov 2026, go-live plan, item 3).
    assert body.splitlines() == [
        'ALERT UNEXPECTED_SCREEN {"step": null, "detail": "Note window did not open"}',
        'ALERT GUARD_REFUSAL {"step": "W2", "detail": "guard refused the action '
        '(action=submit_task, step=W2, reason=target_ambiguous)"}',
        'ALERT CONFIG {"step": null, "detail": "secret not set"}',
        "ALERT PARTIAL_WRITE",
        "exit code: 1",
    ]
    assert not re.search(r"(?i)note_id|100[234]", body)
    # runs.log on the Mac Mini keeps every ALERT line whole.
    log = box.runs_log().splitlines()
    assert all(line in log for line in (ALERT_1, ALERT_2, ALERT_3, ALERT_ODD))


def test_nonzero_exit_without_alert_opens_an_issue(box):
    box.agent([INFO], 2)

    result = box.run("run", "test")

    assert result.returncode == 2
    title, body = issue(box.gh_args())
    assert title == "po-agent alert no run_id"
    assert body.splitlines() == ["exit code: 2"]


@pytest.mark.parametrize(
    ("failing", "step"),
    (
        ({"STUB_FETCH_EXIT": "1"}, "git fetch"),
        ({"STUB_TAG_MISSING": "1"}, "production tag missing"),
        ({"STUB_SHOW_EXIT": "128"}, "enabled on main"),
        ({"STUB_MAIN_CONFIG": 'site = "test"'}, "enabled on main"),
        ({"STUB_MAIN_CONFIG": "enabled = False"}, "enabled on main"),
        ({"STUB_CHECKOUT_EXIT": "1"}, "git checkout"),
        ({"STUB_SYNC_EXIT": "1"}, "uv sync"),
        ({"STUB_PLAYWRIGHT_EXIT": "1"}, "playwright install"),
    ),
)
def test_failed_setup_runs_no_agent_and_opens_an_issue(box, failing, step):
    box.agent([summary(0)], 0)

    result = box.run("run", "test", **failing)

    assert result.returncode == 2
    assert not any("po-agent" in call for call in box.calls())
    title, body = issue(box.gh_args())
    assert title == "po-agent alert no run_id"
    line = f"wrapper: setup failed ({step}), agent not run"
    assert body.splitlines() == [line, "exit code: 2"]
    assert line in box.runs_log().splitlines()


def test_failed_fetch_or_missing_tag_checks_out_nothing(box):
    # A failed fetch or a missing tag must not fall back to whatever code
    # the checkout already has.
    box.agent([summary(0)], 0)

    for failing in ({"STUB_FETCH_EXIT": "1"}, {"STUB_TAG_MISSING": "1"}):
        (box.stubs / "calls").unlink(missing_ok=True)
        box.run("run", "test", **failing)
        assert not any(
            call.startswith(("git checkout", "git pull", "uv ")) for call in box.calls()
        )


def test_enabled_false_on_main_stops_an_old_tag(box):
    # The production tag's own config says enabled = true; main says false.
    box.agent([summary(0)], 0)
    main_config = REAL_CONFIG.replace("enabled = true", "enabled = false", 1)
    assert main_config != REAL_CONFIG

    result = box.run("run", "test", STUB_MAIN_CONFIG=main_config)

    assert result.returncode == 0
    assert box.calls() == [*FETCH_CALLS[:2], *PING_CALLS]
    assert box.gh_args() is None
    assert (
        "wrapper: enabled = false on main, agent not run" in box.runs_log().splitlines()
    )
    assert ping_body(box)[1:] == ["exit code: 0", "run_id: none"]


@pytest.mark.parametrize(
    ("mode", "agent_call"),
    (
        ("run", "uv run po-agent run --site live"),
        ("decide-only", "uv run po-agent run --decide-only --site live"),
        ("spike", "uv run po-agent spike --site live"),
    ),
)
def test_live_reads_enabled_from_its_own_config_on_main(box, mode, agent_call):
    box.agent([summary(0)], 0)
    live_on = re.sub(r"(?m)^enabled = \w+", "enabled = true", live_config())

    result = box.run(mode, "live", STUB_MAIN_CONFIG=live_on)

    assert result.returncode == 0
    assert box.calls() == [
        FETCH_CALLS[0],
        "git show origin/main:config/live.toml",
        *SETUP_CALLS[2:],
        agent_call,
        *PING_CALLS,
    ]
    assert f"macmini-run.sh {mode} live ===" in box.runs_log().splitlines()[0]


def test_live_switched_off_on_main_is_stopped_by_its_kill_switch(box):
    # enabled = false on main stops the next live run (decisions, 10 Nov 2026,
    # G.5: committed on since then, so the test sets it off itself).
    box.agent([summary(0)], 0)
    live_off = re.sub(r"(?m)^enabled = \w+", "enabled = false", live_config())

    result = box.run("run", "live", STUB_MAIN_CONFIG=live_off)

    assert result.returncode == 0
    assert box.calls() == [
        FETCH_CALLS[0],
        "git show origin/main:config/live.toml",
        *PING_CALLS,
    ]
    assert box.gh_args() is None
    assert (
        "wrapper: enabled = false on main, agent not run" in box.runs_log().splitlines()
    )


def test_live_without_one_enabled_line_on_main_runs_nothing(box):
    box.agent([summary(0)], 0)
    two_lines = live_config() + "\nenabled = true\n"

    result = box.run("run", "live", STUB_MAIN_CONFIG=two_lines)

    assert result.returncode == 2
    assert not any("po-agent" in call for call in box.calls())
    line = "wrapper: setup failed (enabled on main), agent not run"
    assert line in box.runs_log().splitlines()


def test_wrapper_never_moves_or_pushes_the_tag():
    # Only Joey moves the production tag (plan task 7.4).
    script = WRAPPER.read_text()
    assert not re.search(r"\bgit\s+(tag|push|pull)\b", script)


def test_hung_agent_is_killed_with_its_children(box, tmp_path):
    child_pid = posix(tmp_path / "child.pid")
    box.agent_script(
        f"echo '{INFO}'\nsleep 300 &\necho $! > '{child_pid}'\nsleep 300\n"
    )

    start = time.monotonic()
    result = box.run("run", "test", timeout=60, MACMINI_RUN_LIMIT_S="2")
    elapsed = time.monotonic() - start

    assert elapsed < 30
    assert result.returncode != 0
    pid = (tmp_path / "child.pid").read_text().strip()
    assert not alive(pid)
    title, body = issue(box.gh_args())
    assert title == "po-agent alert no run_id"
    assert INFO not in body
    assert f"exit code: {result.returncode}" in body.splitlines()


def test_hung_agent_also_kills_detached_playwright_browsers(box):
    box.agent_script(f"echo '{INFO}'\nsleep 300\n")

    box.run("run", "test", timeout=60, MACMINI_RUN_LIMIT_S="2")

    calls = (box.stubs / "pkill.calls").read_text().splitlines()
    assert len(calls) >= 1
    args = calls[-1].split()
    assert args[:2] == ["pkill", "-KILL"]
    assert args[args.index("-f") + 1] == "ms-playwright/"
    assert "-u" in args


# Run lock (decisions, 21 Nov 2026): a run that finds the lock held prints the
# fixed INFO line and exits 0. The wrapper must not then kill "leftover"
# Playwright browsers: they belong to the run that holds the lock.
LOCK_HELD = "INFO  run lock held: run not started"


def test_run_skipped_for_the_lock_leaves_browsers_alone(box):
    box.agent([LOCK_HELD, summary(0)], 0)

    result = box.run("run", "test")

    assert result.returncode == 0
    assert not (box.stubs / "pkill.calls").exists()
    assert box.gh_args() is None
    assert box.calls()[-2:] == PING_CALLS
    assert LOCK_HELD in box.runs_log()


def test_clean_run_still_kills_leftover_browsers(box):
    box.agent([INFO, summary(0)], 0)

    box.run("run", "test")

    assert (box.stubs / "pkill.calls").exists()


# 7.1 heartbeat: one ping at the end of every run.


def ping_body(box: Box) -> list[str]:
    """The heartbeat issue's new body, after checking the ping's two calls."""
    gh_issue_calls = [call for call in box.calls() if call.startswith("gh issue")]
    assert gh_issue_calls[-2:] == PING_CALLS
    assert box.calls().count("gh issue edit") == 1
    listed = box.gh_args("issue-list")
    assert listed[listed.index("--label") + 1] == "po-agent-heartbeat"
    assert listed[listed.index("--state") + 1] == "open"
    edit = box.gh_args("issue-edit")
    assert edit[:4] == ["issue", "edit", "7", "--body"]
    assert len(edit) == 5
    return edit[4].splitlines()


@pytest.mark.parametrize("exit_code", (0, 1, 2, 3))
def test_every_exit_code_pings_once(box, exit_code):
    box.agent([INFO, NOTE, summary(exit_code)], exit_code)

    result = box.run("run", "test")

    assert result.returncode == exit_code
    time_line, code_line, run_line = ping_body(box)
    assert TIMESTAMP.fullmatch(time_line.removeprefix("last run: "))
    assert code_line == f"exit code: {exit_code}"
    assert run_line == f"run_id: {RUN_ID}"


def test_failed_git_fetch_still_pings(box):
    box.agent([summary(0)], 0)

    result = box.run("run", "test", STUB_FETCH_EXIT="1")

    assert result.returncode == 2
    assert ping_body(box)[1:] == ["exit code: 2", "run_id: none"]


def test_hung_agent_still_pings(box):
    box.agent_script(f"echo '{INFO}'\nsleep 300\n")

    result = box.run("run", "test", timeout=60, MACMINI_RUN_LIMIT_S="2")

    assert ping_body(box)[1:] == [f"exit code: {result.returncode}", "run_id: none"]


@pytest.mark.parametrize("exit_code", (0, 3))
@pytest.mark.parametrize(
    "failing", ({"STUB_PING_EXIT": "1"}, {"STUB_HEARTBEAT_ISSUE": ""})
)
def test_failed_ping_keeps_the_exit_code(box, exit_code, failing):
    box.agent([summary(exit_code)], exit_code)

    result = box.run("run", "test", **failing)

    assert result.returncode == exit_code
    assert box.gh_args("issue-edit") is None
    assert "wrapper: heartbeat not sent" in box.runs_log().splitlines()


def test_hung_gh_is_killed_and_keeps_the_exit_code(box):
    # A hung gh must not hold the wrapper: launchd skips every later run
    # while it is still running.
    box.agent([INFO], 1)

    start = time.monotonic()
    result = box.run(
        "run", "test", timeout=60, STUB_GH_HANG="1", MACMINI_RUN_GH_LIMIT_S="2"
    )
    elapsed = time.monotonic() - start

    assert elapsed < 30
    assert result.returncode == 1
    log = box.runs_log().splitlines()
    assert "wrapper: alert issue not opened" in log
    assert "wrapper: heartbeat not sent" in log


# Healthchecks.io ping (decisions, 19 Nov 2026): after the GitHub ping, at the
# end of every run, a plain ping to the check's URL from the Keychain.


def hc_pings(box: Box) -> int:
    path = box.stubs / "curl.calls"
    return len(path.read_text().splitlines()) if path.exists() else 0


def hc_url_sent(box: Box) -> str:
    """The URL curl was given: as curl config on stdin, never as an argument."""
    config = (box.stubs / "curl.stdin").read_text().strip()
    match = re.fullmatch(r'url = "([^"]*)"', config)
    assert match, config
    return match.group(1)


def curl_args(box: Box) -> list[str]:
    return (box.stubs / "curl.args").read_bytes().decode().split("\0")[:-1]


@pytest.mark.parametrize("exit_code", (0, 1, 3))
def test_every_run_pings_healthchecks_once_with_the_plain_url(box, exit_code):
    box.agent([INFO, summary(exit_code)], exit_code)

    result = box.run("run", "test", PO_AGENT_HEALTHCHECKS_PING_URL=HC_URL)

    assert result.returncode == exit_code
    assert hc_pings(box) == 1
    # A plain "it ran" ping, whatever the exit code: failed runs already open
    # an alert issue.
    assert hc_url_sent(box) == HC_URL
    args = curl_args(box)
    assert HC_URL not in " ".join(args)  # not in the process list
    assert args[args.index("-m") + 1] == "20"
    assert args[args.index("--retry") + 1] == "2"
    assert args[args.index("--retry-max-time") + 1] == "40"
    assert args[args.index("-K") + 1] == "-"
    # The GitHub ping still happens, before it.
    ping_body(box)
    assert not any("healthchecks" in line for line in box.runs_log().splitlines())


def test_failed_setup_still_pings_healthchecks(box):
    box.agent([summary(0)], 0)

    result = box.run(
        "run", "test", STUB_FETCH_EXIT="1", PO_AGENT_HEALTHCHECKS_PING_URL=HC_URL
    )

    assert result.returncode == 2
    assert hc_pings(box) == 1


def test_healthchecks_url_comes_from_the_keychain(box):
    box.agent([summary(0)], 0)

    result = box.run("run", "test", STUB_KEYCHAIN_URL=HC_URL)

    assert result.returncode == 0
    assert hc_pings(box) == 1
    assert hc_url_sent(box) == HC_URL
    security = (box.stubs / "security.args").read_bytes().decode().split("\0")[:-1]
    assert security == [
        "find-generic-password",
        "-s",
        "po-agent",
        "-a",
        "healthchecks_ping_url",
        "-w",
    ]


@pytest.mark.parametrize("exit_code", (0, 3))
def test_missing_healthchecks_url_logs_and_keeps_the_exit_code(box, exit_code):
    box.agent([summary(exit_code)], exit_code)

    result = box.run("run", "test")

    assert result.returncode == exit_code
    assert hc_pings(box) == 0
    assert "wrapper: healthchecks ping not configured" in box.runs_log().splitlines()
    assert "security" not in result.stderr  # the Keychain's error goes nowhere
    ping_body(box)


@pytest.mark.parametrize("exit_code", (0, 3))
@pytest.mark.parametrize(
    "source",
    ({"PO_AGENT_HEALTHCHECKS_PING_URL": HC_URL}, {"STUB_KEYCHAIN_URL": HC_URL}),
)
def test_failed_healthchecks_ping_logs_and_keeps_the_exit_code(box, exit_code, source):
    box.agent([summary(exit_code)], exit_code)

    result = box.run("run", "test", STUB_CURL_EXIT="22", **source)

    assert result.returncode == exit_code
    assert hc_pings(box) == 1
    assert "wrapper: healthchecks ping not sent" in box.runs_log().splitlines()
    ping_body(box)


@pytest.mark.parametrize("curl_exit", ("0", "22"))
@pytest.mark.parametrize(
    "source",
    ({"PO_AGENT_HEALTHCHECKS_PING_URL": HC_URL}, {"STUB_KEYCHAIN_URL": HC_URL}),
)
def test_healthchecks_url_never_reaches_the_logs(box, curl_exit, source):
    # The URL is a secret (CLAUDE.md Must never #5): not in runs.log, nor in
    # the wrapper's stdout or stderr, which launchd writes to launchd.log.
    box.agent([summary(0)], 0)

    result = box.run("run", "test", STUB_CURL_EXIT=curl_exit, **source)

    assert hc_pings(box) == 1
    secret = HC_URL.rsplit("/", 1)[1]
    for text in (box.runs_log(), result.stdout, result.stderr):
        assert secret not in text
        assert "hc-ping" not in text


def test_plist_schedules_55_weekday_runs():
    with PLIST.open("rb") as file:
        plist = plistlib.load(file)

    assert plist["Label"] == "au.com.prompteng.po-agent"
    # After go-live the Mac Mini runs only live (decisions, 10 Nov 2026).
    assert plist["ProgramArguments"] == [
        "/Users/poagent/po-agent/scripts/macmini-run.sh",
        "run",
        "live",
    ]
    entries = plist["StartCalendarInterval"]
    assert len(entries) == 55
    assert all(set(entry) == {"Weekday", "Hour", "Minute"} for entry in entries)
    # 07:40-17:40 since Joey's decision of 10 Dec 2026 (it was :07).
    assert {(e["Weekday"], e["Hour"], e["Minute"]) for e in entries} == set(
        itertools.product(range(1, 6), range(7, 18), (40,))
    )
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert plist[key].startswith("/Users/poagent/Library/Logs/po-agent/")
    assert "RunAtLoad" not in plist
    assert "KeepAlive" not in plist


# Summit's run on the Mac Mini (task 9.15; SPEC.md -> Client 2, The separate
# run): `macmini-run.sh <mode> live summit`, its own kill switch, alert title,
# Healthchecks check and Playwright browsers; no GitHub heartbeat (plan
# Phase S, open question 4: Healthchecks only).

HC_URL_SUMMIT = "https://hc-ping.example/11111111-fake-uuid-summit-check"
SUMMIT_BROWSERS = "/Library/Caches/ms-playwright-summit"


def live_on() -> str:
    return re.sub(r"(?m)^enabled = \w+", "enabled = true", live_config())


def summit_on() -> str:
    return re.sub(r"(?m)^enabled = \w+", "enabled = true", SUMMIT_CONFIG)


def summit_off() -> str:
    return re.sub(r"(?m)^enabled = \w+", "enabled = false", SUMMIT_CONFIG)


SUMMIT_FETCH_CALLS = [
    FETCH_CALLS[0],
    "git show origin/main:config/live.toml",
    "git show origin/main:config/clients/summit.toml",
]
SUMMIT_SETUP_CALLS = [*SUMMIT_FETCH_CALLS, *SETUP_CALLS[2:]]


@pytest.mark.parametrize(
    ("mode", "agent_call"),
    (
        ("run", "uv run po-agent run --site live --client summit"),
        (
            "decide-only",
            "uv run po-agent run --decide-only --site live --client summit",
        ),
        ("spike", "uv run po-agent spike --site live --client summit"),
    ),
)
def test_summit_client_reaches_the_agent(box, mode, agent_call):
    box.agent([summary(0)], 0)

    result = box.run(
        mode,
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
    )

    assert result.returncode == 0
    # No GitHub heartbeat: it keeps meaning "B1 ran".
    assert box.calls() == [*SUMMIT_SETUP_CALLS, agent_call]
    assert f"macmini-run.sh {mode} live summit ===" in box.runs_log().splitlines()[0]


def test_summit_switch_off_on_main_runs_nothing(box):
    # Summit's client file on origin/main says enabled = false (committed
    # true since S.2; set off here, so the test pins the stop, not the file).
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_off(),
        PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT=HC_URL_SUMMIT,
    )

    assert result.returncode == 0
    assert box.calls() == SUMMIT_FETCH_CALLS
    assert box.gh_args() is None
    log = box.runs_log().splitlines()
    assert "wrapper: enabled = false on main, agent not run" in log
    assert hc_pings(box) == 1  # the run still ended: its own check hears it


def test_summit_with_the_site_switched_off_on_main_runs_nothing(box):
    box.agent([summary(0)], 0)
    live_off = re.sub(r"(?m)^enabled = \w+", "enabled = false", live_config())

    result = box.run(
        "run",
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_off,
        STUB_CLIENT_CONFIG=summit_on(),
    )

    assert result.returncode == 0
    assert not any("po-agent" in call for call in box.calls())
    assert box.gh_args() is None
    log = box.runs_log().splitlines()
    assert "wrapper: enabled = false on main, agent not run" in log


@pytest.mark.parametrize(
    "client_config",
    (
        'client = "summit"',
        "enabled = maybe",
        "enabled = true\nenabled = true",
    ),
)
def test_summit_client_file_without_one_enabled_line_alerts(box, client_config):
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=client_config,
    )

    assert result.returncode == 2
    assert not any("po-agent" in call for call in box.calls())
    title, body = issue(box.gh_args())
    assert title == "po-agent alert summit no run_id"
    line = "wrapper: setup failed (enabled on main), agent not run"
    assert body.splitlines() == [line, "exit code: 2"]


def test_summit_alert_issue_is_titled_summit(box):
    box.agent([INFO, ALERT_1, summary(1)], 1)

    result = box.run(
        "run",
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
    )

    assert result.returncode == 1
    title, body = issue(box.gh_args())
    assert title == f"po-agent alert summit {RUN_ID}"
    assert body.splitlines() == [
        'ALERT UNEXPECTED_SCREEN {"step": null, "detail": "Note window did not open"}',
        "exit code: 1",
    ]


def test_b1_live_run_never_reads_summit_or_its_browsers(box):
    box.agent([summary(0)], 0)

    result = box.run("run", "live", STUB_MAIN_CONFIG=live_on())

    assert result.returncode == 0
    assert box.calls() == [
        FETCH_CALLS[0],
        "git show origin/main:config/live.toml",
        *SETUP_CALLS[2:],
        "uv run po-agent run --site live",
        *PING_CALLS,
    ]
    browsers = (box.stubs / "uv.browsers").read_text().splitlines()
    assert browsers and all(line.endswith(": unset") for line in browsers)


@pytest.mark.parametrize(
    ("client", "sent"),
    ((None, HC_URL), ("summit", HC_URL_SUMMIT)),
)
@pytest.mark.parametrize("exit_code", (0, 1))
def test_one_healthchecks_ping_per_run_to_its_own_client(box, client, sent, exit_code):
    box.agent([summary(exit_code)], exit_code)
    args = ("run", "live") if client is None else ("run", "live", client)

    result = box.run(
        *args,
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
        PO_AGENT_HEALTHCHECKS_PING_URL=HC_URL,
        PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT=HC_URL_SUMMIT,
    )

    assert result.returncode == exit_code
    assert hc_pings(box) == 1
    assert hc_url_sent(box) == sent


def test_summit_ping_url_comes_from_its_own_keychain_item(box):
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
        STUB_KEYCHAIN_URL=HC_URL,
        STUB_KEYCHAIN_URL_SUMMIT=HC_URL_SUMMIT,
    )

    assert result.returncode == 0
    assert hc_pings(box) == 1
    assert hc_url_sent(box) == HC_URL_SUMMIT


@pytest.mark.parametrize(
    "b1_url",
    ({"PO_AGENT_HEALTHCHECKS_PING_URL": HC_URL}, {"STUB_KEYCHAIN_URL": HC_URL}),
)
def test_summit_without_its_url_never_pings_b1s_check(box, b1_url):
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
        **b1_url,
    )

    assert result.returncode == 0
    assert hc_pings(box) == 0
    assert "wrapper: healthchecks ping not configured" in box.runs_log().splitlines()


def test_summit_uses_and_kills_only_its_own_playwright_browsers(box):
    box.agent([INFO, summary(0)], 0)

    box.run(
        "run",
        "live",
        "summit",
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
    )

    browsers = (box.stubs / "uv.browsers").read_text().splitlines()
    home = posix(box.home)
    assert f"uv run playwright: {home}{SUMMIT_BROWSERS}" in browsers
    assert f"uv run po-agent: {home}{SUMMIT_BROWSERS}" in browsers
    args = (box.stubs / "pkill.calls").read_text().splitlines()[-1].split()
    assert args[:2] == ["pkill", "-KILL"]
    # Not B1's ms-playwright/: a B1 run may be going on now.
    assert args[args.index("-f") + 1] == "ms-playwright-summit/"


def test_summit_plist_runs_at_twenty_past_on_weekdays():
    # Joey, 10 Dec 2026: 07:20-17:20 Monday-Friday Perth (24 Nov: :30).
    with SUMMIT_PLIST.open("rb") as file:
        plist = plistlib.load(file)

    assert plist["Label"] == "au.com.prompteng.po-agent.summit"
    assert plist["ProgramArguments"] == [
        "/Users/poagent/po-agent/scripts/macmini-run.sh",
        "run",
        "live",
        "summit",
    ]
    entries = plist["StartCalendarInterval"]
    assert len(entries) == 55
    assert all(set(entry) == {"Weekday", "Hour", "Minute"} for entry in entries)
    assert {(e["Weekday"], e["Hour"], e["Minute"]) for e in entries} == set(
        itertools.product(range(1, 6), range(7, 18), (20,))
    )
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert plist[key].startswith("/Users/poagent/Library/Logs/po-agent/")
    assert "RunAtLoad" not in plist
    assert "KeepAlive" not in plist


# Agent 3's run on the Mac Mini (task 10.11; SPEC.md -> Agent 3, The separate
# run): `macmini-run.sh <mode> live summit_variation`, its own kill switch
# (config/clients/summit_variation.toml beside the site's), alert title,
# Healthchecks check, Playwright browsers and plist at :05; no GitHub
# heartbeat (it keeps meaning "B1 ran").

HC_URL_VARIATION = "https://hc-ping.example/22222222-fake-uuid-variation-check"
VARIATION_BROWSERS = "/Library/Caches/ms-playwright-summit_variation"


def variation_on() -> str:
    return re.sub(r"(?m)^enabled = \w+", "enabled = true", VARIATION_CONFIG)


def variation_off() -> str:
    return re.sub(r"(?m)^enabled = \w+", "enabled = false", VARIATION_CONFIG)


VARIATION_FETCH_CALLS = [
    FETCH_CALLS[0],
    "git show origin/main:config/live.toml",
    "git show origin/main:config/clients/summit_variation.toml",
]
VARIATION_SETUP_CALLS = [*VARIATION_FETCH_CALLS, *SETUP_CALLS[2:]]


@pytest.mark.parametrize(
    ("mode", "agent_call"),
    (
        ("run", "uv run po-agent run --site live --client summit_variation"),
        (
            "decide-only",
            "uv run po-agent run --decide-only --site live --client summit_variation",
        ),
        ("spike", "uv run po-agent spike --site live --client summit_variation"),
    ),
)
def test_agent3_client_reaches_the_agent(box, mode, agent_call):
    box.agent([summary(0)], 0)

    result = box.run(
        mode,
        "live",
        "summit_variation",
        STUB_MAIN_CONFIG=live_on(),
        STUB_VARIATION_CONFIG=variation_on(),
        # Summit's switch is off: Agent 3 reads only its own and the site's.
        STUB_CLIENT_CONFIG=summit_off(),
    )

    assert result.returncode == 0
    # No GitHub heartbeat and no read of Summit's client file.
    assert box.calls() == [*VARIATION_SETUP_CALLS, agent_call]
    header = f"macmini-run.sh {mode} live summit_variation ==="
    assert header in box.runs_log().splitlines()[0]


def test_agent3_switch_off_on_main_runs_nothing(box):
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        "summit_variation",
        STUB_MAIN_CONFIG=live_on(),
        STUB_VARIATION_CONFIG=variation_off(),
        STUB_CLIENT_CONFIG=summit_on(),
        PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT_VARIATION=HC_URL_VARIATION,
    )

    assert result.returncode == 0
    assert box.calls() == VARIATION_FETCH_CALLS
    assert box.gh_args() is None
    log = box.runs_log().splitlines()
    assert "wrapper: enabled = false on main, agent not run" in log
    assert hc_pings(box) == 1  # the run still ended: its own check hears it
    assert hc_url_sent(box) == HC_URL_VARIATION


def test_agent3_with_the_site_switched_off_on_main_runs_nothing(box):
    box.agent([summary(0)], 0)
    live_off = re.sub(r"(?m)^enabled = \w+", "enabled = false", live_config())

    result = box.run(
        "run",
        "live",
        "summit_variation",
        STUB_MAIN_CONFIG=live_off,
        STUB_VARIATION_CONFIG=variation_on(),
    )

    assert result.returncode == 0
    assert not any("po-agent" in call for call in box.calls())
    assert box.gh_args() is None
    log = box.runs_log().splitlines()
    assert "wrapper: enabled = false on main, agent not run" in log


@pytest.mark.parametrize(
    "variation_config",
    (
        'client = "summit_variation"',
        "enabled = maybe",
        "enabled = true\nenabled = true",
    ),
)
def test_agent3_client_file_without_one_enabled_line_alerts(box, variation_config):
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        "summit_variation",
        STUB_MAIN_CONFIG=live_on(),
        STUB_VARIATION_CONFIG=variation_config,
    )

    assert result.returncode == 2
    assert not any("po-agent" in call for call in box.calls())
    title, body = issue(box.gh_args())
    assert title == "po-agent alert summit_variation no run_id"
    line = "wrapper: setup failed (enabled on main), agent not run"
    assert body.splitlines() == [line, "exit code: 2"]


def test_agent3_alert_issue_is_titled_summit_variation(box):
    # 10.10's partial-write stop: the ALERT line goes to the issue without
    # its Note ID, and the run's exit code with it.
    partial = (
        'ALERT PARTIAL_WRITE {"note_id": "1005", "step": "V2", '
        '"detail": "second Variation not sent"}'
    )
    box.agent([INFO, partial, summary(1)], 1)

    result = box.run(
        "run",
        "live",
        "summit_variation",
        STUB_MAIN_CONFIG=live_on(),
        STUB_VARIATION_CONFIG=variation_on(),
    )

    assert result.returncode == 1
    title, body = issue(box.gh_args())
    assert title == f"po-agent alert summit_variation {RUN_ID}"
    assert body.splitlines() == [
        'ALERT PARTIAL_WRITE {"step": "V2", "detail": "second Variation not sent"}',
        "exit code: 1",
    ]


# Near names stay unknown clients: refused and alerted, nothing run.
@pytest.mark.parametrize(
    "client",
    ("summit-variation", "Summit_Variation", "summit_variation2", "variation"),
)
def test_near_agent3_names_are_unknown_clients(box, client):
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        client,
        PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT_VARIATION=HC_URL_VARIATION,
    )

    assert result.returncode == 2
    assert box.calls() == ["gh issue create"]
    title, _ = issue(box.gh_args())
    assert title == "po-agent alert no run_id"
    assert hc_pings(box) == 0


def test_agent3_with_a_fourth_argument_runs_nothing(box):
    box.agent([summary(0)], 0)

    result = box.run("run", "live", "summit_variation", "extra")

    assert result.returncode == 2
    assert box.calls() == []


@pytest.mark.parametrize(
    ("client", "sent"),
    (
        (None, HC_URL),
        ("summit", HC_URL_SUMMIT),
        ("summit_variation", HC_URL_VARIATION),
    ),
)
@pytest.mark.parametrize("source", ("env", "keychain"))
def test_each_client_pings_only_its_own_check(box, client, sent, source):
    box.agent([summary(0)], 0)
    args = ("run", "live") if client is None else ("run", "live", client)
    urls = {
        "env": {
            "PO_AGENT_HEALTHCHECKS_PING_URL": HC_URL,
            "PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT": HC_URL_SUMMIT,
            "PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT_VARIATION": HC_URL_VARIATION,
        },
        "keychain": {
            "STUB_KEYCHAIN_URL": HC_URL,
            "STUB_KEYCHAIN_URL_SUMMIT": HC_URL_SUMMIT,
            "STUB_KEYCHAIN_URL_SUMMIT_VARIATION": HC_URL_VARIATION,
        },
    }[source]

    result = box.run(
        *args,
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
        STUB_VARIATION_CONFIG=variation_on(),
        **urls,
    )

    assert result.returncode == 0
    assert hc_pings(box) == 1
    assert hc_url_sent(box) == sent


def test_agent3_without_its_url_never_pings_another_clients_check(box):
    box.agent([summary(0)], 0)

    result = box.run(
        "run",
        "live",
        "summit_variation",
        STUB_MAIN_CONFIG=live_on(),
        STUB_VARIATION_CONFIG=variation_on(),
        PO_AGENT_HEALTHCHECKS_PING_URL=HC_URL,
        PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT=HC_URL_SUMMIT,
        STUB_KEYCHAIN_URL=HC_URL,
        STUB_KEYCHAIN_URL_SUMMIT=HC_URL_SUMMIT,
    )

    assert result.returncode == 0
    assert hc_pings(box) == 0
    assert "wrapper: healthchecks ping not configured" in box.runs_log().splitlines()


def test_agent3_uses_and_kills_only_its_own_playwright_browsers(box):
    box.agent([INFO, summary(0)], 0)

    box.run(
        "run",
        "live",
        "summit_variation",
        STUB_MAIN_CONFIG=live_on(),
        STUB_VARIATION_CONFIG=variation_on(),
    )

    browsers = (box.stubs / "uv.browsers").read_text().splitlines()
    home = posix(box.home)
    assert f"uv run playwright: {home}{VARIATION_BROWSERS}" in browsers
    assert f"uv run po-agent: {home}{VARIATION_BROWSERS}" in browsers
    args = (box.stubs / "pkill.calls").read_text().splitlines()[-1].split()
    assert args[:2] == ["pkill", "-KILL"]
    assert args[args.index("-f") + 1] == "ms-playwright-summit_variation/"


def kill_pattern_and_browser(tmp: Path, *client: str) -> tuple[str, str]:
    """(the pkill -f pattern, a Chromium command line in the browsers folder)
    of one client's clean run, both as the wrapper set them."""
    box = Box(tmp)
    box.agent([INFO, summary(0)], 0)
    box.run(
        "run",
        "live",
        *client,
        STUB_MAIN_CONFIG=live_on(),
        STUB_CLIENT_CONFIG=summit_on(),
        STUB_VARIATION_CONFIG=variation_on(),
    )
    args = (box.stubs / "pkill.calls").read_text().splitlines()[-1].split()
    pattern = args[args.index("-f") + 1]
    folder = (box.stubs / "uv.browsers").read_text().splitlines()[-1].split(": ")[1]
    if folder == "unset":  # B1: Playwright's default folder
        folder = f"{posix(box.home)}/Library/Caches/ms-playwright"
    return pattern, f"{folder}/chromium-1140/chrome-mac/Chromium.app/Chromium"


def test_no_clients_kill_pattern_matches_another_clients_browsers(tmp_path):
    # pkill -f matches an extended regex anywhere in the command line: one
    # client's kill at the end of its run must never reach another's browser,
    # whose run may be going on now (Summit's folder name is a prefix of
    # Agent 3's, but for the slash).
    runs = {
        name: kill_pattern_and_browser(tmp_path / name, *client)
        for name, client in (
            ("b1", ()),
            ("summit", ("summit",)),
            ("summit_variation", ("summit_variation",)),
        )
    }

    for name, (pattern, _) in runs.items():
        for other, (_, browser) in runs.items():
            match = subprocess.run(
                [BASH, "-c", 'printf "%s\\n" "$2" | grep -qE -- "$1"', "_"]
                + [pattern, browser]
            )
            assert (match.returncode == 0) == (name == other), (name, other)


def test_agent3_plist_runs_at_five_past_and_17_50_on_weekdays():
    # Joey, 10 Dec 2026: 07:05-17:05 Monday-Friday Perth, the first run of
    # each hour (it was :50); Summit at :20, B1 at :40. Joey, 15 Dec 2026:
    # one more run at 17:50, for Notes that arrive after 17:05.
    with VARIATION_PLIST.open("rb") as file:
        plist = plistlib.load(file)

    assert plist["Label"] == "au.com.prompteng.po-agent.summit_variation"
    assert plist["ProgramArguments"] == [
        "/Users/poagent/po-agent/scripts/macmini-run.sh",
        "run",
        "live",
        "summit_variation",
    ]
    entries = plist["StartCalendarInterval"]
    assert len(entries) == 60
    assert all(set(entry) == {"Weekday", "Hour", "Minute"} for entry in entries)
    assert {(e["Weekday"], e["Hour"], e["Minute"]) for e in entries} == set(
        itertools.product(range(1, 6), range(7, 18), (5,))
    ) | {(day, 17, 50) for day in range(1, 6)}
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert plist[key].startswith("/Users/poagent/Library/Logs/po-agent/")
    assert "RunAtLoad" not in plist
    assert "KeepAlive" not in plist
