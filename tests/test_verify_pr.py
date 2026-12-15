"""Tests for scripts/verify_pr.py, the mechanical half of /verify-pr (audit
fix #2, 24 Nov 2026). Each test builds a temp git repo with a fake
`origin/main` and fake branch commits, then runs the script on it as Joey's
advisor would: `verify_pr.py <ref> --body-file <file>`. One commit carries
every variant of a rule where it can, so each run pins several cases.

The live host and the Anthropic key's variable name are never written here
whole (CLAUDE.md Must never #3 and #5): the host comes from `LIVE_HOST`, the
name is built from parts. The em dash is `chr(0x2014)`, never the character.
"""

import importlib.util
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from po_agent.core.config import LIVE_HOST

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "verify_pr.py"
KEY_NAME = "ANTHROPIC" + "_API_KEY"
EM_DASH = chr(0x2014)
ACTIONS = ("click", "fill", "check", "set_input_files", "evaluate", "dispatch_event")


def body(risk: str = "Medium", task: str | None = "none: a test PR") -> str:
    head = f"## Task\n\n{task}\n\n" if task is not None else ""
    return (
        head + "## Intent\n\nTurn the mechanical checks into a script.\n\n"
        "## What changed\n\nscripts/verify_pr.py and its tests.\n\n"
        f"## Risk\n\n**{risk}** (`uv run scripts/risk.py`). Safe: it only reads.\n\n"
        "## Testing\n\ncheck: all passed\n"
    )


def git_env() -> dict[str, str]:
    # Inside a git hook, git sets GIT_DIR and friends for the outer repo; the
    # user's own config (signing, hooks, autocrlf) must not reach the temp repo.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_AUTHOR_NAME="t",
        GIT_AUTHOR_EMAIL="t@t",
        GIT_COMMITTER_NAME="t",
        GIT_COMMITTER_EMAIL="t@t",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
    )
    return env


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=git_env(),
    ).stdout.strip()


def commit(repo: Path, subject: str, files: dict[str, str]) -> str:
    """Write `files`, commit them all; the new commit's 7-character sha."""
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", subject)
    return git(repo, "rev-parse", "HEAD")[:7]


def make_repo(tmp_path: Path, base: dict[str, str] | None = None) -> Path:
    """A repo whose `origin/main` is one commit, with branch `feature` checked out."""
    repo = tmp_path / "repo"
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(repo)], check=True, env=git_env()
    )
    commit(repo, "docs: base", {"README.md": "base\n", **(base or {})})
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "switch", "-q", "-c", "feature")
    return repo


def run(
    repo: Path, pr_body: str | None = None, ref: str = "feature"
) -> tuple[int, list[str]]:
    args = [sys.executable, str(SCRIPT), ref]
    if pr_body is not None:
        body_file = repo.parent / "body.md"
        body_file.write_text(pr_body, encoding="utf-8")
        args += ["--body-file", str(body_file)]
    result = subprocess.run(
        args,
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=git_env(),
    )
    return result.returncode, result.stdout.splitlines()


def fails(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("FAIL:")]


# --- a clean PR ---------------------------------------------------------------


def test_clean_branch_passes(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "test: pin x", {"tests/test_x.py": "def test_x():\n    pass\n"})
    commit(repo, "feat: x", {"src/po_agent/x.py": "X = 1\n"})
    commit(repo, "refactor: tidy x", {"src/po_agent/x.py": "X = 2\n"})
    commit(repo, "docs: note x", {"docs/x.md": "x - done\n"})
    assert run(repo, body("Medium")) == (0, ["verify_pr: 0 fail, 0 warn"])


# --- rule 1: tests only in test: commits, no src/ in a test: commit ------------


def test_tests_outside_a_test_commit_fail_on_the_given_ref(tmp_path):
    repo = make_repo(tmp_path)
    sha = commit(repo, "feat: x", {"src/po_agent/x.py": "X = 1\n", "tests/a.py": ""})
    git(repo, "switch", "-q", "main")  # the ref, not HEAD, is what's checked
    code, lines = run(repo, body("Medium"))
    assert code == 1
    assert fails(lines) == [
        f"FAIL: tests/ changed outside a test: commit: {sha} tests/a.py"
    ]
    assert lines[-1] == "verify_pr: 1 fail, 0 warn"


def test_src_in_a_test_commit_fails(tmp_path):
    repo = make_repo(tmp_path)
    sha = commit(
        repo, "test: x", {"tests/test_x.py": "", "src/po_agent/x.py": "X = 1\n"}
    )
    code, lines = run(repo, body("Medium"))
    assert code == 1
    assert fails(lines) == [
        f"FAIL: src/ changed in a test: commit: {sha} src/po_agent/x.py"
    ]


# --- rule 2: Conventional Commit subjects -------------------------------------


def test_non_conventional_subjects_fail_in_commit_order(tmp_path):
    repo = make_repo(tmp_path)
    subjects = ("Update the docs", "feature: x", "feat x", "feat(docs): x", "test:x")
    shas = [
        commit(repo, subject, {f"docs/{n}.md": "x\n"})
        for n, subject in enumerate(subjects)
    ]
    code, lines = run(repo, body("Low"))
    assert code == 1
    kinds = "FAIL: not a Conventional Commit (feat, fix, test, docs, chore, refactor):"
    assert fails(lines) == [
        f"{kinds} {shas[0]} Update the docs",
        f"{kinds} {shas[1]} feature: x",
        f"{kinds} {shas[2]} feat x",
        f"{kinds} {shas[3]} feat(docs): x",
        f"{kinds} {shas[4]} test:x",
    ]


