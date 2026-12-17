"""Drive each agent offline and keep the evidence (the verify-po-agent skill,
.claude/skills/verify-po-agent/SKILL.md -> Drive).

    uv run scripts/verify_drive.py b1|summit|agent3|all [--out logs/verify/<name>]

Each scenario is an existing offline end-to-end test: `cli.main` (or the
run loop) for real, the decision engine and both readers for real, MySys
faked at the driver seam (tests/fakes/mysys.py). No browser, no MySys site,
no secret: the tests set fake ones. Never seam 1's real data or seam 2's
test site: the marker filter below is always passed.

For each scenario it saves the run-output contract lines the run printed
(INFO, NOTE, ALERT, POOL, RUN_SUMMARY; core/output.py) and the test's
outcome to `<out>/<agent>-<scenario>.txt`, and a `summary.txt`. `<out>`
must resolve inside the repo's git-ignored logs/ folder. The test's own
assertions are the oracle; the saved lines are what a reviewer reads.

Exit 0 every scenario passed, 1 any failed, 2 a bad argument.
"""

import argparse
import sys
from collections.abc import Generator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
MARKERS = "not live_claude and not testsite and not real_data"
CONTRACT = ("INFO ", "NOTE ", "ALERT ", "POOL ", "RUN_SUMMARY ")

# (scenario, pytest node id) per agent. A parametrized test runs every case.
SCENARIOS: dict[str, tuple[tuple[str, str], ...]] = {
    "b1": (
        (
            "book",
            "tests/test_hold_recheck.py::"
            "test_a_booking_writes_a_booked_event_with_its_pln_task_and_internal_no",
        ),
        (
            "decide-only",
            "tests/test_run_controls_offline.py::"
            "test_the_note_cap_leaves_the_rest_for_the_next_run",
        ),
        (
            "book-another-lot",
            "tests/test_b1_address_differs.py::"
            "test_a_different_lot_is_booked_and_named_without_an_alert",
        ),
        (
            "kill-switch-return",
            "tests/test_run_controls_offline.py::"
            "test_a_kill_switch_mid_note_returns_it_in_a_fresh_context_and_exits_0",
        ),
    ),
    "summit": (
        (
            "book",
            "tests/test_summit_booking.py::"
            "test_run_client_summit_books_one_note_per_run_at_cap_1",
        ),
        (
            "decide-only",
            "tests/test_summit_decide_only.py::"
            "test_each_business_skip_is_untouched_with_its_reason_and_no_alert",
        ),
        (
            "skip-duplicate",
            "tests/test_summit_booking.py::"
            "test_a_second_note_for_a_project_booked_in_the_same_run_is_a_duplicate",
        ),
        (
            "book-base-cut-too",
            "tests/test_summit_booking.py::"
            "test_a_po_with_both_items_makes_both_tasks_and_one_note_line",
        ),
        (
            "book-base-cut-only",
            "tests/test_summit_booking.py::"
            "test_a_base_cut_only_po_books_one_task_never_held",
        ),
        (
            "base-cut-owner-mismatch",
            "tests/test_summit_booking.py::"
            "test_a_wrong_owner_is_one_alert_whether_the_booking_goes_on_or_stops",
        ),
        (
            "base-cut-form-skip",
            "tests/test_summit_booking.py::"
            "test_a_form_that_differs_before_submit_skips_only_its_note",
        ),
        (
            "base-cut-partial",
            "tests/test_summit_booking.py::"
            "test_a_stop_after_the_compaction_leaves_the_note_with_agent_2",
        ),
        (
            "stop-return-original",
            "tests/test_summit_booking.py::"
            "test_a_creator_not_in_the_select_stops_and_returns_the_note",
        ),
        (
            "stop-return-dashes",
            "tests/test_summit_booking.py::"
            "test_a_dashes_original_stopped_at_w1_goes_back_by_the_assignee_unlink",
        ),
    ),
    "agent3": (
        (
            "decide-only",
            "tests/test_summit_variation_run.py::"
            "test_decide_only_peeks_note_b_then_note_a_and_writes_nothing",
        ),
        (
            "book-case-a",
            "tests/test_summit_variation_run.py::"
            "test_case_a_books_site_classification_then_residential_each_with_its_owner",
        ),
        (
            "book-case-b",
            "tests/test_summit_variation_run.py::"
            "test_the_run_books_a_case_b_job_v1_to_v5",
        ),
        (
            "book-case-c",
            "tests/test_summit_variation_run.py::"
            "test_case_c_books_one_site_classification_variation_then_both_notes",
        ),
        (
            "stop-return-both",
            "tests/test_summit_variation_run.py::"
            "test_a_stop_before_the_first_submit_returns_both_notes",
        ),
        (
            "owner-mismatch",
            "tests/test_summit_variation_run.py::"
            "test_a_variation_owner_not_as_expected_alerts_and_the_job_still_finishes",
        ),
        (
            "older-copies-solved",
            "tests/test_summit_variation_run.py::"
            "test_a_job_sent_twice_is_booked_once_and_its_older_copies_linked_and_solved",
        ),
        (
            "older-copy-stop-v6",
            "tests/test_summit_variation_run.py::"
            "test_an_older_copy_whose_solve_fails_stays_with_agent_3_at_v6",
        ),
    ),
}


