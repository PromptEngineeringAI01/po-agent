"""Each error class declares its ALERT kind next to its exit code (task 8.2).

cli._report prints `ALERT <error.alert_kind>`; the kind must be one of the
stdout contract's `AlertKind` (core/output.py).
"""

from typing import get_args

import pytest

from po_agent.core.errors import (
    AccuracyBreach,
    ConfigError,
    GuardRefusal,
    LoginFailed,
    MorePages,
    PartialWrite,
    PoAgentError,
    RunLockStuck,
    TaskFormDiffers,
    UnexpectedScreen,
    WriteNotStarted,
    cause,
)
from po_agent.core.output import AlertKind


def _all_subclasses(cls: type) -> list[type]:
    found = []
    for sub in cls.__subclasses__():
        found += [sub, *_all_subclasses(sub)]
    return found


def test_each_error_class_declares_its_alert_kind():
    kinds = {cls: cls.alert_kind for cls in _all_subclasses(PoAgentError)}
    assert kinds == {
        UnexpectedScreen: "UNEXPECTED_SCREEN",
        MorePages: "MORE_PAGES",
        WriteNotStarted: "UNEXPECTED_SCREEN",
        # Agent 2's Base Cut form (decisions, 17 Dec 2026, the added rule)
        TaskFormDiffers: "UNEXPECTED_SCREEN",
        PartialWrite: "PARTIAL_WRITE",
        GuardRefusal: "GUARD_REFUSAL",
        LoginFailed: "LOGIN_FAILED",
        ConfigError: "CONFIG",
        RunLockStuck: "RUN_LOCK_STUCK",
        AccuracyBreach: "ACCURACY_BREACH",
    }


def test_every_alert_kind_is_in_the_stdout_contract():
    for cls in [PoAgentError, *_all_subclasses(PoAgentError)]:
        assert cls.alert_kind in get_args(AlertKind), cls.__name__


# An alert after Submit names its cause (decisions, 16 Dec 2026): one fixed
# word, never page text or another library's message.


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        # A reason the code gave stands as it is.
        (UnexpectedScreen("task not found", reason="NO_NEW_TASK"), "NO_NEW_TASK"),
        # Else the error's own fixed detail, as one word.
        (
            UnexpectedScreen("project not listed once in Choose Project"),
            "PROJECT_NOT_LISTED_ONCE_IN_CHOOSE_PROJECT",
        ),
        (PartialWrite("Solved did not read back"), "SOLVED_DID_NOT_READ_BACK"),
        # Any other error: its type only. Its message can hold page text.
        (RuntimeError("1 Sample Close Sampleville"), "RuntimeError"),
        (KeyboardInterrupt(), "KeyboardInterrupt"),
    ],
)
def test_the_cause_of_a_stop_is_one_fixed_word(error, expected):
    assert cause(error) == expected


def test_a_long_detail_still_makes_a_cause_the_alert_can_carry():
    reason = cause(UnexpectedScreen("a fixed detail that goes on and on " * 4))

    assert reason.startswith("A_FIXED_DETAIL_THAT_GOES_ON_AND_ON_A_FIXED")
    assert PartialWrite("stopped", reason=reason).reason == reason  # not redacted
