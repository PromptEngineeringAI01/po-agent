"""Tests for scripts/real_data.py, the real-client-data check on added lines
(decisions, 2 Dec 2026, process: real data checked, not only reviewed).

Each test builds a temp git repo, like tests/test_verify_pr.py, with a fake
`private/` folder beside it, and runs the script as the pre-commit hook does
(`--staged`) or as /verify-pr does (`<ref>`, every commit of the branch).

Every "private" value here is made up, and built from parts in the source
(arithmetic or joined strings), so this file never holds a value the check
itself would flag (its own shape rule, or a real value in Joey's private/).
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "real_data.py"

# Made-up "real" values, as a private/ capture would hold them.
LOT = str(5000 + 817)  # a 4-digit lot number
SHORT_LOT = str(50 + 8)  # a 2-digit lot number: counts only after "Lot"
STREET = "Quarn" + "by"
SUBURB = "Vello" + "ran"
POSTCODE = str(6000 + 372)
CLIENT_REF = str(482000 + 913)
ADDRESS = f"Lot {LOT} {STREET} Crescent, {SUBURB} WA {POSTCODE}"
STATE_POSTCODE = "WA " + POSTCODE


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


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=git_env(),
    ).stdout.strip()


def write(repo: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def commit(repo: Path, subject: str, files: dict[str, str]) -> str:
    write(repo, files)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", subject)
    return git(repo, "rev-parse", "HEAD")[:7]


def make_repo(tmp_path: Path, base: dict[str, str] | None = None) -> Path:
    """A repo whose `origin/main` is one commit, on branch `feature`; its
    `.gitignore` keeps `private/` out, as the real repo's does, and its
    README already names "Lot" and "Summit", as the real repo does."""
    repo = tmp_path / "repo"
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(repo)], check=True, env=git_env()
    )
    commit(
        repo,
        "docs: base",
        {
            ".gitignore": "private/\n",
            "README.md": "base: Lot 1, Summit Homes\n",
            **(base or {}),
        },
    )
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "switch", "-q", "-c", "feature")
    return repo


def add_private(repo: Path) -> None:
    """A private/ folder in the main checkout, as on Joey's laptop."""
    write(
        repo,
        {
            "private/fixtures/cases.toml": (
                "[[case]]\n"
                f'address = "{ADDRESS}"\n'
                f'note_title = "Summit:{CLIENT_REF} Lot {SHORT_LOT} {STREET} Rd"\n'
                'company = "Summit Homes"\n'
            ),
            # A capture: its numbers count, its words don't.
            "private/captures/test/01-note-pool.yml": (
                "- row: Assign Wombatfield\n- ref: 123456\n- ref: 4321\n- year: 2027\n"
            ),
        },
    )


def run(repo: Path, *args: str, cwd: Path | None = None) -> tuple[int, list[str]]:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd or repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=git_env(),
    )
    return result.returncode, result.stdout.splitlines()


def fails(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("real-data: FAIL:")]


def stage(repo: Path, files: dict[str, str]) -> None:
    write(repo, files)
    git(repo, "add", "--", *files)


# --- the shape rule: needs no private/ ----------------------------------------


def test_a_postcode_that_is_not_a_fake_fails_without_private(tmp_path):
    repo = make_repo(tmp_path)
    stage(
        repo,
        {
            "tests/test_a.py": (
                f'TITLE = "Lot 1 Fake Street, Faketown {STATE_POSTCODE}"\n'
                'OK = "Lot 2 Fake Street, Faketown WA 6999"\n'
                'ALSO_OK = "Faketown WA 6998, Perth WA 6000"\n'
                f'EAST = "Fakeville VIC {3000 + 141}"\n'
            )
        },
    )
    code, lines = run(repo, "--staged")
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/test_a.py:1: a postcode that is not a fake"
        " (use 6000, 6998 or 6999)",
        "real-data: FAIL: tests/test_a.py:4: a postcode that is not a fake"
        " (use 6000, 6998 or 6999)",
    ]
    assert any("private/ not found" in line for line in lines)


def test_only_added_lines_count(tmp_path):
    repo = make_repo(tmp_path, {"docs/a.md": f"old {STATE_POSTCODE}\n"})
    stage(repo, {"docs/a.md": f"old {STATE_POSTCODE}\nnew line\n"})
    code, lines = run(repo, "--staged")
    assert code == 0, lines
    assert fails(lines) == []


# --- the private-values rule: on the laptop -----------------------------------


def test_private_values_in_added_lines_fail_without_printing_them(tmp_path):
    repo = make_repo(tmp_path)
    add_private(repo)
    stage(
        repo,
        {
            "tests/test_b.py": (
                f"LOT = {LOT}\n"  # a number from private/
                f'TITLE = "lot {SHORT_LOT} somewhere"\n'  # a lot number
                f'STREET = "{STREET.upper()} CRES"\n'  # an address word, any case
                f'SUBURB = "{SUBURB}"\n'
                f"REF = '{CLIENT_REF}'\n"
            )
        },
    )
    code, lines = run(repo, "--staged")
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/test_b.py:1: a number from private/",
        "real-data: FAIL: tests/test_b.py:2: a lot number from private/",
        "real-data: FAIL: tests/test_b.py:3: an address or Note-title word"
        " from private/",
        "real-data: FAIL: tests/test_b.py:4: an address or Note-title word"
        " from private/",
        "real-data: FAIL: tests/test_b.py:5: a number from private/",
    ]
    output = "\n".join(lines)
    for value in (LOT, STREET, STREET.upper(), SUBURB, CLIENT_REF):
        assert value not in output


