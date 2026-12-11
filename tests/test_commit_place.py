"""Tests for scripts/commit_place.py, the commit-msg hook that keeps feat and
fix commits in a /start-task worktree (decisions, 11 Dec 2026, workflow
gates: the commit layer). Each test builds a temp repo, and for the allowed
side a linked worktree on its own branch, then runs the script as git's
commit-msg hook would: `commit_place.py <message file>`, from that checkout.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "commit_place.py"


def git_env() -> dict[str, str]:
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


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, env=git_env(), capture_output=True
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    main = tmp_path / "main"
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(main)], check=True, env=git_env()
    )
    (main / "README.md").write_text("x\n", encoding="utf-8")
    git(main, "add", "-A")
    git(main, "commit", "-q", "-m", "docs: base")
    return main


def run(cwd: Path, message: str) -> tuple[int, str]:
    msg = cwd.parent / "MSG"
    msg.write_text(message, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(msg)],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=git_env(),
    )
    return result.returncode, result.stdout + result.stderr


FEATURES = ["feat: x", "fix: y", "feat(summit): z", "fix!: w", "feat: a\n\nbody\n"]
REFUSED = "commit_place: a feat or fix commit belongs in a /start-task worktree"


@pytest.mark.parametrize("message", FEATURES)
def test_feat_or_fix_in_the_main_checkout_is_refused(repo, message):
    code, out = run(repo, message)
    assert code == 1
    assert REFUSED in out


@pytest.mark.parametrize("message", FEATURES)
def test_feat_or_fix_in_the_main_checkout_on_a_branch_is_refused(repo, message):
    git(repo, "switch", "-q", "-c", "claude/x")
    code, out = run(repo, message)
    assert code == 1
    assert REFUSED in out


@pytest.mark.parametrize("message", FEATURES)
def test_feat_or_fix_in_a_worktree_on_its_branch_passes(repo, message):
    tree = repo.parent / "tree"
    git(repo, "worktree", "add", "-q", "-b", "claude/task", str(tree))
    assert run(tree, message) == (0, "")


def test_feat_in_a_worktree_on_main_is_refused(repo):
    git(repo, "switch", "-q", "-c", "other")
    tree = repo.parent / "tree"
    git(repo, "worktree", "add", "-q", str(tree), "main")
    code, out = run(tree, "feat: x")
    assert code == 1
    assert REFUSED in out


@pytest.mark.parametrize(
    "message",
    [
        "docs: x",
        "chore: y",
        "test: z",
        "refactor: r",
        "Merge branch 'main'",
        "# feat: a comment line\ndocs: x",
        "featured: not a type",
    ],
)
def test_other_commits_pass_anywhere(repo, message):
    assert run(repo, message) == (0, "")


def test_a_message_file_not_in_utf8_is_still_read(repo):
    # PowerShell 5 may save `git commit -F` files in the ANSI code page.
    msg = repo.parent / "MSG"
    msg.write_bytes("docs: 中文說明\n".encode("cp950"))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(msg)],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=git_env(),
    )
    assert (result.returncode, result.stdout + result.stderr) == (0, "")


def test_a_bom_does_not_hide_a_feat_subject(repo):
    code, out = run(repo, "\ufefffeat: x")
    assert code == 1
    assert REFUSED in out
