"""Tests for scripts/advisor.py, the advisor session's one entry for its fixed
workflows (state file, log, startup, alerts, the alert watch, the mechanical
half of /verify-pr and the production-tag commands).

Offline: every gh, git and script call goes through one injectable runner,
faked here; the state files live in tmp_path; time and sleep are fakes.
"""

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 7, 5, 5, tzinfo=UTC)  # 13:05 AWST
SHA = "0123456789abcdef0123456789abcdef01234567"
MAIN_SHA = "fedcba9876543210fedcba9876543210fedcba98"


@pytest.fixture(scope="module")
def adv():
    # scripts/ isn't a package, so load the file directly.
    spec = importlib.util.spec_from_file_location(
        "advisor", ROOT / "scripts" / "advisor.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["advisor"] = module
    spec.loader.exec_module(module)
    return module


def has(cmd, token):
    """The command has this element, or a path element ending in this file."""
    return any(c == token or c.replace("\\", "/").endswith("/" + token) for c in cmd)


class Fake:
    """A runner: the first rule whose tokens are all in the command answers.
    A list of answers is used in order, its last one repeating."""

    def __init__(self, rules):
        self.rules = rules
        self.calls: list[list[str]] = []

    def __call__(self, cmd):
        cmd = [str(c) for c in cmd]
        self.calls.append(cmd)
        for tokens, answer in self.rules:
            if all(has(cmd, t) for t in tokens):
                if isinstance(answer, list):
                    return answer.pop(0) if len(answer) > 1 else answer[0]
                return answer
        raise AssertionError(f"unexpected command: {cmd}")


def issue(number, title, body, created, state="OPEN"):
    return {
        "number": number,
        "title": title,
        "body": body,
        "createdAt": created,
        "state": state,
    }


def as_json(items):
    import json

    return json.dumps(items)


def run(adv, argv, tmp_path, runner=None, sleeps=None, max_polls=None):
    sleeps = [] if sleeps is None else sleeps
    return adv.main(
        argv,
        runner=runner or Fake([]),
        state_dir=tmp_path,
        now=lambda: NOW,
        sleep=sleeps.append,
        max_polls=max_polls,
    )


STATE = (
    "# Advisor state\n"
    "- **Live:** tag = abc\n"
    "- **Next:** (1) one\n"
    "  (2) two, a continuation line\n"
    "- **Known friction:** flaky\n"
)


# --- state ---


def test_state_prints_the_file(adv, tmp_path, capsys):
    (tmp_path / "state.md").write_text(STATE, encoding="utf-8")
    assert run(adv, ["state"], tmp_path) == 0
    assert capsys.readouterr().out == STATE


def test_state_set_replaces_the_bullet_and_its_continuation(adv, tmp_path, capsys):
    path = tmp_path / "state.md"
    path.write_text(STATE, encoding="utf-8")
    assert run(adv, ["state", "set", "Next", "(1) new"], tmp_path) == 0
    assert path.read_text(encoding="utf-8") == (
        "# Advisor state\n"
        "- **Live:** tag = abc\n"
        "- **Next:** (1) new\n"
        "- **Known friction:** flaky\n"
    )
    assert capsys.readouterr().out == "state: set Next\n"


def test_state_set_missing_label_fails_and_leaves_the_file(adv, tmp_path, capsys):
    path = tmp_path / "state.md"
    path.write_text(STATE, encoding="utf-8")
    assert run(adv, ["state", "set", "Nope", "text"], tmp_path) == 1
    assert path.read_text(encoding="utf-8") == STATE
    assert capsys.readouterr().out == 'state: no bullet "Nope" (use --add)\n'


def test_state_set_add_appends_a_new_bullet(adv, tmp_path):
    path = tmp_path / "state.md"
    path.write_text(STATE, encoding="utf-8")
    assert run(adv, ["state", "set", "--add", "PR 290", "open"], tmp_path) == 0
    assert path.read_text(encoding="utf-8") == STATE + "- **PR 290:** open\n"


def test_state_set_add_refuses_an_existing_label(adv, tmp_path):
    path = tmp_path / "state.md"
    path.write_text(STATE, encoding="utf-8")
    assert run(adv, ["state", "set", "--add", "Live", "x"], tmp_path) == 1
    assert path.read_text(encoding="utf-8") == STATE


def test_state_set_keeps_the_text_on_one_line(adv, tmp_path):
    path = tmp_path / "state.md"
    path.write_text(STATE, encoding="utf-8")
    run(adv, ["state", "set", "Live", "a\nb"], tmp_path)
    assert "- **Live:** a b\n" in path.read_text(encoding="utf-8")


def test_state_output_is_capped_at_40_lines(adv, tmp_path, capsys):
    bullets = "".join(f"- **L{i}:** t\n" for i in range(60))
    (tmp_path / "state.md").write_text(bullets, encoding="utf-8")
    run(adv, ["state"], tmp_path)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 40
    assert lines[-1] == "... (+21 lines)"


# --- log ---


def test_log_appends_a_dated_awst_line(adv, tmp_path, capsys):
    path = tmp_path / "log.md"
    path.write_text("- older line\n", encoding="utf-8")
    assert run(adv, ["log", "verified PR 290"], tmp_path) == 0
    assert path.read_text(encoding="utf-8") == (
        "- older line\n- 2026-12-07 13:05 AWST verified PR 290\n"
    )
    assert capsys.readouterr().out == "log: added\n"


def test_log_creates_the_file(adv, tmp_path):
    run(adv, ["log", "first"], tmp_path)
    assert (tmp_path / "log.md").read_text(encoding="utf-8") == (
        "- 2026-12-07 13:05 AWST first\n"
    )


# --- alert parsing ---


@pytest.mark.parametrize(
    ("title", "body", "kind"),
    (
        ("po-agent alert 1-a", 'ALERT MORE_PAGES {"step": null}', "MORE_PAGES"),
        ("po-agent alert summit 1-a", "ALERT HOLD_LOST\nexit code: 1", "HOLD_LOST"),
        ("po-agent alert 1-a", "\nALERT RUN_LIMIT\n", "RUN_LIMIT"),
        ("po-agent alert 1-a", "wrapper: setup failed\nexit code: 3", "OTHER"),
        ("po-agent alert 1-a", "ALERT lower", "OTHER"),
        ("po-agent alert 1-a", "", "OTHER"),
        ("po-agent heartbeat missed", "last run: x", "HEARTBEAT_MISSED"),
    ),
)
def test_alert_type(adv, title, body, kind):
    assert adv.alert_type({"title": title, "body": body}) == kind


@pytest.mark.parametrize(
    ("title", "client"),
    (
        ("po-agent alert 20260101T010101Z-aaaa", "b1"),
        ("po-agent alert summit 20260101T010101Z-bbbb", "summit"),
        ("po-agent alert Summit no run_id", "summit"),
        ("po-agent heartbeat missed", "b1"),
    ),
)
def test_alert_client(adv, title, client):
    assert adv.alert_client({"title": title}) == client


# --- startup ---


ALERTS_OPEN = [
    issue(285, "po-agent alert 1-a", "ALERT MORE_PAGES {}", "2026-12-07T03:07:32Z"),
    issue(281, "po-agent alert 1-b", "ALERT MORE_PAGES {}", "2026-12-07T02:07:32Z"),
    issue(
        282, "po-agent alert summit 1-c", "ALERT HOLD_LOST {}", "2026-12-07T02:31:22Z"
    ),
]


def test_startup(adv, tmp_path, capsys):
    (tmp_path / "state.md").write_text(STATE, encoding="utf-8")
    (tmp_path / "log.md").write_text(
        "".join(f"- line {i}\n" for i in range(1, 8)), encoding="utf-8"
    )
    prs = [{"number": 290, "headRefOid": SHA, "title": "feat: advisor script"}]
    fake = Fake(
        [
            (("gh", "pr", "list"), (0, as_json(prs))),
            (("gh", "issue", "list", "po-agent-alert"), (0, as_json(ALERTS_OPEN))),
        ]
    )
    assert run(adv, ["startup"], tmp_path, runner=fake) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    # Then the workflow block, on its own, outside the 40-line cap.
    assert lines[2 : 2 + len(adv.WORKFLOW)] == list(adv.WORKFLOW)
    assert len(lines) <= 2 + len(adv.WORKFLOW) + 40
    assert "- **Next:** (1) one" in lines
    assert "- line 3" in lines and "- line 7" in lines and "- line 2" not in lines
    assert "#290 0123456789ab feat: advisor script" in lines
    assert "open alerts: 3 (b1 MORE_PAGES 2, summit HOLD_LOST 1)" in lines
    issue_calls = [c for c in fake.calls if "issue" in c]
    assert all("open" in c for c in issue_calls)


def test_startup_opens_with_the_detach_steps(adv, tmp_path, capsys):
    # A session started from another is archived with it, so each new advisor
    # is detached to top level; forgotten 8 times (decisions, 15 Dec 2026,
    # detach the new advisor). A long state can't push the lines out.
    state = "".join(f"- **Item {i}:** x\n" for i in range(100))
    (tmp_path / "state.md").write_text(state, encoding="utf-8")
    run(adv, ["startup"], tmp_path, runner=Fake([(("gh",), (0, "[]"))]))
    now, handover, after = capsys.readouterr().out.splitlines()[:3]
    assert now.startswith("DO FIRST")
    for part in (
        'mcp__ccd_session_mgmt__get_session "self"',
        "parentSessionId",
        "detached is false",
        'mcp__ccd_session_mgmt__detach_session "self"',
        "don't pin",
        "not checked by this script",
    ):
        assert part in now
    assert handover.startswith("HANDING OVER")
    steps = ("start_session", "detach_session", "same turn", "report to Joey")
    at = [handover.index(step) for step in steps]
    assert at == sorted(at)
    assert after.startswith("== workflow")


def test_startup_names_the_workflow_skills(adv):
    # A fresh advisor sees which skill each step uses before anything else
    # (decisions, 11 Dec 2026, workflow gates: the advisor's map).
    text = "\n".join(adv.WORKFLOW)
    assert adv.WORKFLOW[0].startswith("== workflow")
    for name in (
        "/start-task",
        "test-driven-development",
        "/quick-check",
        "scripts/check.py",
        "/verify-po-agent",
        "code-review-and-quality",
        "pr-reviewer",
        "/verify-pr",
        "Task",
    ):
        assert name in text
    assert len(adv.WORKFLOW) <= 9


def test_startup_says_when_gh_fails(adv, tmp_path, capsys):
    (tmp_path / "state.md").write_text(STATE, encoding="utf-8")
    fake = Fake([(("gh",), (1, "boom"))])
    run(adv, ["startup"], tmp_path, runner=fake)
    out = capsys.readouterr().out
    assert "open PRs: gh failed" in out
    assert "open alerts: gh failed" in out


# --- alerts --since ---

ALERTS_ALL = [
    issue(
        285, "po-agent alert 1-a", "ALERT MORE_PAGES {}", "2026-12-07T03:07:32Z", "OPEN"
    ),
    issue(
        282,
        "po-agent alert summit 1-c",
        "ALERT HOLD_LOST {}",
        "2026-12-07T02:31:22Z",
        "CLOSED",
    ),
]


@pytest.mark.parametrize(
    "since", ("11:00", "11:00 AWST", "2026-12-07T11:00+08:00", "2026-12-07T03:00Z")
)
def test_alerts_since(adv, tmp_path, capsys, since):
    fake = Fake([(("gh", "issue", "list"), (0, as_json(ALERTS_ALL)))])
    assert run(adv, ["alerts", "--since", since], tmp_path, runner=fake) == 0
    assert capsys.readouterr().out.splitlines() == [
        "#285 b1 MORE_PAGES open 2026-12-07 11:07 AWST"
    ]


def test_alerts_since_earlier_lists_both(adv, tmp_path, capsys):
    fake = Fake([(("gh", "issue", "list"), (0, as_json(ALERTS_ALL)))])
    run(adv, ["alerts", "--since", "10:00"], tmp_path, runner=fake)
    assert capsys.readouterr().out.splitlines() == [
        "#285 b1 MORE_PAGES open 2026-12-07 11:07 AWST",
        "#282 summit HOLD_LOST closed 2026-12-07 10:31 AWST",
    ]
    assert all("all" in c for c in fake.calls if "issue" in c)


def test_alerts_since_none(adv, tmp_path, capsys):
    fake = Fake([(("gh", "issue", "list"), (0, as_json(ALERTS_ALL)))])
    run(adv, ["alerts", "--since", "12:00"], tmp_path, runner=fake)
    assert capsys.readouterr().out == "alerts: none since 2026-12-07 12:00 AWST\n"


def test_alerts_bad_since(adv, tmp_path, capsys):
    assert run(adv, ["alerts", "--since", "noon"], tmp_path) == 2


# --- alerts-watch ---

OLD = issue(282, "po-agent alert summit 1-c", "ALERT HOLD_LOST", "2026-12-07T02:31:22Z")
NEW = [
    issue(286, "po-agent alert summit 2-a", "ALERT MORE_PAGES", "2026-12-07T04:30:01Z"),
    issue(287, "po-agent alert 2-b", "ALERT MORE_PAGES {}", "2026-12-07T04:07:01Z"),
    issue(288, "po-agent alert 2-c", "ALERT HOLD_LOST {}", "2026-12-07T04:08:01Z"),
]


def test_watch_retries_the_seed_and_never_reports_old_issues(adv, tmp_path, capsys):
    sleeps: list[float] = []
    fake = Fake(
        [
            (
                ("gh", "issue", "list"),
                [
                    (1, "network down"),
                    (1, "network down"),
                    (0, as_json([OLD])),
                    (0, as_json([*NEW, OLD])),
                ],
            )
        ]
    )
    assert (
        run(adv, ["alerts-watch"], tmp_path, runner=fake, sleeps=sleeps, max_polls=2)
        == 0
    )
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "alerts-watch: seeded 1 issues; quiet b1 types: MORE_PAGES",
        "ALERT #286 summit MORE_PAGES 2026-12-07 12:30 AWST",
        "ALERT #288 b1 HOLD_LOST 2026-12-07 12:08 AWST",
    ]
    assert sleeps == [60, 60, 60, 60]