def test_what_does_not_count(tmp_path):
    repo = make_repo(tmp_path, {"docs/known.md": f"pln {CLIENT_REF} is public\n"})
    add_private(repo)
    stage(
        repo,
        {
            "tests/test_c.py": (
                f"ALREADY_PUBLIC = {CLIENT_REF}\n"  # in the base tree already
                f"LONGER = {LOT}0\n"  # whole digit runs only
                f"SHORT = {SHORT_LOT}\n"  # a short number counts only after "Lot"
                "FAKES = (123456, 4321, 2027)\n"  # a run, a run down, a year
                'WORD = "Wombatfield"\n'  # a capture's word: only address fields
                'COMPANY = "Summit Homes"\n'  # a field that isn't an address
            )
        },
    )
    code, lines = run(repo, "--staged")
    assert code == 0, lines
    assert fails(lines) == []


def test_a_worktree_finds_the_main_checkouts_private(tmp_path):
    repo = make_repo(tmp_path)
    add_private(repo)
    tree = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "task", str(tree), "origin/main")
    stage(tree, {"tests/test_d.py": f"LOT = {LOT}\n"})
    code, lines = run(tree, "--staged")
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/test_d.py:1: a number from private/"
    ]


def test_a_branch_is_checked_commit_by_commit(tmp_path):
    # A value added in one commit and removed in the next is still in the
    # public history once pushed (the 10.5 slip), so each commit counts.
    repo = make_repo(tmp_path)
    first = commit(repo, "test: pin a", {"tests/test_e.py": f"LOT = {LOT}\n"})
    commit(repo, "test: fake value", {"tests/test_e.py": "LOT = 1\n"})
    add_private(repo)
    code, lines = run(repo, "feature")
    assert code == 1
    assert fails(lines) == [
        f"real-data: FAIL: {first} tests/test_e.py:1: a number from private/"
    ]


def test_a_clean_branch_passes(tmp_path):
    repo = make_repo(tmp_path)
    commit(repo, "test: pin", {"tests/test_f.py": 'X = "Lot 1 Fake Street WA 6999"\n'})
    add_private(repo)
    code, lines = run(repo, "feature")
    assert code == 0, lines
    assert lines[-1] == "real-data: 0 found"


def test_private_can_be_given(tmp_path):
    repo = make_repo(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    write(elsewhere, {"fixtures/cases.toml": f'address = "{ADDRESS}"\n'})
    stage(repo, {"tests/test_g.py": f'S = "{SUBURB}"\n'})
    code, lines = run(repo, "--staged", "--private", str(elsewhere))
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/test_g.py:1: an address or Note-title word"
        " from private/"
    ]


def test_uv_lock_is_skipped(tmp_path):
    # Generated, never hand-edited: its package sizes are 4+ digit numbers
    # that can match private/ by chance (22 false hits in one PR of 60).
    repo = make_repo(tmp_path)
    add_private(repo)
    stage(repo, {"uv.lock": f"size = {LOT}\n", "tests/test_h.py": f"X = {LOT}\n"})
    code, lines = run(repo, "--staged")
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/test_h.py:1: a number from private/"
    ]


# --- review findings (10.5 process PR) ------------------------------------------


def test_a_postcode_before_the_state_fails_too(tmp_path):
    # MySys writes "Suburb 6xxx WA" as well as "Suburb WA 6xxx".
    repo = make_repo(tmp_path)
    stage(
        repo,
        {
            "tests/test_i.py": (
                f'A = "Lot 1 Fake St, Faketown {POSTCODE} WA"\n'
                'B = "Lot 1 Fake St, Sampleville 6000 WA"\n'
            )
        },
    )
    code, lines = run(repo, "--staged")
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/test_i.py:1: a postcode that is not a fake"
        " (use 6000, 6998 or 6999)",
    ]


def test_a_hash_in_uv_lock_doesnt_make_a_value_public(tmp_path):
    # uv.lock's hashes hold digit runs of every kind; a private number that
    # happens to sit inside one is still not public.
    repo = make_repo(tmp_path, {"uv.lock": f'hash = "sha256:ab{LOT}cd"\n'})
    add_private(repo)
    stage(repo, {"tests/test_j.py": f"X = {LOT}\n"})
    code, lines = run(repo, "--staged")
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/test_j.py:1: a number from private/"
    ]


def test_git_diff_prefix_settings_dont_hide_lines(tmp_path):
    # diff.mnemonicPrefix writes "+++ i/<path>", diff.noprefix "+++ <path>".
    repo = make_repo(tmp_path)
    git(repo, "config", "diff.mnemonicPrefix", "true")
    git(repo, "config", "diff.noprefix", "true")
    stage(repo, {"tests/test_k.py": f'X = "{STATE_POSTCODE}"\n'})
    code, lines = run(repo, "--staged")
    assert code == 1
    assert len(fails(lines)) == 1


def test_a_new_file_name_counts_too_and_is_masked(tmp_path):
    # The name is public once pushed; the finding masks the matched parts, so
    # the output never holds the value either.
    repo = make_repo(tmp_path)
    add_private(repo)
    stage(repo, {f"tests/fixtures/{SUBURB.lower()}_{LOT}.toml": "x = 1\n"})
    code, lines = run(repo, "--staged")
    assert code == 1
    assert fails(lines) == [
        "real-data: FAIL: tests/fixtures/***_***.toml: a number from private/"
        " (in the file name)",
        "real-data: FAIL: tests/fixtures/***_***.toml: an address or Note-title"
        " word from private/ (in the file name)",
    ]
    output = "\n".join(lines)
    assert SUBURB.lower() not in output
    assert LOT not in output
