"""scripts/verify_drive.py: the verify-po-agent skill's Drive helper
(.claude/skills/verify-po-agent/SKILL.md). It runs chosen offline
end-to-end tests (the real run loop on tests/fakes/mysys.py) per agent and
saves their run-output contract lines as evidence under the git-ignored
logs/. These tests pin what keeps it offline and its evidence out of git:
every scenario is an existing offline test outside tests/seam2, the marker
filter is always passed, and the evidence folder must resolve inside logs/.
Values are fake.
"""

import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

# scripts/ isn't a package, so load the file directly (as tests/test_risk.py).
_spec = importlib.util.spec_from_file_location(
    "verify_drive", REPO / "scripts" / "verify_drive.py"
)
verify_drive = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify_drive)


def test_each_agent_has_a_booking_scenario_and_a_skip_or_return_scenario():
    assert set(verify_drive.SCENARIOS) == {"b1", "summit", "agent3"}
    for agent, scenarios in verify_drive.SCENARIOS.items():
        names = [name for name, _ in scenarios]
        assert any(name.startswith("book") for name in names), agent
        assert any(("skip" in name or "return" in name) for name in names), agent
        assert "decide-only" in names, agent


@pytest.mark.parametrize(
    "node",
    [node for scenarios in verify_drive.SCENARIOS.values() for _, node in scenarios],
)
def test_every_scenario_is_an_existing_offline_test(node):
    path, _, function = node.partition("::")
    assert path.startswith("tests/test_") and path.endswith(".py")
    assert "seam2" not in path and "seam1" not in path
    source = (REPO / path).read_text("utf-8")
    assert re.search(rf"^def {re.escape(function)}\(", source, re.MULTILINE)
    # No live, test-site or real-data marker on an offline scenario.
    head = source[: source.index(f"def {function}(")].splitlines()[-4:]
    assert not [line for line in head if "testsite" in line or "real_data" in line]


def test_the_pytest_arguments_always_carry_the_offline_marker_filter():
    args = verify_drive.pytest_args(["tests/test_x.py::test_y"])
    assert args[args.index("-m") + 1] == (
        "not live_claude and not testsite and not real_data"
    )
    assert "-n" not in args


def test_only_the_run_output_contract_lines_are_kept():
    text = "\n".join(
        [
            "INFO  logged in",
            "NOTE  {}",
            "ALERT UNEXPECTED_SCREEN {}",
            "POOL  {}",
            "RUN_SUMMARY {}",
            "some debug text",
            "SECRET {}",
        ]
    )
    assert verify_drive.contract_lines(text) == [
        "INFO  logged in",
        "NOTE  {}",
        "ALERT UNEXPECTED_SCREEN {}",
        "POOL  {}",
        "RUN_SUMMARY {}",
    ]


@pytest.mark.parametrize(
    "out",
    ["logs/verify/x", "logs/x/../verify/y"],
)
def test_an_evidence_folder_inside_logs_is_accepted(out, tmp_path):
    (tmp_path / "logs").mkdir()
    found = verify_drive.evidence_dir(out, root=tmp_path)
    assert found.is_relative_to((tmp_path / "logs").resolve())


@pytest.mark.parametrize(
    "out",
    ["evidence", "logs/../evidence", "logsx/verify", "tests/logs"],
)
def test_an_evidence_folder_outside_logs_is_refused(out, tmp_path):
    with pytest.raises(ValueError):
        verify_drive.evidence_dir(out, root=tmp_path)


def test_an_unknown_agent_is_exit_2_and_runs_nothing(capsys):
    assert verify_drive.main(["b2"]) == 2
    assert "unknown agent" in capsys.readouterr().out


def test_an_out_folder_outside_logs_is_exit_2(capsys):
    assert verify_drive.main(["b1", "--out", "evidence"]) == 2
    assert "inside logs/" in capsys.readouterr().out


class _Report:
    """A pytest TestReport as the Recorder reads it: `capstdout` holds every
    phase's text so far, `get_sections` only the named phase's."""

    def __init__(self, when, sections, *, failed=False, skipped=False):
        self.nodeid = "tests/test_x.py::test_y"
        self.when = when
        self.failed = failed
        self.skipped = skipped
        self._sections = sections
        self.capstdout = "".join(text for _, text in sections)

    def get_sections(self, prefix):
        return [(k, v) for k, v in self._sections if k.startswith(prefix)]


def _recorded(*reports):
    recorder = verify_drive.Recorder()
    recorder.current = "tests/test_x.py::test_y"
    recorder.outcome[recorder.current] = "passed"
    for report in reports:
        recorder.pytest_runtest_logreport(report)
    return recorder


def test_each_line_is_recorded_once_from_its_own_phase():
    setup = ("Captured stdout setup", "INFO  logged in\n")
    call = ("Captured stdout call", "NOTE  {}\n")
    recorder = _recorded(
        _Report("setup", [setup]),
        _Report("call", [setup, call]),
        _Report("teardown", [setup, call]),
    )
    assert recorder.out["tests/test_x.py::test_y"] == ["INFO  logged in", "NOTE  {}"]


@pytest.mark.parametrize("when", ["setup", "call"])
def test_a_skip_in_any_phase_is_not_a_pass(when):
    recorder = _recorded(_Report(when, [], skipped=True))
    assert recorder.outcome["tests/test_x.py::test_y"] == "skipped"


def test_the_scenarios_run_from_the_repo_whatever_the_current_folder():
    args = verify_drive.pytest_args(["tests/test_x.py::test_y"])
    assert args[args.index("--rootdir") + 1] == str(REPO)
    assert args[0] == f"{(REPO / 'tests' / 'test_x.py').as_posix()}::test_y"