def test_watch_reports_each_new_issue_once(adv, tmp_path, capsys):
    fake = Fake(
        [
            (
                ("gh", "issue", "list"),
                [(0, as_json([OLD])), (0, as_json([NEW[2], OLD]))],
            )
        ]
    )
    run(adv, ["alerts-watch"], tmp_path, runner=fake, max_polls=3)
    lines = capsys.readouterr().out.splitlines()
    assert lines.count("ALERT #288 b1 HOLD_LOST 2026-12-07 12:08 AWST") == 1


def test_watch_quiet_types_can_be_changed(adv, tmp_path, capsys):
    fake = Fake([(("gh", "issue", "list"), [(0, as_json([])), (0, as_json(NEW))])])
    run(
        adv,
        ["alerts-watch", "--quiet-types", "HOLD_LOST"],
        tmp_path,
        runner=fake,
        max_polls=1,
    )
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "alerts-watch: seeded 0 issues; quiet b1 types: HOLD_LOST"
    assert "ALERT #287 b1 MORE_PAGES 2026-12-07 12:07 AWST" in lines
    assert not any("#288" in line for line in lines)


def test_watch_poll_failure_is_quiet_then_said_once(adv, tmp_path, capsys):
    fake = Fake([(("gh", "issue", "list"), [(0, as_json([])), (1, "down")])])
    run(adv, ["alerts-watch"], tmp_path, runner=fake, max_polls=7)
    lines = capsys.readouterr().out.splitlines()
    assert lines[1:] == ["alerts-watch: gh failing for 5 polls"]