def pytest_args(nodes: list[str]) -> list[str]:
    """Serial, quiet, the offline marker filter always on; paths and rootdir
    from the repo, so the current folder doesn't matter."""
    found = [
        f"{(REPO / path).as_posix()}::{test}"
        for path, _, test in (node.partition("::") for node in nodes)
    ]
    return [
        *found,
        "--rootdir",
        str(REPO),
        "-m",
        MARKERS,
        "-q",
        "-p",
        "no:cacheprovider",
    ]


def contract_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith(CONTRACT)]


def evidence_dir(out: str, *, root: Path = REPO) -> Path:
    """`out` (relative to `root`) resolved; ValueError unless inside logs/."""
    logs = (root / "logs").resolve()
    found = (root / out).resolve()
    if not found.is_relative_to(logs):
        raise ValueError(out)
    return found


class Recorder:
    """A pytest plugin: each test's stdout, whether the test read it with
    capsys or left it to pytest's capture, and its outcome."""

    def __init__(self) -> None:
        self.out: dict[str, list[str]] = {}
        self.outcome: dict[str, str] = {}
        self.current: str | None = None

    def add(self, text: str) -> None:
        if self.current is not None:
            self.out.setdefault(self.current, []).extend(contract_lines(text))

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_protocol(self, item: pytest.Item) -> Generator[None, Any, Any]:
        self.current = item.nodeid
        self.outcome[item.nodeid] = "passed"
        try:
            return (yield)
        finally:
            self.current = None

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        # `capstdout` repeats the earlier phases' text: this phase's only.
        for _, text in report.get_sections(f"Captured stdout {report.when}"):
            self.add(text)
        if report.failed:
            self.outcome[report.nodeid] = "failed"
        elif report.skipped:
            self.outcome[report.nodeid] = "skipped"


def drive(agents: list[str], out: Path) -> int:
    recorder = Recorder()
    original = pytest.CaptureFixture.readouterr

    def readouterr(fixture: Any) -> Any:
        result = original(fixture)
        recorder.add(result.out)
        return result

    nodes = [node for agent in agents for _, node in SCENARIOS[agent]]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pytest.CaptureFixture, "readouterr", readouterr)
        code = pytest.main(pytest_args(nodes), plugins=[recorder])

    out.mkdir(parents=True, exist_ok=True)
    summary = []
    failed = int(code) != 0
    for agent in agents:
        for name, node in SCENARIOS[agent]:
            ran = sorted(n for n in recorder.outcome if n.split("[")[0] == node)
            outcomes = [recorder.outcome[n] for n in ran] or ["not run"]
            ok = all(o == "passed" for o in outcomes)
            failed = failed or not ok
            body = [f"scenario: {agent} {name}", f"test: {node}"]
            for n in ran:
                body.append(
                    f"--- {n.removeprefix(node) or '(one case)'}: {recorder.outcome[n]}"
                )
                body.extend(recorder.out.get(n, []))
            path = out / f"{agent}-{name}.txt"
            path.write_text("\n".join(body) + "\n", "utf-8")
            word = "PASS" if ok else "FAIL"
            where = path.relative_to(REPO).as_posix()
            summary.append(f"{word}  {agent} {name}  ({len(ran)} case(s)) -> {where}")
    summary.append(f"verify-drive: {'FAILED' if failed else 'all passed'}")
    (out / "summary.txt").write_text("\n".join(summary) + "\n", "utf-8")
    print("\n".join(summary))
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verify_drive.py", add_help=True)
    parser.add_argument("agent")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    if args.agent != "all" and args.agent not in SCENARIOS:
        print(f"verify-drive: unknown agent {args.agent!r} (b1, summit, agent3, all)")
        return 2
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        out = evidence_dir(args.out or f"logs/verify/{stamp}")
    except ValueError:
        print("verify-drive: --out must resolve inside logs/ (git-ignored)")
        return 2
    agents = list(SCENARIOS) if args.agent == "all" else [args.agent]
    return drive(agents, out)


if __name__ == "__main__":
    sys.exit(main())