def test_merge_commits_are_skipped(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: a", {"docs/a.md": "a\n"})
    git(repo, "switch", "-q", "-c", "side", "main")
    commit(repo, "docs: b", {"docs/b.md": "b\n"})
    git(repo, "switch", "-q", "feature")
    git(repo, "merge", "-q", "--no-ff", "--no-edit", "side")
    assert git(repo, "log", "-1", "--format=%s").startswith("Merge branch")
    assert run(repo, body("Low")) == (0, ["verify_pr: 0 fail, 0 warn"])


# --- rule 3: no em dash in added lines ----------------------------------------


def test_em_dash_fails_only_in_added_lines(tmp_path):
    repo = make_repo(tmp_path, {"docs/a.md": f"old {EM_DASH} line\n"})
    commit(
        repo, "docs: more", {"docs/a.md": f"old {EM_DASH} line\nnew {EM_DASH} line\n"}
    )
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == ["FAIL: em dash in an added line: docs/a.md:2"]


# --- rule 4: guarded actions, live host, the Anthropic key name ---------------


def test_playwright_actions_outside_guard_fail(tmp_path):
    repo = make_repo(tmp_path)
    calls = "".join(f"page.{action}(target)\n" for action in ACTIONS)
    commit(repo, "feat: x", {"src/po_agent/x.py": calls})
    code, lines = run(repo, body("Medium"))
    assert code == 1
    where = "FAIL: Playwright action outside src/po_agent/mysys/guard.py:"
    assert fails(lines) == [
        f"{where} src/po_agent/x.py:1",
        f"{where} src/po_agent/x.py:2",
        f"{where} src/po_agent/x.py:3",
        f"{where} src/po_agent/x.py:4",
        f"{where} src/po_agent/x.py:5",
        f"{where} src/po_agent/x.py:6",
    ]


def test_playwright_actions_in_guard_and_longer_names_pass(tmp_path):
    repo = make_repo(tmp_path)
    guard_lines = "".join(f"locator.{action}(value)\n" for action in ACTIONS)
    commit(
        repo,
        "feat: x",
        {
            "src/po_agent/mysys/guard.py": guard_lines,
            "scripts/x.py": "guard_check(paths)\nrun_checks(steps)\nbox.checked()\n",
            "docs/decisions.md": "# Decisions\n\n## 11 Dec 2026, x\n",
        },
    )
    code, lines = run(repo, body("High"))
    # Only the rule-audit FAIL a guard PR always gets (decisions, 11 Dec 2026).
    joey = "FAIL: Joey merges this PR (guard, hooks or CI): src/po_agent/mysys/guard.py"
    assert (code, fails(lines)) == (1, [joey])


def test_playwright_action_names_in_prose_files_pass(tmp_path):
    # Prose (.md, .markdown, .txt, .rst, any case) can't call anything
    # (decisions, 24 Nov 2026). The verify-pr skill lists these names.
    repo = make_repo(tmp_path)
    prose = "".join(f"Never call {action}( outside the guard.\n" for action in ACTIONS)
    call = f"page.{ACTIONS[0]}(target)\n"
    commit(
        repo,
        "docs: x",
        {
            "docs/x.md": prose,
            ".claude/skills/x/SKILL.md": prose,
            "docs/README.MD": call,
            "docs/x.py.md": call,
            "docs/x.markdown": call,
            "docs/x.rst": call,
            "notes/x.txt": call,
        },
    )
    code, lines = run(repo, body("High"))
    assert (code, fails(lines)) == (0, [])


def test_playwright_action_in_any_other_file_outside_guard_fails(tmp_path):
    # Every file type but prose stays checked, wherever it lives: Python in
    # any case or spelling, shell, JavaScript, an extensionless script.
    repo = make_repo(tmp_path)
    call = f"page.{ACTIONS[1]}(target)\n"
    commit(
        repo,
        "docs: x",
        {
            "bin/run": "#!/usr/bin/env python3\n" + call,
            "docs/X.PY": call,
            "docs/example.md": f"{ACTIONS[1]}(\n",
            "docs/example.py": call,
            "scripts/run.sh": f'python -c "page.{ACTIONS[0]}(x)"\n',
            "tools/x.pyw": call,
            "web/x.js": f"await page.{ACTIONS[0]}(sel);\n",
        },
    )
    code, lines = run(repo, body("Medium"))
    assert code == 1
    where = "FAIL: Playwright action outside src/po_agent/mysys/guard.py:"
    assert fails(lines) == [
        f"{where} bin/run:2",
        f"{where} docs/X.PY:1",
        f"{where} docs/example.py:1",
        f"{where} scripts/run.sh:1",
        f"{where} tools/x.pyw:1",
        f"{where} web/x.js:1",
    ]


def test_live_host_and_key_name_still_fail_in_markdown(tmp_path):
    repo = make_repo(tmp_path)
    commit(
        repo,
        "docs: x",
        {
            "docs/x.md": (
                f"Open https://{LIVE_HOST}/ and {ACTIONS[0]}( it.\n"
                f"Set {KEY_NAME} first.\n"
            )
        },
    )
    code, lines = run(repo, body("Medium"))
    assert code == 1
    assert fails(lines) == [
        "FAIL: live host outside its allowed files: docs/x.md:1",
        "FAIL: Anthropic key variable outside tests/test_config_secrets.py:"
        " docs/x.md:2",
    ]


def test_live_host_outside_its_files_fails_in_any_case(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "test: x", {"tests/test_hooks_extra.py": f"H = '{LIVE_HOST}'\n"})
    commit(
        repo,
        "feat: x",
        {
            "src/po_agent/x.py": f'URL = "https://{LIVE_HOST}/index.php"\n',
            "docs/x.md": f"Open https://{LIVE_HOST.upper()}/ by hand.\n",
        },
    )
    code, lines = run(repo, body("Medium"))
    assert code == 1
    assert fails(lines) == [
        "FAIL: live host outside its allowed files: docs/x.md:1",
        "FAIL: live host outside its allowed files: src/po_agent/x.py:1",
        "FAIL: live host outside its allowed files: tests/test_hooks_extra.py:1",
    ]


def test_live_host_in_its_files_and_the_test_host_pass(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "test: x", {"tests/test_hooks.py": f'HOST = "{LIVE_HOST}"\n'})
    commit(
        repo,
        "feat: x",
        {
            "src/po_agent/core/config.py": f'LIVE_HOST = "{LIVE_HOST}"\n',
            "config/live.toml": f'base_url = "https://{LIVE_HOST}/"\n',
            ".claude/hooks/guard_bash.py": f"# {LIVE_HOST}\n",
            "src/po_agent/x.py": f'URL = "https://test-{LIVE_HOST}/"\n',
            "docs/decisions.md": "# Decisions\n\n## 11 Dec 2026, x\n",
        },
    )
    code, lines = run(repo, body("High"))
    # Only the FAILs a hook PR and an ask-first file always get (decisions,
    # 11 and 15 Dec 2026).
    joey = "FAIL: Joey merges this PR (guard, hooks or CI): .claude/hooks/guard_bash.py"
    ask = "FAIL: needs Joey's OK before the merge (ask-first file): config/live.toml"
    assert (code, fails(lines)) == (1, [joey, ask])


def test_anthropic_key_name_outside_its_test_fails(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "feat: x", {"src/po_agent/x.py": f'os.environ["{KEY_NAME}"]\n'})
    code, lines = run(repo, body("Medium"))
    assert code == 1
    assert fails(lines) == [
        "FAIL: Anthropic key variable outside tests/test_config_secrets.py:"
        " src/po_agent/x.py:1"
    ]


def test_anthropic_key_name_in_its_test_passes(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "test: x", {"tests/test_config_secrets.py": f'NAME = "{KEY_NAME}"\n'})
    assert run(repo, body("Low")) == (0, ["verify_pr: 0 fail, 0 warn"])


def test_this_script_and_its_tests_never_write_them_whole():
    for path in (SCRIPT, Path(__file__)):
        text = path.read_text(encoding="utf-8")
        assert LIVE_HOST not in text.lower()
        assert KEY_NAME not in text
        assert EM_DASH not in text


# --- rule 5: dependency files -------------------------------------------------


def test_real_client_data_fails_commit_by_commit(tmp_path):
    # scripts/real_data.py's rules, on every commit of the branch: a value
    # added and then replaced is still in the pushed history.
    repo = make_repo(tmp_path)
    postcode = 6000 + 372
    first = commit(
        repo, "test: pin", {"tests/test_x.py": f"T = 'Faketown WA {postcode}'\n"}
    )
    commit(repo, "test: fake value", {"tests/test_x.py": "T = 'Faketown WA 6999'\n"})
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == [
        f"FAIL: real client data in an added line: {first} tests/test_x.py:1:"
        " a postcode that is not a fake (use 6000, 6998 or 6999)"
    ]


def test_dependency_file_changes_warn(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "chore: deps", {"uv.lock": "x = 1\n", "pyproject.toml": "x = 1\n"})
    assert run(repo, body("Low")) == (
        0,
        [
            "WARN: dependency file changed (the PR must say Joey approved it):"
            " pyproject.toml",
            "WARN: dependency file changed (the PR must say Joey approved it): uv.lock",
            "verify_pr: 0 fail, 2 warn",
        ],
    )


# --- rule 6: the PR body ------------------------------------------------------


def test_body_without_sections_fails_each(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: x", {"docs/x.md": "x\n"})
    code, lines = run(repo, "Intent, what changed, risk and testing: all fine.\n")
    assert code == 1
    assert fails(lines) == [
        "FAIL: PR body lacks the Intent section",
        "FAIL: PR body lacks the What changed section",
        "FAIL: PR body lacks the Risk section",
        "FAIL: PR body lacks the Testing section",
    ]


def test_stated_risk_below_computed_fails(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "feat: x", {"scripts/x.py": "X = 1\n"})
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == ["FAIL: stated risk low is below the computed medium"]


def test_stated_risk_above_computed_passes(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: x", {"docs/x.md": "x\n"})
    assert run(repo, body("High")) == (0, ["verify_pr: 0 fail, 0 warn"])


def test_risk_section_without_a_level_fails(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: x", {"docs/x.md": "x\n"})
    code, lines = run(repo, body("Unclear"))
    assert code == 1
    assert fails(lines) == [
        "FAIL: the Risk section states no level (low, medium or high)"
    ]


def test_no_body_given_warns(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: x", {"docs/x.md": "x\n"})
    assert run(repo) == (
        0,
        [
            "WARN: PR body not checked (give --pr or --body-file)",
            "verify_pr: 0 fail, 1 warn",
        ],
    )


# --- rule 7: what the LLM must still look at ----------------------------------


def test_safety_sensitive_files_are_flagged_for_review(tmp_path):
    repo = make_repo(tmp_path)
    safety = (
        "src/po_agent/mysys/guard.py",
        "scripts/guard_check.py",
        ".claude/skills/x/SKILL.md",
        ".github/workflows/check.yml",
        "scripts/check.py",
        "config/test.toml",
        "docs/macmini-setup.md",
        "scripts/macmini-run.sh",
        "scripts/au.com.prompteng.po-agent.plist",
        "src/po_agent/b1/address.py",
        "scripts/risk.py",
        "scripts/verify_pr.py",
    )
    # Not flagged: a doc, and a near miss of a safety file's name.
    others = ("docs/x.md", "scripts/risk_helper.py")
    commit(repo, "chore: x", {path: "x = 1\n" for path in (*safety, *others)})
    review = "REVIEW: safety-sensitive file changed:"
    # The rule-audit FAILs on some of these are pinned below (decisions,
    # 11 Dec 2026); here only the REVIEW lines.
    code, lines = run(repo, body("High"))
    assert [line for line in lines if line.startswith("REVIEW:")] == [
        f"{review} .claude/skills/x/SKILL.md",
        f"{review} .github/workflows/check.yml",
        f"{review} config/test.toml",
        f"{review} docs/macmini-setup.md",
        f"{review} scripts/au.com.prompteng.po-agent.plist",
        f"{review} scripts/check.py",
        f"{review} scripts/guard_check.py",
        f"{review} scripts/macmini-run.sh",
        f"{review} scripts/risk.py",
        f"{review} scripts/verify_pr.py",
        f"{review} src/po_agent/b1/address.py",
        f"{review} src/po_agent/mysys/guard.py",
    ]
    assert code == 1
    assert fails(lines) == [
        "FAIL: Joey merges this PR (guard, hooks or CI): .github/workflows/check.yml",
        "FAIL: Joey merges this PR (guard, hooks or CI): scripts/guard_check.py",
        "FAIL: Joey merges this PR (guard, hooks or CI): src/po_agent/mysys/guard.py",
        "FAIL: needs Joey's OK before the merge (ask-first file):"
        " docs/macmini-setup.md",
        "FAIL: needs Joey's OK before the merge (ask-first file):"
        " scripts/macmini-run.sh",
        "FAIL: readers or address rules changed, but Testing shows no"
        " 'false PROCEED: 0' (uv run pytest tests/seam1 -s):"
        " src/po_agent/b1/address.py",
        *(
            "FAIL: run output, guard or config changed, but the PR adds no"
            f" docs/decisions.md lines: {path}"
            for path in (
                "config/test.toml",
                "scripts/guard_check.py",
                "src/po_agent/mysys/guard.py",
            )
        ),
    ]


def test_the_real_data_check_is_flagged_for_review(tmp_path):
    # A script that grades a PR (decisions, 2 Dec 2026, leaner process).
    repo = make_repo(tmp_path)
    commit(repo, "chore: x", {"scripts/real_data.py": "x = 1\n"})
    assert run(repo, body("High")) == (
        0,
        [
            "REVIEW: safety-sensitive file changed: scripts/real_data.py",
            "verify_pr: 0 fail, 0 warn",
        ],
    )


def test_over_400_lines_is_flagged_for_review(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: big", {"docs/big.md": "x\n" * 401})
    assert run(repo, body("Low")) == (
        0,
        [
            "REVIEW: 401 lines changed (over 400); consider splitting the PR",
            "verify_pr: 0 fail, 0 warn",
        ],
    )


def test_400_lines_is_not_flagged(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: big", {"docs/big.md": "x\n" * 400})
    assert run(repo, body("Low")) == (0, ["verify_pr: 0 fail, 0 warn"])


# --- "high, dormant" (decisions, 2 Dec 2026, leaner process) -------------------


def test_a_dormant_pr_may_touch_only_agent_3s_folder_tests_and_docs(tmp_path):
    repo = make_repo(tmp_path)
    commit(
        repo,
        "feat: x",
        {"src/po_agent/summit_variation/x.py": "X = 1\n", "docs/x.md": "x\n"},
    )
    commit(repo, "test: x", {"tests/test_x.py": "X = 1\n"})
    code, lines = run(repo, body("High, dormant"))
    assert code == 0, lines
    assert fails(lines) == []


def test_a_dormant_pr_on_a_never_dormant_path_fails(tmp_path):
    never = (
        "src/po_agent/mysys/variation.py",  # every MySys write
        "src/po_agent/summit/decision.py",  # an enabled client's logic
        "src/po_agent/core/run.py",  # the run controls
        "src/po_agent/core/output.py",  # shared code an enabled run reaches
        "src/po_agent/cli.py",  # where the refusal lives
        "config/clients/summit_variation.toml",  # the kill switch
        "scripts/check.py",  # a script that grades a PR
    )
    repo = make_repo(tmp_path)
    # With its decisions entry, so only the dormant rule fails (rule audit).
    decision = {"docs/decisions.md": "## 11 Dec 2026, x\n"}
    commit(repo, "feat: x", {**{path: "X = 1\n" for path in never}, **decision})
    code, lines = run(repo, body("High, dormant"))
    assert code == 1
    assert fails(lines) == [
        f"FAIL: Risk says high, dormant, but {path} is never dormant"
        " (docs/workflow.md step 6)"
        for path in sorted(never)
    ]


def test_a_high_pr_not_called_dormant_may_touch_them(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "feat: x", {"src/po_agent/mysys/variation.py": "X = 1\n"})
    code, lines = run(repo, body("High (not a dormant slice)"))
    assert code == 0, lines


def test_only_the_stated_level_says_dormant(tmp_path):
    # A Risk that states "High" and then names the dormant rule in prose is
    # not a dormant PR (PR 236's own Risk did).
    repo = make_repo(tmp_path)
    commit(repo, "feat: x", {"scripts/verify_pr.py": "X = 1\n"})
    prose = 'High** (risk.py). Until the patch, a "high, dormant" PR still waits'
    code, lines = run(repo, body(prose))
    assert fails(lines) == [], lines
    code, lines = run(repo, body("High**, dormant (both lines cited"))
    assert fails(lines) == [
        "FAIL: Risk says high, dormant, but scripts/verify_pr.py is never dormant"
        " (docs/workflow.md step 6)"
    ]


# --- rule 7: a feat or fix PR names its task ---------------------------------
# (decisions, 11 Dec 2026, workflow gates: the PR layer)

TODO = "# tasks\n\n- [ ] **7.2** Something to build\n- [x] **V.4** Done one\n"
NO_TASK = (
    "FAIL: a feat or fix PR names no task: add a Task section with a task"
    " from tasks/todo.md, or 'none: <why>'"
)
WRONG_TASK = (
    "FAIL: the Task section names no task from tasks/todo.md (or 'none: <why>')"
)


def test_a_feat_pr_without_a_task_section_fails(tmp_path):
    repo = make_repo(tmp_path, {"tasks/todo.md": TODO})
    commit(repo, "feat: x", {"src/po_agent/x.py": "X = 1\n"})
    code, lines = run(repo, body(task=None))
    assert code == 1
    assert fails(lines) == [NO_TASK]


@pytest.mark.parametrize("task", ["**7.2** Something to build", "V.4", "none: audit"])
def test_a_fix_pr_naming_a_task_passes(tmp_path, task):
    repo = make_repo(tmp_path, {"tasks/todo.md": TODO})
    commit(repo, "fix: x", {"src/po_agent/x.py": "X = 1\n"})
    code, lines = run(repo, body(task=task))
    assert fails(lines) == [], lines


@pytest.mark.parametrize("task", ["7.3", "17.2", "none", "none:", "task 7"])
def test_a_task_not_in_todo_or_a_bare_none_fails(tmp_path, task):
    repo = make_repo(tmp_path, {"tasks/todo.md": TODO})
    commit(repo, "feat: x", {"src/po_agent/x.py": "X = 1\n"})
    code, lines = run(repo, body(task=task))
    assert fails(lines) == [WRONG_TASK]


def test_a_task_added_by_the_pr_itself_counts(tmp_path):
    repo = make_repo(tmp_path, {"tasks/todo.md": TODO})
    commit(repo, "docs: add 7.3", {"tasks/todo.md": TODO + "- [ ] **7.3** New\n"})
    commit(repo, "feat: x", {"src/po_agent/x.py": "X = 1\n"})
    code, lines = run(repo, body(task="7.3"))
    assert fails(lines) == [], lines


def test_a_pr_with_no_feat_or_fix_needs_no_task(tmp_path):
    repo = make_repo(tmp_path, {"tasks/todo.md": TODO})
    commit(repo, "docs: x", {"docs/x.md": "x\n"})
    commit(repo, "chore: y", {"README.md": "y\n"})
    assert run(repo, body(task=None)) == (0, ["verify_pr: 0 fail, 0 warn"])


# --- rule-audit conversions 1-4 (decisions, 11 Dec 2026) ----------------------
# docs/rule-audit.md "Top conversions" 1-4: prose rules /verify-pr read by
# hand, now FAILs. Paths are matched after resolving `..`, `\` and case, by
# whole folder, so a look-alike name never matches and `config/../src/x.py`
# is not under config/.

GUARD = "src/po_agent/mysys/guard.py"
JOEY = "FAIL: Joey merges this PR (guard, hooks or CI): {}"
REWRITE = (
    "FAIL: the PR changes or deletes lines under tests/ that are on main, but"
    " adds no docs/decisions.md lines: {}"
)
SEAM = (
    "FAIL: readers or address rules changed, but Testing shows no"
    " 'false PROCEED: 0' (uv run pytest tests/seam1 -s): {}"
)
DECIDE = (
    "FAIL: run output, guard or config changed, but the PR adds no"
    " docs/decisions.md lines: {}"
)
DECISION = {"docs/decisions.md": "# Decisions\n\n## 11 Dec 2026, x\n"}


def load_verify_pr():
    """The script as a module, for path cases git can't put in a diff."""
    scripts = str(ROOT / "scripts")
    sys.path.insert(0, scripts)
    try:
        spec = importlib.util.spec_from_file_location("verify_pr_under_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(scripts)
    return module


def with_testing(text: str) -> str:
    return body("High").replace("check: all passed", text)


# 1. Joey merges guard, hook and CI PRs (Must never 9c).


def test_a_guard_hook_or_ci_pr_fails_as_joeys_to_merge(tmp_path):
    joeys = (
        GUARD,
        "scripts/guard_check.py",
        ".claude/hooks/guard_bash.py",
        ".claude/settings.json",
        ".claude/settings.local.json",
        ".github/workflows/check.yml",
    )
    # Look-alikes, and this PR's own script, stay the advisor's to merge.
    others = (
        "src/po_agent/mysys/guard.py.orig",
        "scripts/guard_check_old.py",
        "scripts/verify_pr.py",
        ".claude/hooks.md",
        ".claude/settings.json.bak",
        ".claude/skills/x/SKILL.md",
        ".github/workflows.md",
        ".github/workflows-old/check.yml",
    )
    repo = make_repo(tmp_path)
    files = {path: "x = 1\n" for path in (*joeys, *others)}
    commit(repo, "chore: x", {**files, **DECISION})
    code, lines = run(repo, body("High"))
    assert code == 1
    assert fails(lines) == [JOEY.format(path) for path in sorted(joeys)]


# The ask-first files (decisions, 15 Dec 2026): the hooks see only how a file is
# changed, so a Bash-run script got round their ask; the PR's diff shows that it
# was changed. The one list is the hook's own ASK_FILES.

ASK = "FAIL: needs Joey's OK before the merge (ask-first file): {}"


def hook_ask_files() -> list[str]:
    hook = ROOT / ".claude" / "hooks" / "protect_paths.py"
    return sorted(runpy.run_path(str(hook))["ASK_FILES"])


def test_every_file_the_hook_asks_about_needs_joeys_ok(tmp_path):
    asked = hook_ask_files()
    assert "docs/macmini-setup.md" in asked
    repo = make_repo(tmp_path)
    others = ("docs/macmini-setup.md.orig", "docs/old/macmini-setup.md", "docs/x.md")
    files = {path: "x = 1\n" for path in (*asked, *others)}
    commit(repo, "chore: x", {**files, **DECISION})
    code, lines = run(repo, body("High"))
    assert code == 1
    assert fails(lines) == [ASK.format(path) for path in asked]


def test_an_ask_first_file_edited_deleted_or_moved_needs_joeys_ok(tmp_path):
    moved = "a long enough text for git to call it a rename\n" * 5
    for name, change in {
        "edited": {"docs/macmini-setup.md": moved + "one more line\n"},
        "moved": {"docs/other.md": moved},
        "deleted": {},
    }.items():
        (tmp_path / name).mkdir()
        repo = make_repo(tmp_path / name, {"docs/macmini-setup.md": moved})
        if name != "edited":
            (repo / "docs/macmini-setup.md").unlink()
        commit(repo, "docs: x", change)
        code, lines = run(repo, body("Low"))
        assert (code, fails(lines)) == (1, [ASK.format("docs/macmini-setup.md")]), name


@pytest.mark.parametrize(
    ("path", "asked"),
    [
        ("docs/macmini-setup.md", True),
        ('"docs/macmini-setup.md"', True),  # git's C-quoting
        ("Docs/MacMini-Setup.md", True),  # one file on the Mac Mini's disk
        ("docs/specs/../macmini-setup.md", True),
        ("docs/macmini-setup.md/../x.md", False),
        ("docs/macmini-setup.md.orig", False),
        ("x/docs/macmini-setup.md", False),
    ],
)
def test_ask_first_paths_are_resolved_then_matched_whole(path, asked):
    assert load_verify_pr().needs_joeys_ok(path) is asked


@pytest.mark.parametrize("text", ["ASK_FILES = set()\n", "OTHER = {'docs/x.md'}\n"])
def test_a_hook_with_no_ask_first_list_stops_the_script(tmp_path, text):
    hook = tmp_path / "protect_paths.py"
    hook.write_text(text, encoding="utf-8")
    verify_pr = load_verify_pr()
    with pytest.raises(verify_pr.ToolError, match="ASK_FILES"):
        verify_pr.hook_ask_files(hook)


def test_an_ask_first_file_that_came_from_main_needs_no_ok(tmp_path):
    repo = make_repo(tmp_path, {"docs/macmini-setup.md": "old\n"})
    commit(repo, "docs: x", {"docs/x.md": "x\n"})
    git(repo, "switch", "-q", "main")
    commit(repo, "docs: setup", {"docs/macmini-setup.md": "new\n"})
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "switch", "-q", "feature")
    git(repo, "merge", "-q", "--no-edit", "main")
    assert run(repo, body("Low")) == (0, ["verify_pr: 0 fail, 0 warn"])


# 2. A rewritten test needs its decisions entry (Must never 8).


def test_a_test_commit_rewriting_or_deleting_test_lines_fails(tmp_path):
    repo = make_repo(
        tmp_path,
        {
            "tests/test_x.py": "A = 1\nB = 2\n",
            "tests/test_y.py": "Y = 1\n",
            "tests/fixtures/po.pdf": "%PDF\x00a\n",
        },
    )
    (repo / "tests/test_x.py").write_bytes(b"A = 3\nB = 2\n")
    (repo / "tests/fixtures/po.pdf").write_bytes(b"%PDF\x00b\n")
    git(repo, "rm", "-q", "tests/test_y.py")
    commit(repo, "test: rewrite", {"tests/test_new.py": "N = 1\n"})
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == [
        REWRITE.format(path)
        for path in ("tests/fixtures/po.pdf", "tests/test_x.py", "tests/test_y.py")
    ]


def test_pure_additions_under_tests_need_no_decisions_entry(tmp_path):
    repo = make_repo(tmp_path, {"tests/test_x.py": "A = 1\n"})
    commit(
        repo,
        "test: more",
        {"tests/test_x.py": "A = 1\nB = 2\n", "tests/test_z.py": "Z = 1\n"},
    )
    assert run(repo, body("Low")) == (0, ["verify_pr: 0 fail, 0 warn"])


def test_a_test_new_in_the_pr_may_change_in_a_later_test_commit(tmp_path):
    # Only lines already on main count (pr-reviewer, rule audit PR).
    repo = make_repo(tmp_path, {"tests/test_x.py": "A = 1\n"})
    commit(repo, "test: add y", {"tests/test_y.py": "Y = 1\n"})
    commit(repo, "test: fix y", {"tests/test_y.py": "Y = 2\n"})
    commit(repo, "test: x and back", {"tests/test_x.py": "A = 2\n"})
    commit(repo, "test: x back", {"tests/test_x.py": "A = 1\n"})
    assert run(repo, body("Low")) == (0, ["verify_pr: 0 fail, 0 warn"])


def test_a_rewritten_test_with_a_decisions_entry_passes(tmp_path):
    repo = make_repo(tmp_path, {"tests/test_x.py": "A = 1\n"})
    commit(repo, "test: change x", {"tests/test_x.py": "A = 2\n"})
    commit(repo, "docs: decide x", DECISION)
    assert run(repo, body("Low")) == (0, ["verify_pr: 0 fail, 0 warn"])


# 3. Readers or address rules -> the seam-1 line in Testing (Done means 2).

READERS = (
    "src/po_agent/b1/address.py",
    "src/po_agent/b1/reader_rules.py",
    "src/po_agent/b1/readers.py",
    "src/po_agent/summit/address.py",
    "src/po_agent/summit/reader_rules.py",
    "src/po_agent/summit_variation/reader_rules.py",
)
NOT_READERS = (
    "src/po_agent/b1/readers.py.orig",
    "src/po_agent/b1/readers_old.py",
    "src/po_agent/summit/address_words.py",
    "src/po_agent/summit_variation/readers.py",  # only B1's readers.py
)


def test_readers_or_address_rules_without_the_seam_line_fail(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "feat: x", {path: "X = 1\n" for path in (*READERS, *NOT_READERS)})
    seam = [SEAM.format(path) for path in READERS]
    code, lines = run(repo, body("High"))
    assert (code, fails(lines)) == (1, seam)
    # Only the Testing section counts.
    elsewhere = body("High").replace("its tests.", "its tests. false PROCEED: 0")
    code, lines = run(repo, elsewhere)
    assert (code, fails(lines)) == (1, seam)
    # No body: nothing shows the line, so it fails closed.
    code, lines = run(repo)
    assert (code, fails(lines)) == (1, seam)


def test_readers_with_the_seam_line_in_testing_pass(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "feat: x", {path: "X = 1\n" for path in READERS})
    pr_body = with_testing("check: all passed\n\nseam 1: false PROCEED: 0")
    code, lines = run(repo, pr_body)
    assert (code, fails(lines)) == (0, [])
    # docs/rule-audit.md item 3: their diff is read too.
    assert [line for line in lines if line.startswith("REVIEW:")] == [
        f"REVIEW: safety-sensitive file changed: {path}" for path in READERS
    ]


# 4. Run output, the guard or config/ -> a decisions entry (How we work).

DECIDES = (
    "config/clients/b1.toml",
    "config/test.toml",
    "scripts/guard_check.py",
    "src/po_agent/core/output.py",
    GUARD,
)
NOT_DECIDES = (
    "config_old/x.toml",
    "docs/config/x.md",
    "src/config/x.toml",
    "src/po_agent/core/output_helpers.py",
)


def test_output_guard_or_config_without_decisions_lines_fail(tmp_path):
    repo = make_repo(tmp_path, {"docs/decisions.md": "# Decisions\n"})
    # A blank line added is not an entry.
    files = {path: "x = 1\n" for path in (*DECIDES, *NOT_DECIDES)}
    commit(repo, "chore: x", {**files, "docs/decisions.md": "# Decisions\n\n"})
    code, lines = run(repo, body("High"))
    assert code == 1
    assert fails(lines) == [
        JOEY.format("scripts/guard_check.py"),
        JOEY.format(GUARD),
        *(DECIDE.format(path) for path in DECIDES),
    ]


def test_output_guard_or_config_with_decisions_lines_pass_this_rule(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "chore: x", {**{path: "x = 1\n" for path in DECIDES}, **DECISION})
    code, lines = run(repo, body("High"))
    assert fails(lines) == [
        JOEY.format("scripts/guard_check.py"),
        JOEY.format(GUARD),
    ]


def commit_raw(repo: Path, subject: str, files: dict[str, str]) -> str:
    """Commit `files` by index only, for names the disk may refuse (`"`)."""
    for rel, text in files.items():
        blob = subprocess.run(
            ["git", "-C", str(repo), "hash-object", "-w", "--stdin"],
            input=text,
            check=True,
            capture_output=True,
            text=True,
            env=git_env(),
        ).stdout.strip()
        # Git for Windows refuses such a name unless NTFS protection is off.
        git(
            repo,
            *("-c", "core.protectNTFS=false", "update-index", "--add"),
            *("--cacheinfo", f"100644,{blob},{rel}"),
        )
    git(repo, "commit", "-q", "-m", subject)
    return git(repo, "rev-parse", "HEAD")[:7]


def test_a_path_git_quotes_is_still_matched(tmp_path):
    # Without -z, git prints `".github/workflows/a\"b.yml"`, which no rule
    # matched (found before the PR opened).
    repo = make_repo(tmp_path)
    commit_raw(repo, "docs: base test", {'tests/a"b.py': "A = 1\n"})
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    commit_raw(repo, "test: rewrite", {'tests/a"b.py': "A = 2\n"})
    commit_raw(repo, "chore: x", {'.github/workflows/a"b.yml': "x = 1\n"})
    code, lines = run(repo, body("High"))
    assert code == 1
    assert fails(lines) == [
        JOEY.format('.github/workflows/a"b.yml'),
        REWRITE.format('tests/a"b.py'),
    ]


# Resolve, then match: git never puts `..`, `\` or `./` in a diff path, so
# these go straight to the script's predicates.


@pytest.mark.parametrize(
    ("path", "joey", "seam", "decide"),
    [
        ("src/po_agent/b1/../mysys/guard.py", True, False, True),
        ("./.github/workflows/x.yml", True, False, False),
        ("config\\clients\\b1.toml", False, False, True),
        ("src/po_agent/summit/../b1/readers.py", False, True, False),
        # Case-insensitive disks (the Mac Mini's) fold these onto the real
        # folders, so they match (safe side, decisions 11 Dec 2026).
        ("SRC/PO_AGENT/MYSYS/GUARD.PY", True, False, True),
        (".GitHub/Workflows/x.yml", True, False, False),
        ("Config/live.toml", False, False, True),
        # Escapes: the raw prefix matches, the resolved path doesn't.
        ("config/../src/po_agent/x.py", False, False, False),
        (".github/workflows/../x.yml", False, False, False),
        (".claude/hooks/../skills/x.md", False, False, False),
        ("src/po_agent/mysys/../guard.py", False, False, False),
        ("src/po_agent/b1/readers.py/../x.py", False, False, False),
    ],
)
def test_paths_are_resolved_then_matched_by_whole_folder(path, joey, seam, decide):
    verify_pr = load_verify_pr()
    assert (
        verify_pr.joey_merges(path),
        verify_pr.needs_seam(path),
        verify_pr.needs_decisions(path),
    ) == (joey, seam, decide)


# --- follow-ups from PR 319's review (decisions, 14 Dec 2026) -----------------
# Paths git prints C-quoted (`"a\"b.py"`, `"\303\251.py"`) are unquoted before
# they are resolved and matched; added skip and xfail markers in test files
# are reported (Must never 8). The marker names are built from parts here, so
# this file's own added lines carry none whole.

SKIP = "sk" + "ip"
XFAIL = "xf" + "ail"
REVIEW = "REVIEW: safety-sensitive file changed: {}"
MARKER_OUTSIDE = "FAIL: skip or xfail marker added outside a test: commit: {}"
MARKER_NO_ENTRY = (
    "FAIL: skip or xfail marker added in a test: commit, but the PR adds no"
    " docs/decisions.md lines: {}"
)
MARKER_REVIEW = (
    "REVIEW: skip or xfail marker added (its docs/decisions.md entry must say why): {}"
)
OUTSIDE_TEST = "FAIL: tests/ changed outside a test: commit: {}"


def reviews(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("REVIEW:")]


@pytest.mark.parametrize(
    ("path", "safety", "joey", "seam", "decide"),
    [
        # git's C-quoting: the quotes, `\"`, `\\`, `\t` and octal UTF-8 bytes.
        ('"src/po_agent/mysys/guard.py"', True, True, False, True),
        ('".claude/skills/a\\"b.md"', True, False, False, False),
        ('".github/workflows/a\\tb.yml"', True, True, False, False),
        ('"scripts/\\303\\251.plist"', True, False, False, False),
        ('"src/po_agent/b1/readers.py"', True, False, True, False),
        ('"config/live.toml"', False, False, False, True),
        ('"Scripts/Check.py"', True, False, False, False),
        # Resolved and case-folded like the rule-audit paths.
        (".Claude/skills/x.md", True, False, False, False),
        ("Scripts/Verify_PR.py", True, False, False, False),
        ("CONFIG/TEST.TOML", True, False, False, True),
        ("./scripts/check.py", True, False, False, False),
        ("scripts\\risk.py", True, False, False, False),
        ("src/po_agent/summit/../b1/address.py", True, False, True, False),
        # The other side: escapes, look-alikes and quoted non-safety files.
        ('"docs/x.md"', False, False, False, False),
        ('"config/..\\057x.md"', False, False, False, False),
        ('".claude/../x.md"', False, False, False, False),
        (".claude/../docs/x.md", False, False, False, False),
        ("scripts/check.py/../x.py", False, False, False, False),
        ("scripts/check.py.orig", False, False, False, False),
        (".claudex/skills/x.md", False, False, False, False),
        ('"scripts/check.py"x', False, False, False, False),
    ],
)
def test_paths_are_unquoted_then_resolved_then_matched(
    path, safety, joey, seam, decide
):
    verify_pr = load_verify_pr()
    assert (
        verify_pr.is_safety_sensitive(path),
        verify_pr.joey_merges(path),
        verify_pr.needs_seam(path),
        verify_pr.needs_decisions(path),
    ) == (safety, joey, seam, decide)


def test_a_safety_file_git_quotes_is_still_flagged_for_review(tmp_path):
    # Without -z, `git diff --numstat` prints `".claude/skills/a\"b.md"`,
    # which the REVIEW list missed (found in PR 319's review).
    repo = make_repo(tmp_path)
    commit_raw(
        repo,
        "chore: x",
        {
            '.claude/skills/a"b.md': "x\n",
            "scripts/a\tb.plist": "x\n",
            'docs/a"b.md': "x\n",
        },
    )
    code, lines = run(repo, body("High"))
    assert reviews(lines) == [
        REVIEW.format('.claude/skills/a"b.md'),
        REVIEW.format("scripts/a\tb.plist"),
    ]
    assert (code, fails(lines)) == (0, [])


def test_added_lines_in_a_file_git_quotes_are_still_checked(tmp_path):
    # `+++ "b/src/po_agent/a\"b.py"`: its added lines were dropped, so no
    # line rule (and no real-data rule) saw them.
    repo = make_repo(tmp_path)
    postcode = 6000 + 372
    sha = commit_raw(
        repo,
        "feat: x",
        {
            'src/po_agent/a"b.py': f"page.{ACTIONS[0]}(x)\n",
            'docs/a"b.md': f"T = 'Faketown WA {postcode}'\n",
        },
    )
    code, lines = run(repo, body("High"))
    assert code == 1
    assert fails(lines) == [
        "FAIL: Playwright action outside src/po_agent/mysys/guard.py:"
        ' src/po_agent/a"b.py:1',
        f'FAIL: real client data in an added line: {sha} docs/a"b.md:1:'
        " a postcode that is not a fake (use 6000, 6998 or 6999)",
    ]


@pytest.mark.parametrize(
    "line",
    [
        f"@pytest.mark.{SKIP}",
        f'@pytest.mark.{SKIP}(reason="later")',
        f'@pytest.mark.{SKIP}if(os.name != "nt", reason="x")',
        f"@pytest.mark.{XFAIL}",
        f"@pytest.mark.{XFAIL}(strict=True)",
        f"pytestmark = pytest.mark.{SKIP}",
        f'    pytest.{SKIP}("not here")',
        f'    pytest.{XFAIL}("later")',
        f'    pytest.import{"or"}{SKIP}("x")',
        f'    {SKIP}("x")',
        f'    {XFAIL}("x")',
        f"    marks=pytest.mark.{SKIP}(reason=expected),",
        f"@mark.{SKIP}",
        f'        self.{SKIP}Test("x")',
        f'@unittest.{SKIP}("x")',
        f"@unittest.{SKIP}If(True, 'x')",
        f"@unittest.{SKIP}Unless(False, 'x')",
        "@unittest.expected" + "Failure",
        f"    item.add_marker(pytest.mark.{XFAIL}(reason='x'))",
    ],
)
def test_skip_and_xfail_markers_are_recognised(line):
    assert load_verify_pr().SKIP_MARKER.search(line)


@pytest.mark.parametrize(
    "line",
    [
        f"def test_{SKIP}s_a_note():",
        f"    assert result.{SKIP}ped == 1",
        f'{SKIP.upper()}_REASON = "x"',
        f"    note_{SKIP}(x)",
        f"    run_{XFAIL}(x)",
        f'    args = ["--{SKIP}-x"]',
        f"    # {SKIP} this one when the pool is empty",
        f"    {SKIP}ped(x)",
    ],
)
def test_other_lines_are_not_markers(line):
    assert not load_verify_pr().SKIP_MARKER.search(line)


def marker_files(prefix: str = "tests/test_x.py") -> dict[str, str]:
    return {
        prefix: (
            "import pytest\n\n"
            f'@pytest.mark.{SKIP}(reason="flaky")\n'
            "def test_x():\n"
            f'    pytest.{XFAIL}("later")\n'
        )
    }


def test_a_marker_added_outside_a_test_commit_fails(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "docs: x", DECISION)  # an entry doesn't excuse it here
    sha = commit(repo, "chore: x", marker_files())
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == [
        OUTSIDE_TEST.format(f"{sha} tests/test_x.py"),
        MARKER_OUTSIDE.format(f"{sha} tests/test_x.py:3"),
        MARKER_OUTSIDE.format(f"{sha} tests/test_x.py:5"),
    ]


def test_a_marker_added_in_a_test_commit_without_an_entry_fails(tmp_path):
    repo = make_repo(tmp_path, {"tests/test_y.py": "def test_y():\n    pass\n"})
    sha = commit(
        repo,
        "test: x",
        {
            **marker_files(),
            "tests/conftest.py": f"MARKS = [pytest.mark.{SKIP}if(True)]\n",
            # Appended, so no line on main changes (rule 2 stays quiet).
            "tests/test_y.py": f"def test_y():\n    pass\n    {SKIP}('x')\n",
        },
    )
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == [
        MARKER_NO_ENTRY.format(f"{sha} tests/conftest.py:1"),
        MARKER_NO_ENTRY.format(f"{sha} tests/test_x.py:3"),
        MARKER_NO_ENTRY.format(f"{sha} tests/test_x.py:5"),
        MARKER_NO_ENTRY.format(f"{sha} tests/test_y.py:3"),
    ]


def test_a_marker_in_a_test_commit_with_an_entry_is_flagged_for_review(tmp_path):
    repo = make_repo(tmp_path)
    sha = commit(repo, "test: x", marker_files())
    commit(repo, "docs: why it is skipped", DECISION)
    code, lines = run(repo, body("Low"))
    assert (code, fails(lines)) == (0, [])
    assert reviews(lines) == [
        MARKER_REVIEW.format(f"{sha} tests/test_x.py:3"),
        MARKER_REVIEW.format(f"{sha} tests/test_x.py:5"),
    ]


def test_markers_outside_test_files_or_kept_lines_are_not_reported(tmp_path):
    kept = f"@pytest.mark.{SKIP}\ndef test_old():\n    pass\n"
    repo = make_repo(tmp_path, {"tests/test_old.py": kept})
    commit(
        repo,
        "test: x",
        {"tests/test_old.py": kept + "\n\ndef test_new():\n    pass\n"},
    )
    commit(
        repo,
        "feat: x",
        {
            "src/po_agent/x.py": f"def run():\n    {SKIP}('x')\n",
            "docs/x.md": f"Use pytest.mark.{SKIP} sparingly.\n",
        },
    )
    assert run(repo, body("Medium")) == (0, ["verify_pr: 0 fail, 0 warn"])


def test_a_marker_in_a_test_file_git_quotes_is_still_reported(tmp_path):
    repo = make_repo(tmp_path)
    sha = commit_raw(repo, "test: x", marker_files('tests/a"b.py'))
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == [
        MARKER_NO_ENTRY.format(f'{sha} tests/a"b.py:3'),
        MARKER_NO_ENTRY.format(f'{sha} tests/a"b.py:5'),
    ]


def test_a_name_with_a_space_loses_the_tab_git_adds_after_it(tmp_path):
    # git writes `+++ b/docs/a b.md<TAB>` for a name with a space; the tab
    # is not part of the name.
    repo = make_repo(tmp_path)
    commit(repo, "docs: x", {"docs/a b.md": f"x {EM_DASH} y\n"})
    sha = commit_raw(repo, "test: x", marker_files('tests/a "b c.py'))
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == [
        "FAIL: em dash in an added line: docs/a b.md:1",
        MARKER_NO_ENTRY.format(f'{sha} tests/a "b c.py:3'),
        MARKER_NO_ENTRY.format(f'{sha} tests/a "b c.py:5'),
    ]


def test_rule_1_sees_paths_git_quotes(tmp_path):
    # `git diff-tree --name-only` without -z prints `"tests/a\"b.py"`, which
    # rule 1 (tests only in test: commits, no src/ in one) missed.
    repo = make_repo(tmp_path)
    chore = commit_raw(repo, "chore: x", {'tests/a"b.py': "A = 1\n"})
    test = commit_raw(repo, "test: x", {'src/po_agent/a"b.py': "A = 1\n"})
    code, lines = run(repo, body("Medium"))
    assert code == 1
    assert fails(lines) == [
        OUTSIDE_TEST.format(f'{chore} tests/a"b.py'),
        f'FAIL: src/ changed in a test: commit: {test} src/po_agent/a"b.py',
    ]


# Review round (14 Dec 2026): git allows `\` in a name on Linux and macOS,
# so `tests/..\x.py` is a file in tests/, not an escape from it.


@pytest.mark.parametrize(
    ("path", "safety", "test", "decide"),
    [
        (".claude/skills/..\\..\\x.md", True, False, False),
        ("tests/..\\x.py", False, True, False),
        ("config/..\\x.toml", False, False, True),
        ('"tests/..\\\\x.py"', False, True, False),
        ("docs\\..\\x.md", False, False, False),
    ],
)
def test_a_backslash_dotdot_name_stays_in_its_folder(path, safety, test, decide):
    verify_pr = load_verify_pr()
    assert (
        verify_pr.is_safety_sensitive(path),
        verify_pr.is_test_file(path),
        verify_pr.needs_decisions(path),
    ) == (safety, test, decide)


TESTSITE = "test" + "site"
REAL_DATA = "real" + "_data"
COLLECT_IGNORE = "collect" + "_ignore"


@pytest.mark.parametrize(
    "line",
    [
        f"pytestmark = pytest.mark.{REAL_DATA}",
        f"@pytest.mark.{TESTSITE}",
        f"@pytest.mark.live_{'claude'}",
        f'    raise unittest.{SKIP.title()}Test("x")',
        f'    raise pytest.{SKIP}.Exception("x")',
        f'{COLLECT_IGNORE} = ["test_x.py"]',
        f'{COLLECT_IGNORE}_glob = ["*.py"]',
    ],
)
def test_ways_to_drop_a_test_from_the_gate_are_markers(line):
    assert load_verify_pr().SKIP_MARKER.search(line)


@pytest.mark.parametrize(
    "line",
    [
        f"def test_{REAL_DATA}_rows():",
        f"{REAL_DATA.upper()} = 1",
        f'    markers = "not {TESTSITE}"',
        f"    url = config.{TESTSITE}_url",
    ],
)
def test_names_like_the_deselect_markers_are_not_markers(line):
    assert not load_verify_pr().SKIP_MARKER.search(line)


def test_every_marker_check_deselects_counts():
    # scripts/check.py's PYTEST_MARKERS drop these from CI, as a skip would.
    text = (ROOT / "scripts" / "check.py").read_text(encoding="utf-8")
    deselected = re.search(r'PYTEST_MARKERS = "(.+?)"', text).group(1)
    names = re.findall(r"not (\w+)", deselected)
    assert names
    marker = load_verify_pr().SKIP_MARKER
    assert [name for name in names if not marker.search(f"pytest.mark.{name}")] == []


def test_a_marker_added_in_a_merge_commit_fails(tmp_path):
    # An evil merge: the resolution adds a marker no other commit has.
    repo = make_repo(tmp_path, {"tests/test_x.py": "def test_x():\n    pass\n"})
    git(repo, "switch", "-q", "main")
    commit(repo, "docs: y", {"docs/y.md": "y\n"})
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "switch", "-q", "feature")
    commit(repo, "docs: x", {"docs/x.md": "x\n"})
    git(repo, "merge", "-q", "--no-ff", "--no-commit", "origin/main")
    marked = f"@pytest.mark.{SKIP}\ndef test_x():\n    pass\n"
    (repo / "tests/test_x.py").write_bytes(marked.encode("utf-8"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Merge remote-tracking branch 'origin/main'")
    code, lines = run(repo, body("Low"))
    assert code == 1
    assert fails(lines) == [
        "FAIL: skip or xfail marker added in a merge commit: tests/test_x.py:1"
    ]