# --- verify ---


def pr_view(**over):
    view = {
        "number": 290,
        "title": "feat: advisor script",
        "state": "OPEN",
        "baseRefName": "main",
        "headRefName": "feat/advisor-script",
        "headRefOid": SHA,
        "mergeable": "MERGEABLE",
    }
    view.update(over)
    return (0, as_json(view))


LOG = (
    ">0123456 test: advisor tests\ntests/test_advisor.py\n\n"
    ">89abcde feat: advisor\nscripts/advisor.py\npyproject.toml\n"
)
FILES = "scripts/advisor.py\npyproject.toml\ntests/test_advisor.py\n"


def runs(status="completed", conclusion="success", head=SHA, event="pull_request"):
    return (
        0,
        as_json(
            [
                {
                    "databaseId": 77,
                    "event": event,
                    "status": status,
                    "conclusion": conclusion,
                    "headSha": head,
                    "createdAt": "2026-12-07T04:00:00Z",
                }
            ]
        ),
    )


def jobs(status="completed", conclusion="success"):
    return (
        0,
        as_json(
            {
                "jobs": [
                    {"name": "check", "status": status, "conclusion": conclusion},
                    {
                        "name": "verify-pr",
                        "status": "completed",
                        "conclusion": "failure",
                    },
                ]
            }
        ),
    )


def verify_fake(
    view=None,
    files=FILES,
    vpr=(0, "verify_pr: 0 fail, 0 warn\n"),
    run_list=None,
    job=None,
):
    return Fake(
        [
            (("git", "fetch"), (0, "")),
            (("gh", "pr", "view"), view or pr_view()),
            (("git", "log"), (0, LOG)),
            (("git", "diff", "--name-only"), (0, files)),
            (("verify_pr.py",), vpr),
            (("risk.py",), (0, "risk: medium\nwhy: scripts/advisor.py\n")),
            (("gh", "run", "list"), run_list or runs()),
            (("gh", "run", "view"), job or jobs()),
        ]
    )


def no_merge(fake):
    assert not any("merge" in c and "pr" in c for c in fake.calls)


def test_verify_ready_ends_with_the_pinned_merge_line(adv, tmp_path, capsys):
    fake = verify_fake()
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) <= 9
    assert lines[-1] == f"gh pr merge 290 --merge --match-head-commit {SHA}"
    assert lines[0] == "PR #290 OPEN base main head 0123456789ab: feat: advisor script"
    assert "local check: REQUIRED (pyproject.toml); CI alone is not enough" in lines
    assert "commits: 2 (0123456 test 1f, 89abcde feat 2f)" in lines
    assert "verify_pr: 0 fail, 0 warn" in lines
    assert "risk: medium (scripts/advisor.py)" in lines
    assert "files: 3 changed; Joey merges: no" in lines
    assert f"check: success on {SHA[:12]}" in lines
    assert "mergeable: MERGEABLE" in lines
    no_merge(fake)
    verify_call = next(c for c in fake.calls if any("verify_pr.py" in t for t in c))
    assert SHA in verify_call and "--pr" in verify_call and "290" in verify_call


@pytest.mark.parametrize(
    "path",
    (
        "src/po_agent/mysys/guard.py",
        "scripts/guard_check.py",
        ".claude/hooks/guard_bash.py",
        ".claude/settings.json",
        ".claude/settings.local.json",
        ".github/workflows/check.yml",
    ),
)
def test_joey_only_paths(adv, path):
    assert adv.joey_only(["docs/x.md", path]) == [path]


@pytest.mark.parametrize(
    "path",
    (
        "scripts/check.py",
        ".claude/skills/verify-pr/SKILL.md",
        "src/po_agent/b1/booker.py",
    ),
)
def test_not_joey_only(adv, path):
    assert adv.joey_only([path]) == []


def test_verify_guard_or_ci_change_is_joeys(adv, tmp_path, capsys):
    fake = verify_fake(files=FILES + ".github/workflows/check.yml\n")
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) <= 9
    assert (
        "files: 4 changed; JOEY MERGES (guard/hooks/CI): .github/workflows/check.yml"
        in lines
    )
    assert lines[-1] == "not mergeable here: touches guard/hooks/CI, Joey merges"
    no_merge(fake)


@pytest.mark.parametrize(
    "path",
    ("pyproject.toml", "uv.lock", "scripts/check.py", ".github/workflows/check.yml"),
)
def test_verify_says_a_local_check_is_required(adv, tmp_path, capsys, path):
    fake = verify_fake(files=f"src/po_agent/b1/booker.py\n{path}\n")
    run(adv, ["verify", "290"], tmp_path, runner=fake)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) <= 9
    assert f"local check: REQUIRED ({path}); CI alone is not enough" in lines
    no_merge(fake)


def test_verify_ordinary_change_needs_no_local_check(adv, tmp_path, capsys):
    fake = verify_fake(files="src/po_agent/b1/booker.py\ntests/test_booker.py\n")
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) <= 8
    assert not any(line.startswith("local check") for line in lines)
    assert lines[-1] == f"gh pr merge 290 --merge --match-head-commit {SHA}"


def test_verify_pr_fail_blocks(adv, tmp_path, capsys):
    out = "FAIL: em dash in an added line: docs/x.md:3\nverify_pr: 1 fail, 0 warn\n"
    fake = verify_fake(vpr=(1, out))
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    lines = capsys.readouterr().out.splitlines()
    assert (
        "verify_pr: 1 fail, 0 warn | FAIL: em dash in an added line: docs/x.md:3"
        in lines
    )
    assert lines[-1] == "not mergeable: verify_pr.py failed"


def test_verify_prints_every_verify_pr_fail_whole(adv, tmp_path, capsys):
    # An ask-first FAIL stays until Joey's OK (decisions, 15 Dec 2026), so a
    # second one must not hide behind it, nor a long path be cut off.
    ask = "FAIL: needs Joey's OK before the merge (ask-first file): docs/x.md"
    long = f"FAIL: em dash in an added line: docs/{'d' * 200}.md:3"
    # More than the script's usual 40-line cap: none is dropped.
    more = [long, *(f"FAIL: em dash in an added line: x.md:{n}" for n in range(50))]
    out = "\n".join([ask, "REVIEW: x", *more, "verify_pr: 52 fail, 0 warn"])
    fake = verify_fake(vpr=(1, out))
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    lines = capsys.readouterr().out.splitlines()
    first = lines.index(f"verify_pr: 52 fail, 0 warn | {ask}")
    assert lines[first + 1 : first + 1 + len(more)] == more
    assert "REVIEW: x" not in lines
    assert lines[-1] == "not mergeable: verify_pr.py failed"


def test_verify_not_open_or_not_main(adv, tmp_path, capsys):
    fake = verify_fake(view=pr_view(state="MERGED"))
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "not mergeable: PR is MERGED"
    fake = verify_fake(view=pr_view(baseRefName="dev"))
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    assert (
        capsys.readouterr().out.splitlines()[-1]
        == "not mergeable: base is dev, not main"
    )


def test_verify_conflicting(adv, tmp_path, capsys):
    fake = verify_fake(view=pr_view(mergeable="CONFLICTING"))
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    assert (
        capsys.readouterr().out.splitlines()[-1]
        == "not mergeable: mergeable is CONFLICTING"
    )


def test_verify_check_running_without_wait(adv, tmp_path, capsys):
    fake = verify_fake(
        run_list=runs(status="in_progress", conclusion=""),
        job=jobs(status="in_progress", conclusion=""),
    )
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    lines = capsys.readouterr().out.splitlines()
    assert f"check: in_progress on {SHA[:12]}" in lines
    assert lines[-1] == "not mergeable: check job not passed on head (in_progress)"


def test_verify_check_only_on_an_older_sha(adv, tmp_path, capsys):
    fake = verify_fake(run_list=(0, as_json([])))
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    lines = capsys.readouterr().out.splitlines()
    assert f"check: none yet on {SHA[:12]}" in lines


def test_verify_wait_polls_until_check_passes(adv, tmp_path, capsys):
    sleeps: list[float] = []
    fake = verify_fake(
        job=[
            jobs(status="queued", conclusion=""),
            jobs(status="in_progress", conclusion=""),
            jobs(),
        ]
    )
    assert (
        run(adv, ["verify", "290", "--wait"], tmp_path, runner=fake, sleeps=sleeps) == 0
    )
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == f"gh pr merge 290 --merge --match-head-commit {SHA}"
    assert sleeps == [30, 30]


def test_verify_wait_times_out(adv, tmp_path, capsys):
    sleeps: list[float] = []
    fake = verify_fake(job=jobs(status="in_progress", conclusion=""))
    assert (
        run(adv, ["verify", "290", "--wait"], tmp_path, runner=fake, sleeps=sleeps) == 1
    )
    assert sum(sleeps) >= 25 * 60
    assert capsys.readouterr().out.splitlines()[-1] == (
        "not mergeable: check job not passed on head (in_progress after 25 min)"
    )


def test_verify_check_failed(adv, tmp_path, capsys):
    fake = verify_fake(job=jobs(conclusion="failure"))
    assert run(adv, ["verify", "290"], tmp_path, runner=fake) == 1
    assert capsys.readouterr().out.splitlines()[-1] == (
        "not mergeable: check job not passed on head (failure)"
    )


# --- tag-cmds ---


def tag_fake(ancestor=(0, ""), run_list=None, job=None):
    return Fake(
        [
            (("git", "fetch"), (0, "")),
            (("git", "rev-parse"), (0, MAIN_SHA + "\n")),
            (("git", "merge-base", "--is-ancestor"), ancestor),
            (("gh", "run", "list"), run_list or runs(head=MAIN_SHA, event="push")),
            (("gh", "run", "view"), job or jobs()),
        ]
    )


def test_tag_cmds_prints_joeys_three_lines(adv, tmp_path, capsys):
    fake = tag_fake()
    assert run(adv, ["tag-cmds"], tmp_path, runner=fake) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"tag: {MAIN_SHA[:12]} is on origin/main and its main check passed",
        r"git -C C:\Users\JoeyWu\po-agent fetch --force --tags origin",
        rf"git -C C:\Users\JoeyWu\po-agent tag -f production {MAIN_SHA}",
        r"git -C C:\Users\JoeyWu\po-agent push --force origin refs/tags/production",
    ]
    rev = next(c for c in fake.calls if "rev-parse" in c)
    assert "origin/main^{commit}" in rev
    assert not any("tag" in c and "git" in c for c in fake.calls)


def test_tag_cmds_given_sha(adv, tmp_path):
    fake = tag_fake()
    run(adv, ["tag-cmds", "fedcba98"], tmp_path, runner=fake)
    rev = next(c for c in fake.calls if "rev-parse" in c)
    assert "fedcba98^{commit}" in rev


def test_tag_cmds_refuses_a_sha_not_on_main(adv, tmp_path, capsys):
    assert (
        run(adv, ["tag-cmds", "abc"], tmp_path, runner=tag_fake(ancestor=(1, ""))) == 1
    )
    assert capsys.readouterr().out == (
        f"tag-cmds: refused: {MAIN_SHA[:12]} is not on origin/main\n"
    )


def test_tag_cmds_refuses_without_a_passed_main_check(adv, tmp_path, capsys):
    fake = tag_fake(job=jobs(conclusion="cancelled"))
    assert run(adv, ["tag-cmds"], tmp_path, runner=fake) == 1
    assert capsys.readouterr().out == (
        f"tag-cmds: refused: main check on {MAIN_SHA[:12]} is cancelled\n"
    )


def test_tag_cmds_ignores_pull_request_runs(adv, tmp_path, capsys):
    fake = tag_fake(run_list=runs(head=MAIN_SHA, event="pull_request"))
    assert run(adv, ["tag-cmds"], tmp_path, runner=fake) == 1
    assert capsys.readouterr().out == (
        f"tag-cmds: refused: main check on {MAIN_SHA[:12]} is none yet\n"
    )
