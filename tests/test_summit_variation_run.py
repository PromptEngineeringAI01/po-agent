"""Agent 3's run for a job of two Notes: the peek, decide-only, the take,
the return and the Variation writes V1-V5 (tasks 10.9 and 10.10; SPEC.md
-> Agent 3: Summit variations, The peek, The take and the writes, Stops;
tasks/plan.md 10.9, 10.10; docs/decisions.md, 2 Dec 2026, Agent 3 peek,
decide-only, take and return).

The command, the run loop, Agent 3's client, its pairing, decision engine,
both PDF readers and the Variation booker's steps and stops run for real;
MySys is the offline fake (tests/fakes/mysys.py) and the clock is
replaced. Per job, read-only: Note B found again, its "Assignee:" (`---`),
Link to Project, email body and every attachment downloaded (decisions,
18 Dec 2026); Note A the same, its one PDF downloaded; the project and its
Tasks read with Agent 3's target tasks; decide.
Decide-only stops there. The run that books then takes Note B, then Note
A (each found again, "Assignee:" still as peeked, Agent 3 assigned, Link
to Project still shown), then per target task (case a: Site
Classification & Footing Details, then Residential Analysis) the recheck,
the New Variation form (Note A's PDF, then each of Note B's files, to
Client Documents), Submit, the new sub-row and detail read back and
the stage owner checked (Summit Homes Display: assigned); then Note A
Linked and Solved, Note B to Benson Hui. A
stop before the first Submit returns both Notes to `---` by the Assignee
Unlink; from the first Submit on both stay with Agent 3, ALERT
PARTIAL_WRITE. The page steps themselves are pinned on fake pages in
tests/test_variation_booker_offline.py.

Joey's answers (2 Dec 2026): Note B no longer `---`, or not found again,
at the peek or the take leaves the job untouched, nothing written; Note B's
body empty or unreadable skips the job, `NO_REQUEST_BODY`; in case a a
failure midway is the partial-write ALERT.

Joey, 14 Dec 2026: each Variation's owner comes from its original task's
Stage Table, read at the peek: the Completed By of its "Certify Analysis"
row exactly "Lalji Valani" -> "Lalji Valani"; anyone else, no such row or
blank -> "Punit Kerai". The task's Owner no longer decides. On a Summit
Homes Display job Agent 3 assigns that owner at V3; a task whose Stage
Table was not read gets no owner, `ALERT OWNER_MISMATCH` step V3, and the
job finishes. On any other Summit company the MySys admin sets it and Agent
3 only checks it (Stage Table not read: "Punit Kerai"); another owner shown
(a pool, empty, another name): nothing changed, the job finished as
booked, `ALERT OWNER_MISMATCH` step V3, exit 0; Joey sets it by hand.

Values are fake; expected values are written out from SPEC.md and the plan.
"""

import json
import re
import tempfile
from datetime import UTC, datetime, timedelta

import keyring
import pytest
from fakes.config import switched
from fakes.mysys import (
    PERSON,
    REQUEST_BODY,
    RESIDENTIAL,
    SITE_CLASSIFICATION,
    UNASSIGNED,
    VARIATION_AGENT,
    FakeMySys,
    case_a_note_a,
    case_c_note_a,
    install,
    summit_file,
    variation_lookup,
    variation_note_a,
    variation_note_b,
    variation_pdf,
    variation_rows,
)
from keyring.backends.null import Keyring as NullKeyring

from po_agent import cli
from po_agent.core import controls, secrets, trace
from po_agent.core.client import EligibleNote, Job
from po_agent.core.config import CONFIG_DIR
from po_agent.core.errors import GuardRefusal, UnexpectedScreen
from po_agent.summit_variation.client import VariationClient

MONDAY_10_PERTH = datetime(2026, 11, 30, 2, 0, tzinfo=UTC)  # in the run window
VARIATION = ["--site", "live", "--client", "summit_variation"]
DECIDE_ONLY = ["run", *VARIATION, "--decide-only"]
BOOK = ["run", *VARIATION]
NOTE_A = "500002"  # the PO: its NOTE line names it
NOTE_B = "500001"  # the AMENDED REPORT request
PO = "123456/020/03"
PLN = "pln_20001"

# The guard actions a run may take with nothing taken: logging in, My
# Notes, the Note Pool and its filters, then per Note only finding,
# opening and downloading, and the project search and opening clicks
# (SPEC.md -> Agent 3, The peek, step 4: as Summit's peek).
READ_ONLY = {
    "login_username",
    "login_password",
    "login_submit",
    "open_project_tab",
    "open_note_pool",
    "open_my_notes",
    "move_pointer_off_menu",
    "set_source_filter",
    "set_locked_filter",
    "set_pool_filter",
    "search_note_pool",
    "refresh_note_pool",
    "open_note",
    "download_attachment",
    "open_projects_subtab",
    "search_project",
    "submit_project_search",
    "open_project",
}


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Fake Agent 3 secrets, temp, logs, state and a config folder with the
    committed live profile, Summit's file (its company table) and Agent 3's
    file, `enabled` on."""
    for name in secrets.SECRET_NAMES:
        monkeypatch.delenv(f"PO_AGENT_{name.upper()}", raising=False)
    monkeypatch.setenv("PO_AGENT_MYSYS_LIVE_SUMMIT_VARIATION_USERNAME", "fake-a3-user")
    monkeypatch.setenv("PO_AGENT_MYSYS_LIVE_SUMMIT_VARIATION_PASSWORD", "fake-a3-pass")
    previous = keyring.get_keyring()
    keyring.set_keyring(NullKeyring())
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setattr(controls, "now", lambda: MONDAY_10_PERTH)
    monkeypatch.setattr(cli, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(cli, "STATE_DIR", tmp_path / "state")
    folder = tmp_path / "config"
    (folder / "clients").mkdir(parents=True)
    live = (CONFIG_DIR / "live.toml").read_text("utf-8").splitlines()
    live = [line for line in live if not line.startswith("trace_dir")]
    live.append(f'trace_dir = "{(tmp_path / "trace").as_posix()}"')
    (folder / "live.toml").write_text("\n".join(live) + "\n", "utf-8")
    summit = (CONFIG_DIR / "clients" / "summit.toml").read_text("utf-8")
    (folder / "clients" / "summit.toml").write_text(summit, "utf-8")
    variation = (CONFIG_DIR / "clients" / "summit_variation.toml").read_text("utf-8")
    (folder / "clients" / "summit_variation.toml").write_text(
        switched(variation, True), "utf-8"
    )
    monkeypatch.setattr(cli, "CONFIG_DIR", folder)
    yield monkeypatch
    keyring.set_keyring(previous)


def fake_mysys(env, tmp_path, notes, rows) -> FakeMySys:
    fake = FakeMySys(
        notes=notes,
        rows=rows,
        config_dir=tmp_path / "config",
        kill_file="clients/summit_variation.toml",
        record_actions=True,
    )
    return install(env, fake, variation=True)


def one_job(env, tmp_path, *, note_a=None, note_b=None) -> FakeMySys:
    """One job: Note A and its Note B, ten minutes apart, both `---`."""
    notes = {
        NOTE_A: note_a or variation_note_a(),
        NOTE_B: note_b or variation_note_b(),
    }
    return fake_mysys(env, tmp_path, notes, variation_rows(NOTE_A, NOTE_B))


def run_cli(capsys, argv) -> tuple[int, list[str]]:
    code = cli.main(argv)
    out = capsys.readouterr()
    assert out.err == ""
    return code, out.out.splitlines()


def notes_of(lines: list[str]) -> list[dict]:
    return [json.loads(x.removeprefix("NOTE  ")) for x in lines if x.startswith("NOTE")]


def note_line(reason: str, pln: str | None = None) -> dict:
    """Note A's NOTE line, the full PO (SPEC.md -> The separate run)."""
    return {
        "note_id": NOTE_A,
        "outcome": "untouched",
        "reason": reason,
        "field": None,
        "po_number": PO,
        "pln": pln,
        "task_id": None,
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_aud": 0.0,
    }


def alert_of(lines: list[str]) -> tuple[str, dict]:
    alerts = [line for line in lines if line.startswith("ALERT ")]
    assert len(alerts) == 1
    _, kind, body = alerts[0].split(" ", 2)
    return kind, json.loads(body)


def after_list(fake: FakeMySys) -> list[str]:
    """The fake calls from the first Note found again on."""
    first = next(i for i, c in enumerate(fake.calls) if c.startswith("find_again"))
    return fake.calls[first:]


def writes(fake: FakeMySys) -> list[str]:
    return [c for c in fake.calls if c.split()[0] in {"take", "return"}]


def actions(fake: FakeMySys) -> set[str]:
    return {action for action, _ in fake.guard.history}


# --- the peek and decide-only -------------------------------------------------------


def test_decide_only_peeks_note_b_then_note_a_and_writes_nothing(env, capsys, tmp_path):
    fake = one_job(env, tmp_path)

    code, lines = run_cli(capsys, DECIDE_ONLY)

    assert code == 0
    assert notes_of(lines) == [note_line("DECIDE_ONLY", PLN)]
    # SPEC's peek, steps 1-3: Note B's reads, its files downloaded
    # (decisions, 18 Dec 2026), then Note A's, then the project; Note A's
    # email text is not used, its PDF is.
    assert after_list(fake)[:12] == [
        f"find_again {NOTE_B}",
        f"assignee {NOTE_B}",
        f"2a {NOTE_B}",
        f"body {NOTE_B}",
        f"names {NOTE_B}",
        f"download_all {NOTE_B}",
        f"find_again {NOTE_A}",
        f"assignee {NOTE_A}",
        f"2a {NOTE_A}",
        f"names {NOTE_A}",
        f"download {NOTE_A}",
        f"lookup {NOTE_A}",
    ]
    # The project's Tasks read settles on Agent 3's target tasks.
    assert [set(t) for t in fake.targets] == [{RESIDENTIAL, SITE_CLASSIFICATION}]
    assert not writes(fake)
    assert [fake.notes[n].assignee for n in (NOTE_A, NOTE_B)] == [UNASSIGNED] * 2
    assert actions(fake) <= READ_ONLY
    assert {"open_note", "download_attachment", "open_project"} <= actions(fake)
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["client"], summary["eligible"]) == ("summit_variation", 1)


@pytest.mark.parametrize("body", ["", "unreadable"])
def test_note_b_with_no_body_skips_the_job_with_nothing_taken(
    body, env, capsys, tmp_path
):
    # Joey, 2 Dec 2026: an empty or unreadable request body is a skip, no
    # Variation. In the run that books: nothing taken, the run goes on.
    if body == "unreadable":
        note_b = variation_note_b(fail_at="body")
    else:
        note_b = variation_note_b(body="")
    fake = one_job(env, tmp_path, note_b=note_b)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [note_line("NO_REQUEST_BODY")]
    assert not writes(fake)
    assert actions(fake) <= READ_ONLY


@pytest.mark.parametrize(
    "names", [(), ("fake-PLANS.pdf", "")], ids=["none", "one-with-no-name"]
)
def test_note_b_with_no_file_to_upload_skips_the_job_with_nothing_taken(
    names, env, capsys, tmp_path
):
    # Safe side, Joey to confirm (decisions, 18 Dec 2026): no plan to
    # upload, no Variation. Nothing taken, the run goes on.
    fake = one_job(env, tmp_path, note_b=variation_note_b(names=names))

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [note_line("NO_REQUEST_ATTACHMENT")]
    assert not writes(fake)
    assert actions(fake) <= READ_ONLY


def test_a_linked_note_b_s_files_are_never_downloaded(env, capsys, tmp_path):
    fake = one_job(env, tmp_path, note_b=variation_note_b(linked=True))

    code, lines = run_cli(capsys, DECIDE_ONLY)

    assert code == 0
    assert notes_of(lines) == [note_line("NOTE_ALREADY_LINKED")]
    assert f"download_all {NOTE_B}" not in fake.calls


@pytest.mark.parametrize(
    ("note_b", "item", "reason"),
    [
        # A person picked Note B up: the job is untouched (Joey, 2 Dec 2026).
        (variation_note_b(person_takes_at="find_again#1"), "RE-", "NOTE_TAKEN"),
        # Note B left the list before the peek found it again (Joey).
        (variation_note_b(unlist_at="find_again#1"), "RE-", "NOTE_TAKEN"),
        # Not a re-certification: skipped with nothing taken.
        (variation_note_b(), "XX-", "NOT_RECERTIFICATION"),
    ],
)
def test_an_untouched_job_in_the_run_that_books_is_read_only(
    note_b, item, reason, env, capsys, tmp_path
):
    note_a = variation_note_a(pdf=variation_note_a().pdf.replace(b"RE-", item.encode()))
    fake = one_job(env, tmp_path, note_a=note_a, note_b=note_b)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [note_line(reason)]
    assert not writes(fake)
    assert fake.notes[NOTE_A].assignee == UNASSIGNED
    assert actions(fake) <= READ_ONLY


# --- the take, the Variation writes V1-V5 and the stops ----------------------------


def booked_line(task_id: str) -> dict:
    """Note A's NOTE line for a booked job: the full PO, the pln and the
    new Variation numbers (SPEC.md -> The separate run, Run output)."""
    return {**note_line(None, PLN), "outcome": "booked", "task_id": task_id}


def from_take(fake: FakeMySys) -> list[str]:
    """The fake calls from the take on (after the peek's project lookup)."""
    calls = after_list(fake)
    return calls[calls.index(f"lookup {NOTE_A}") + 1 :]


# V1-V3 for one target task, on Note A's job (SPEC.md -> The take and the
# writes): the recheck, the task's sub-rows read as V2 will read the new one
# (review of 10.10), the form, its read-back, Submit, the project reopened
# (V.4, 3 Dec 2026), the new sub-row, its detail, its stage owner read.
ONE_VARIATION = [
    f"reopen_variation {NOTE_A}",
    f"sub_rows {NOTE_A}",
    f"variation_form {NOTE_A}",
    f"creator {NOTE_A}",
    f"fill_variation {NOTE_A}",
    f"check_variation {NOTE_A}",
    f"submit_variation {NOTE_A}",
    f"reopen_after_submit {NOTE_A}",
    f"new_variation {NOTE_A}",
    f"variation_detail {NOTE_A}",
    f"check_detail {NOTE_A}",
    f"stage_owner_read {NOTE_A}",
]
# V4: Note A found again, still Agent 3's, Linked and Solved (B1's W4 and
# W5 read-backs).
NOTE_A_DONE = [
    f"find_again {NOTE_A}",
    f"assignee {NOTE_A}",
    f"link {NOTE_A}",
    f"log_count {NOTE_A}",
    f"solved {NOTE_A}",
    f"solved_log {NOTE_A}",
    f"gone {NOTE_A}",
]
# Cases a and b's V5 (Joey, 10 Dec 2026: "I need to link to the project after
# I assign to Benson for the residential analysis variation"): Note B found
# again, still Agent 3's, assigned to Benson Hui; then found again in a
# fresh window, "Assignee:" Benson Hui, Linked to the pln. Never Solved.
NOTE_B_ASSIGNED = [
    f"find_again {NOTE_B}",
    f"assignee {NOTE_B}",
    f"assign_to {NOTE_B}",
    f"find_again {NOTE_B}",
    f"assignee {NOTE_B}",
    f"link {NOTE_B}",
]
NOTES_DONE = [*NOTE_A_DONE, *NOTE_B_ASSIGNED]
# Case c's V5 (Joey, 9 Dec 2026: "admin told me to solve this. no need to
# leave it because it's site report"): Note B found again, still Agent 3's,
# Linked and Solved as V4's Note A; never assigned.
NOTE_B_SOLVED = [
    f"find_again {NOTE_B}",
    f"assignee {NOTE_B}",
    f"link {NOTE_B}",
    f"log_count {NOTE_B}",
    f"solved {NOTE_B}",
    f"solved_log {NOTE_B}",
    f"gone {NOTE_B}",
]
CASE_C_NOTES_DONE = [*NOTE_A_DONE, *NOTE_B_SOLVED]


def test_the_run_books_a_case_b_job_v1_to_v5(env, capsys, tmp_path):
    fake = one_job(env, tmp_path)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert from_take(fake) == [
        f"find_again {NOTE_B}",
        f"assignee {NOTE_B}",  # still `---`, as peeked
        f"take {NOTE_B}",
        f"2a {NOTE_B}",  # Link to Project still shown
        f"find_again {NOTE_A}",
        f"assignee {NOTE_A}",
        f"take {NOTE_A}",
        f"2a {NOTE_A}",
        *ONE_VARIATION,
        *NOTES_DONE,
        "closed",  # the run's browser, at its end
    ]
    # The form: the full PO, Note B's body, Note A's PDF (SPEC.md -> V1).
    assert fake.variation_forms == [("tsk_300002", PO, REQUEST_BODY, summit_file(PO))]
    # Residential Analysis's Stage Table not read: on Summit Homes Group its
    # Variation's owner must read Punit Kerai (Joey, 14 Dec 2026). Note B
    # to Benson Hui.
    assert fake.stage_owner_reads == ["Punit Kerai"]
    assert not [line for line in lines if line.startswith("ALERT")]
    assert "open_stage_owner" not in actions(fake)
    assert fake.assigned_users == ["Benson Hui"]
    assert fake.notes[NOTE_B].assignee == "Benson Hui"
    # Note B Linked after the assign, never Solved: only Note A is.
    assert fake.agents.count(("solved", fake.taker)) == 1
    assert not [c for c in fake.calls if c.startswith("return")]
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (1, 0)


def test_case_a_books_site_classification_then_residential_each_with_its_owner(
    env, capsys, tmp_path
):
    # Each Variation's owner read right after it (Joey, 2 Dec 2026), and
    # checked, never set (Joey, 14 Dec 2026).
    fake = one_job(env, tmp_path, note_a=case_a_note_a())

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001/tsk_400002")]
    assert from_take(fake)[8:] == [
        *ONE_VARIATION,
        *ONE_VARIATION,
        *NOTES_DONE,
        "closed",
    ]
    assert [form[0] for form in fake.variation_forms] == ["tsk_300003", "tsk_300002"]
    # Neither task's Stage Table read: Punit Kerai on both.
    assert fake.stage_owner_reads == ["Punit Kerai", "Punit Kerai"]
    assert not [line for line in lines if line.startswith("ALERT")]


def test_each_variation_gets_note_a_s_pdf_then_every_note_b_file(env, capsys, tmp_path):
    # Joey, 17-18 Dec 2026: "upload the plan to the task in the second
    # email titled Amended"; "it might be image and it still need to be
    # uploaded". Case a: on both Variations, as staff booked one by hand
    # (live, 18 Dec 2026). The files are Note B's as downloaded.
    note_b = variation_note_b(names=("fake PLANS (2).pdf", "image001.png"))
    fake = one_job(env, tmp_path, note_a=case_a_note_a(), note_b=note_b)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001/tsk_400002")]
    files = (
        (summit_file(PO), fake.notes[NOTE_A].pdf),
        ("fake PLANS (2).pdf", b"fake fake PLANS (2).pdf"),
        ("image001.png", b"fake image001.png"),
    )
    assert fake.variation_uploads == [("tsk_300003", files), ("tsk_300002", files)]


def test_case_a_expects_lalji_valani_on_the_site_classification_he_certified(
    env, capsys, tmp_path
):
    # The Site Classification task's Owner is Punit Kerai; its Certify
    # Analysis was completed by Lalji Valani: he is expected (Joey, 14 Dec
    # 2026).
    certified = {"tsk_300003": "Lalji Valani", "tsk_300002": "Fake Engineer"}
    lookup = variation_lookup("123456", case_a=True, certified_by=certified)
    fake = one_job(env, tmp_path, note_a=case_a_note_a(lookup=lookup))

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001/tsk_400002")]
    assert fake.stage_owner_reads == ["Lalji Valani", "Punit Kerai"]
    assert not [line for line in lines if line.startswith("ALERT")]


def test_case_a_expects_punit_kerai_on_a_pool_owned_site_classification_s_variation(
    env, capsys, tmp_path
):
    # A pool-owned task not certified by Lalji Valani: Punit Kerai (Joey,
    # 14 Dec 2026; replaces 8 Dec 2026's "A 留給 pool").
    pool = "Site Works Allocation Pool"
    lookup = variation_lookup("123456", case_a=True, site_owner=pool)
    fake = one_job(env, tmp_path, note_a=case_a_note_a(lookup=lookup))

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001/tsk_400002")]
    assert from_take(fake)[8:] == [
        *ONE_VARIATION,
        *ONE_VARIATION,
        *NOTES_DONE,
        "closed",
    ]
    assert fake.stage_owner_reads == ["Punit Kerai", "Punit Kerai"]


def test_case_c_books_one_site_classification_variation_then_both_notes(
    env, capsys, tmp_path
):
    # Joey, 9 Dec 2026: "i think this would be case c: create variation
    # under Site Classification & Footing Details". No Residential Analysis
    # task on the project; its Variation's owner checked (Stage Table not
    # read: Punit Kerai; Joey, 14 Dec 2026). Note B
    # Linked and Solved, left with Agent 3 (Joey, 9 Dec 2026: "admin told me
    # to solve this. no need to leave it because it's site report").
    fake = one_job(env, tmp_path, note_a=case_c_note_a())

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert from_take(fake)[8:] == [*ONE_VARIATION, *CASE_C_NOTES_DONE, "closed"]
    assert fake.variation_forms == [("tsk_300003", PO, REQUEST_BODY, summit_file(PO))]
    assert fake.stage_owner_reads == ["Punit Kerai"]
    assert fake.assigned_users == []
    assert fake.agents.count(("solved", fake.taker)) == 2
    assert fake.notes[NOTE_B].assignee == fake.taker
    assert not [c for c in fake.calls if c.split()[0].startswith("assign_to")]
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (1, 0)


def test_case_c_books_only_site_classification_beside_residential_analysis(
    env, capsys, tmp_path
):
    lookup = variation_lookup("123456", case_a=True)
    fake = one_job(env, tmp_path, note_a=case_c_note_a(lookup=lookup))

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert [form[0] for form in fake.variation_forms] == ["tsk_300003"]
    assert fake.stage_owner_reads == ["Punit Kerai"]
    assert from_take(fake)[-8:] == [*NOTE_B_SOLVED, "closed"]
    assert fake.assigned_users == []
    assert fake.notes[NOTE_B].assignee == fake.taker


def test_case_c_expects_punit_kerai_on_a_pool_owned_site_classification_s_variation(
    env, capsys, tmp_path
):
    pool = "Site Works Allocation Pool"
    lookup = variation_lookup("123456", case_a=True, site_owner=pool, residential=False)
    fake = one_job(env, tmp_path, note_a=case_c_note_a(lookup=lookup))

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    # Note B Linked and Solved, never to the pool (decisions, 9 Dec 2026).
    assert from_take(fake)[8:] == [*ONE_VARIATION, *CASE_C_NOTES_DONE, "closed"]
    assert fake.stage_owner_reads == ["Punit Kerai"]
    assert fake.assigned_users == []
    assert fake.notes[NOTE_B].assignee == fake.taker
    assert not [c for c in fake.calls if c.split()[0].startswith("assign_to")]


# --- V3: the Variation's owner (Joey, 14 Dec 2026) ----------------------------------
# Expected: "Lalji Valani" when the original task's Stage Table shows its
# "Certify Analysis" completed by exactly "Lalji Valani", else "Punit
# Kerai"; the task's Owner no longer decides. Summit Homes Display: Agent 3
# assigns it (Stage Table not read: no owner, one ALERT OWNER_MISMATCH, the
# job finishes). Any other Summit company: the MySys admin sets it, Agent 3
# only reads it (not read: "Punit Kerai"); wrong or empty: nothing changed,
# the job finished, one ALERT OWNER_MISMATCH per Variation, exit 0; Joey
# sets the owner by hand.

DISPLAY = "Summit Homes Display"  # config/clients/summit_variation.toml
STAGE_OWNER_ACTIONS = {"open_stage_owner", "select_stage_owner", "submit_stage_owner"}
# V1-V3 for one target on a Summit Homes Display job: V3 assigns the owner,
# reads nothing; with its Stage Table not read, V3 does neither.
ONE_VARIATION_ASSIGNED = [*ONE_VARIATION[:-1], f"stage_owner {NOTE_A}"]
ONE_VARIATION_UNREAD = ONE_VARIATION[:-1]


def owner_mismatch(task: str) -> str:
    """The ALERT line for one Variation whose owner isn't the expected one:
    Note A, step V3, a fixed detail naming the task, no owner name."""
    detail = f"Variation stage owner not as expected: {task}; set it by hand"
    body = {"note_id": NOTE_A, "step": "V3", "detail": detail}
    return f"ALERT OWNER_MISMATCH {json.dumps(body)}"


def display_job(env, tmp_path, *, certified_by, case_a=False) -> FakeMySys:
    """One Summit Homes Display job (title, PDF and project), its Stage
    Tables read as `certified_by` (task number -> Completed By)."""
    lookup = variation_lookup(
        "123456", case_a=case_a, company=DISPLAY, certified_by=certified_by
    )
    note_a = variation_note_a(
        pdf=variation_pdf(PO, DISPLAY, site_report=case_a), lookup=lookup
    )
    notes = {NOTE_A: note_a, NOTE_B: variation_note_b()}
    return fake_mysys(
        env, tmp_path, notes, variation_rows(NOTE_A, NOTE_B, company=DISPLAY)
    )


@pytest.mark.parametrize(
    ("completed_by", "expected"),
    [
        ("Lalji Valani", "Lalji Valani"),
        ("Fake Engineer", "Punit Kerai"),
        ("", "Punit Kerai"),  # no Certify Analysis row, or its Completed By blank
    ],
    ids=["lalji-valani", "someone-else", "nobody"],
)
def test_display_assigns_each_variation_its_certifier_s_owner(
    completed_by, expected, env, capsys, tmp_path
):
    fake = display_job(env, tmp_path, certified_by={"tsk_300002": completed_by})

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert fake.stage_owners == [expected]
    assert fake.stage_owner_reads == []
    assert not [line for line in lines if line.startswith("ALERT")]
    assert from_take(fake)[8:] == [*ONE_VARIATION_ASSIGNED, *NOTES_DONE, "closed"]
    assert STAGE_OWNER_ACTIONS <= actions(fake)


@pytest.mark.parametrize(
    ("po_company", "project_company", "assigned", "read"),
    [
        ("New Gen and EasyStart", DISPLAY, ["Lalji Valani"], []),
        (DISPLAY, "Summit New Homes", [], ["Lalji Valani"]),
    ],
    ids=["display-project", "display-po-alone"],
)
def test_different_company_names_book_by_the_project_s_own_company(
    po_company, project_company, assigned, read, env, capsys, tmp_path
):
    """Joey, 17 Dec 2026: "ignore when company names is not the same". Who
    sets the Variation's owner is the project's Company's rule."""
    lookup = variation_lookup(
        "123456",
        company=project_company,
        certified_by={"tsk_300002": "Lalji Valani"},
    )
    note_a = variation_note_a(pdf=variation_pdf(PO, po_company), lookup=lookup)
    notes = {NOTE_A: note_a, NOTE_B: variation_note_b()}
    rows = variation_rows(NOTE_A, NOTE_B, company=po_company)
    fake = fake_mysys(env, tmp_path, notes, rows)
    fake.stage_owner_shown = ["Lalji Valani"]

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert fake.stage_owners == assigned
    assert fake.stage_owner_reads == read
    assert not [line for line in lines if line.startswith("ALERT")]


def test_display_case_a_assigns_each_variation_in_write_order(env, capsys, tmp_path):
    # Site Classification first (certified by Lalji Valani), then
    # Residential Analysis (by someone else).
    certified = {"tsk_300003": "Lalji Valani", "tsk_300002": "Fake Engineer"}
    fake = display_job(env, tmp_path, certified_by=certified, case_a=True)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001/tsk_400002")]
    assert fake.stage_owners == ["Lalji Valani", "Punit Kerai"]
    assert fake.stage_owner_reads == []
    assert from_take(fake)[8:] == [
        *ONE_VARIATION_ASSIGNED,
        *ONE_VARIATION_ASSIGNED,
        *NOTES_DONE,
        "closed",
    ]


def test_display_with_its_stage_table_not_read_assigns_nothing_and_alerts(
    env, capsys, tmp_path
):
    # No certifier entry for the task: no owner assigned or read, one ALERT,
    # the job still finishes (Joey, 14 Dec 2026).
    fake = display_job(env, tmp_path, certified_by={})

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert [line for line in lines if line.startswith("ALERT")] == [
        owner_mismatch("Residential Analysis")
    ]
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert fake.stage_owners == []
    assert fake.stage_owner_reads == []
    assert from_take(fake)[8:] == [*ONE_VARIATION_UNREAD, *NOTES_DONE, "closed"]
    assert not STAGE_OWNER_ACTIONS & actions(fake)
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"], summary["exit_code"]) == (1, 0, 0)


@pytest.mark.parametrize(
    ("residential_owner", "certified_by", "expected"),
    [
        ("Benson Hui", {"tsk_300002": "Lalji Valani"}, "Lalji Valani"),
        ("Benson Hui", {"tsk_300002": "Fake Engineer"}, "Punit Kerai"),
        ("Benson Hui", None, "Punit Kerai"),
        # The task's Owner no longer decides (Joey, 14 Dec 2026).
        ("Lalji Valani", {"tsk_300002": "Fake Engineer"}, "Punit Kerai"),
    ],
    ids=["certified-by-lalji", "certified-by-another", "not-read", "owner-lalji"],
)
def test_a_variation_owner_as_expected_books_with_no_alert(
    residential_owner, certified_by, expected, env, capsys, tmp_path
):
    lookup = variation_lookup(
        "123456", residential_owner=residential_owner, certified_by=certified_by
    )
    fake = one_job(env, tmp_path, note_a=variation_note_a(lookup=lookup))
    fake.stage_owner_shown = [expected]

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert fake.stage_owner_reads == [expected]
    assert not [line for line in lines if line.startswith("ALERT")]
    # Summit Homes Group: checked only, never assigned.
    assert fake.stage_owners == []
    assert not STAGE_OWNER_ACTIONS & actions(fake)


@pytest.mark.parametrize(
    ("certified_by", "shown"),
    [
        ({"tsk_300002": "Lalji Valani"}, "Punit Kerai"),
        ({"tsk_300002": "Fake Engineer"}, "Lalji Valani"),
        (None, "Site Works Allocation Pool"),
        (None, ""),
        ({"tsk_300002": "Fake Engineer"}, "Fake Engineer"),
    ],
    ids=["lalji-s-task-shows-punit", "other", "a-pool", "empty", "the-certifier"],
)
def test_a_variation_owner_not_as_expected_alerts_and_the_job_still_finishes(
    certified_by, shown, env, capsys, tmp_path
):
    lookup = variation_lookup("123456", certified_by=certified_by)
    fake = one_job(env, tmp_path, note_a=variation_note_a(lookup=lookup))
    fake.stage_owner_shown = [shown]

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert [line for line in lines if line.startswith("ALERT")] == [
        owner_mismatch("Residential Analysis")
    ]
    assert notes_of(lines) == [booked_line("tsk_400001")]
    # Nothing pressed on the owner; V4 and V5 as for any booked job.
    assert from_take(fake)[8:] == [*ONE_VARIATION, *NOTES_DONE, "closed"]
    assert not STAGE_OWNER_ACTIONS & actions(fake)
    assert fake.notes[NOTE_B].assignee == "Benson Hui"
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"], summary["exit_code"]) == (1, 0, 0)


def test_case_a_alerts_once_per_variation_whose_owner_is_not_as_expected(
    env, capsys, tmp_path
):
    # A pool-owned Site Classification, no Stage Table read: Punit Kerai
    # expected on both.
    pool = "Site Works Allocation Pool"
    lookup = variation_lookup("123456", case_a=True, site_owner=pool)
    fake = one_job(env, tmp_path, note_a=case_a_note_a(lookup=lookup))
    fake.stage_owner_shown = [pool, "Benson Hui"]

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert [line for line in lines if line.startswith("ALERT")] == [
        owner_mismatch("Site Classification & Footing Details"),
        owner_mismatch("Residential Analysis"),
    ]
    assert notes_of(lines) == [booked_line("tsk_400001/tsk_400002")]
    assert from_take(fake)[8:] == [
        *ONE_VARIATION,
        *ONE_VARIATION,
        *NOTES_DONE,
        "closed",
    ]


def test_an_owner_mismatch_still_alerts_when_the_job_then_stops(env, capsys, tmp_path):
    # Case a: the first Variation's owner is wrong, then the second's
    # read-back fails after its Submit: both ALERTs, the owner's first.
    note_a = case_a_note_a(fail_at="check_detail#2")
    fake = one_job(env, tmp_path, note_a=note_a)
    fake.stage_owner_shown = ["Lalji Valani"]

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    alerts = [line for line in lines if line.startswith("ALERT")]
    assert alerts[0] == owner_mismatch("Site Classification & Footing Details")
    assert [line.split()[1] for line in alerts] == ["OWNER_MISMATCH", "PARTIAL_WRITE"]
    assert [fake.notes[n].assignee for n in (NOTE_A, NOTE_B)] == [VARIATION_AGENT] * 2


@pytest.mark.parametrize(
    "stop",
    [
        # The second Variation's recheck finds its task changed.
        {"recheck_changed_at": "reopen_variation#2"},
        # The second form's Creator default is not the task's Task Creator.
        {"form_creator_at": "creator#2"},
        # The second form's read-back fails.
        {"fail_at": "check_variation#2"},
        # The second Variation's stage owner read fails: after its Submit.
        {"fail_at": "stage_owner_read#2", "submits": 2},
    ],
)
def test_case_a_s_second_variation_failing_is_a_partial_write_both_notes_kept(
    stop, env, capsys, tmp_path
):
    # From the first Submit on: B1's partial-write rule, both Notes stay
    # with Agent 3, no return, nothing linked (SPEC.md -> Stops).
    note_a = case_a_note_a(fail_at=stop.get("fail_at"))
    fake = one_job(env, tmp_path, note_a=note_a)
    fake.recheck_changed_at = stop.get("recheck_changed_at")
    if "form_creator_at" in stop:
        fake.form_creator_at = stop["form_creator_at"]
        fake.form_creator = "Same as Task Creator"

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"]) == ("PARTIAL_WRITE", NOTE_A)
    assert [c for c in fake.calls if c.startswith("submit_variation")] == [
        f"submit_variation {NOTE_A}"
    ] * stop.get("submits", 1)
    assert [fake.notes[n].assignee for n in (NOTE_A, NOTE_B)] == [VARIATION_AGENT] * 2
    assert not [c for c in fake.calls if c.split()[0] in {"return", "link"}]
    assert notes_of(lines) == []
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (0, 1)


@pytest.mark.parametrize(
    ("stop", "reason"),
    [
        # The Creator default is not the task's Task Creator (SPEC.md -> V1).
        ({"form_creator": "Same as Task Creator"}, "CREATOR_UNKNOWN"),
        ({"form_creator": "Fake Other Creator"}, "CREATOR_UNKNOWN"),
        # The recheck finds the task changed since the peek.
        ({"recheck_changed_at": "reopen_variation#1"}, None),
        # A read-back before the first Submit fails.
        ({"fail_at": "check_variation"}, None),
    ],
)
def test_a_stop_before_the_first_submit_returns_both_notes(
    stop, reason, env, capsys, tmp_path
):
    note_a = variation_note_a(fail_at=stop.get("fail_at"))
    fake = one_job(env, tmp_path, note_a=note_a)
    fake.form_creator = stop.get("form_creator")
    fake.recheck_changed_at = stop.get("recheck_changed_at")

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"]) == ("UNEXPECTED_SCREEN", NOTE_A)
    assert "step=V1" in alert["detail"]
    if reason:
        assert f"reason={reason}" in alert["detail"]
    assert not [c for c in fake.calls if c.startswith("submit_variation")]
    assert sorted(c for c in fake.calls if c.startswith("return")) == [
        f"return {NOTE_B}",
        f"return {NOTE_A}",
    ]
    assert "unlink_assignee" in actions(fake)
    assert [fake.notes[n].assignee for n in (NOTE_A, NOTE_B)] == [UNASSIGNED] * 2


def test_a_recheck_change_opens_no_form(env, capsys, tmp_path):
    fake = one_job(env, tmp_path)
    fake.recheck_changed_at = "reopen_variation"

    run_cli(capsys, BOOK)

    assert not [c for c in fake.calls if c.startswith("variation_form")]


@pytest.mark.parametrize(
    ("kill_at", "code", "kept"),
    [
        # Before the first Submit: KillSwitch, both returned, exit 0.
        ("fill_variation", 0, UNASSIGNED),
        # After it: a partial write, both stay with Agent 3.
        ("new_variation", 1, VARIATION_AGENT),
    ],
)
def test_the_kill_switch_mid_job(kill_at, code, kept, env, capsys, tmp_path):
    fake = one_job(env, tmp_path, note_a=variation_note_a(kill_at=kill_at))

    got, lines = run_cli(capsys, BOOK)

    assert got == code
    assert [fake.notes[n].assignee for n in (NOTE_A, NOTE_B)] == [kept] * 2
    if code == 0:
        assert "INFO  kill switch on: run stopped" in lines
        assert not [c for c in fake.calls if c.startswith("submit_variation")]
    else:
        assert alert_of(lines)[0] == "PARTIAL_WRITE"
        stopped = {"link", "stage_owner_read"}
        assert not [c for c in fake.calls if c.split()[0] in stopped]


@pytest.mark.parametrize(
    ("taken", "not_done"),
    [
        # A person takes Note A before V4: it is never linked or solved.
        ({NOTE_A: "find_again#3"}, {"link", "solved", "assign_to"}),
        # A person takes Note B before V5: it is never assigned.
        ({NOTE_B: "find_again#3"}, {"assign_to"}),
    ],
)
def test_a_note_a_person_takes_after_the_variations_is_left_partial(
    taken, not_done, env, capsys, tmp_path
):
    ((note_id, at),) = taken.items()
    notes = {
        NOTE_A: variation_note_a(person_takes_at=at if note_id == NOTE_A else None),
        NOTE_B: variation_note_b(person_takes_at=at if note_id == NOTE_B else None),
    }
    fake = fake_mysys(env, tmp_path, notes, variation_rows(NOTE_A, NOTE_B))

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    assert alert_of(lines)[0] == "PARTIAL_WRITE"
    assert fake.notes[note_id].assignee == PERSON
    assert not [c for c in fake.calls if c.split()[0] in not_done | {"return"}]


def test_case_c_s_note_b_a_person_takes_before_v5_is_never_linked_or_solved(
    env, capsys, tmp_path
):
    # V5 finds Note B again first: "Assignee:" not Agent 3 -> nothing on it.
    notes = {
        NOTE_A: case_c_note_a(),
        NOTE_B: variation_note_b(person_takes_at="find_again#3"),
    }
    fake = fake_mysys(env, tmp_path, notes, variation_rows(NOTE_A, NOTE_B))

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    kind, alert = alert_of(lines)
    assert (kind, alert.get("step")) == ("PARTIAL_WRITE", "V5")
    assert f"gone {NOTE_A}" in fake.calls  # V4 finished: Note A Solved
    assert fake.notes[NOTE_B].assignee == PERSON
    on_b = [c.split()[0] for c in fake.calls if c.endswith(f" {NOTE_B}")]
    assert not {"link", "solved", "assign_to", "return"} & set(on_b)


def test_note_b_moved_after_the_assign_is_never_linked(env, capsys, tmp_path):
    # Joey, 10 Dec 2026: Link to Project after the assign to Benson Hui. The
    # link's fresh window reads "Assignee:" first: not Benson Hui -> nothing
    # pressed on it, PARTIAL_WRITE at V5 (Note A already Solved at V4).
    fake = one_job(
        env, tmp_path, note_b=variation_note_b(person_takes_at="find_again#4")
    )

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    kind, alert = alert_of(lines)
    assert (kind, alert.get("step")) == ("PARTIAL_WRITE", "V5")
    assert f"gone {NOTE_A}" in fake.calls
    assert fake.assigned_users == ["Benson Hui"]
    assert fake.notes[NOTE_B].assignee == PERSON
    on_b = [c.split()[0] for c in fake.calls if c.endswith(f" {NOTE_B}")]
    assert not {"link", "solved", "return"} & set(on_b)


@pytest.mark.parametrize(
    ("fail_with", "expected"),
    [
        (UnexpectedScreen, "PARTIAL_WRITE"),  # no Choose Project, no read-back
        (GuardRefusal, "GUARD_REFUSAL"),  # no Link to Project button
    ],
)
def test_note_b_s_link_failing_after_the_assign_stops_at_v5(
    fail_with, expected, env, capsys, tmp_path
):
    # Link to Project on a Note held by another user is not mapped
    # (screen-map row 20 maps it on the agent's Note): if it fails or does
    # not read back, the ALERT at V5 (a missing button is the guard's
    # refusal), Note B left with Benson Hui, never Solved, never returned.
    note_b = variation_note_b(fail_at="link", fail_with=fail_with)
    fake = one_job(env, tmp_path, note_b=note_b)

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    kind, alert = alert_of(lines)
    assert (kind, alert.get("step")) == (expected, "V5")
    assert fake.notes[NOTE_B].assignee == "Benson Hui"
    assert fake.agents.count(("solved", fake.taker)) == 1  # Note A only
    on_b = [c.split()[0] for c in fake.calls if c.endswith(f" {NOTE_B}")]
    assert "return" not in on_b


@pytest.mark.parametrize(
    "changed",
    [
        # Note B a person took between the peek and the take.
        variation_note_b(person_takes_at="find_again#2"),
        # Note B gone from the list by the take (Joey, 2 Dec 2026).
        variation_note_b(unlist_at="find_again#2"),
    ],
)
def test_a_note_b_changed_by_the_take_leaves_the_job_untouched(
    changed, env, capsys, tmp_path
):
    fake = one_job(env, tmp_path, note_b=changed)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [note_line("NOTE_TAKEN")]
    assert not writes(fake)
    assert fake.notes[NOTE_A].assignee == UNASSIGNED


def test_a_note_a_taken_by_a_person_at_the_take_returns_note_b(env, capsys, tmp_path):
    # Note B already taken: the take refuses Note A and gives Note B back.
    note_a = variation_note_a(person_takes_at="find_again#2")
    fake = one_job(env, tmp_path, note_a=note_a)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [note_line("NOTE_TAKEN")]
    assert fake.notes[NOTE_A].taken == 0
    assert fake.notes[NOTE_A].assignee == PERSON
    assert fake.notes[NOTE_B].taken == 1
    assert fake.notes[NOTE_B].assignee == UNASSIGNED
    assert [c for c in fake.calls if c.startswith("return")] == [f"return {NOTE_B}"]


def test_a_note_a_gone_from_the_list_at_the_take_returns_note_b(env, capsys, tmp_path):
    # Note B already taken: Note A is not found again, so Note B goes back.
    note_a = variation_note_a(unlist_at="find_again#2")
    fake = one_job(env, tmp_path, note_a=note_a)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [note_line("NOTE_TAKEN")]
    assert fake.notes[NOTE_A].taken == 0
    assert fake.notes[NOTE_B].taken == 1
    assert fake.notes[NOTE_B].assignee == UNASSIGNED
    assert [c for c in fake.calls if c.startswith("return")] == [f"return {NOTE_B}"]


def test_the_kill_switch_read_before_the_take_takes_nothing(env, capsys, tmp_path):
    fake = one_job(env, tmp_path, note_a=variation_note_a(kill_at="lookup"))

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert "INFO  kill switch on: run stopped" in lines
    assert not writes(fake)


def test_notes_not_returned_stay_with_agent_3_with_an_alert(env, capsys, tmp_path):
    # A stop before the first Submit (the form's Creator default not the
    # task's) whose returns fail. The stale-Note stop then holds every
    # later Agent 3 run (SPEC.md -> Agent 3, The separate run).
    fake = one_job(env, tmp_path)
    fake.form_creator = "Same as Task Creator"
    fake.fail_return = True

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"]) == ("UNEXPECTED_SCREEN", NOTE_A)
    assert alert["detail"].startswith("run stopped; Note not returned")
    assert [fake.notes[n].assignee for n in (NOTE_A, NOTE_B)] == [VARIATION_AGENT] * 2


# --- the run loop: jobs, not Notes --------------------------------------------------


def test_the_peek_cap_counts_jobs_and_names_them(env, capsys, tmp_path):
    # Its own cap of 5 jobs (10 Notes), not the committed one, which page 1's
    # 50 rows never reach (decisions, 15 Dec 2026, Agent 3 cap raise).
    file = tmp_path / "config" / "clients" / "summit_variation.toml"
    text, count = re.subn(
        r"(?m)^max_peeks_per_run = \d+",
        "max_peeks_per_run = 5",
        file.read_text("utf-8"),
    )
    assert count == 1
    file.write_text(text, "utf-8")
    notes, rows = {}, []
    for job in range(6):
        ref = f"12345{job}"
        po = f"{ref}/020/03"
        a, b = f"5100{job}2", f"5100{job}1"
        notes[a] = variation_note_a(po)
        notes[b] = variation_note_b(ref)
        rows += variation_rows(a, b, po=po, sent=f"1 Dec 2026 09:0{job}")
    fake = fake_mysys(env, tmp_path, notes, tuple(rows))

    code, lines = run_cli(capsys, DECIDE_ONLY)

    assert code == 0
    assert len(notes_of(lines)) == 5
    assert "INFO  run cap reached: 1 jobs left for the next run" in lines
    assert len([c for c in fake.calls if c.startswith("find_again")]) == 10


# Two eligible pairs on one list, the second job's Notes, PO and project its
# own (decisions, 15 Dec 2026, Agent 3 cap raise). The first job is the newest.
NOTE_A2 = "500012"
NOTE_B2 = "500011"
PO2 = "654321/020/01"


def two_jobs(env, tmp_path, *, first=None, **second) -> FakeMySys:
    """The usual case-b job and an older case-a job for another project, whose
    Note A takes `second`'s changes; `first`: the newest job's Note A."""
    older = case_a_note_a(
        PO2,
        lookup=variation_lookup("654321", pln="pln_20002", case_a=True),
        **second,
    )
    notes = {
        NOTE_A2: older,
        NOTE_B2: variation_note_b("654321", body="Fake second request"),
        NOTE_A: first or variation_note_a(),
        NOTE_B: variation_note_b(),
    }
    rows = (
        *variation_rows(
            NOTE_A2,
            NOTE_B2,
            po=PO2,
            sent="1 Dec 2026 08:00",
            requested="1 Dec 2026 08:10",
        ),
        *variation_rows(NOTE_A, NOTE_B),
    )
    return fake_mysys(env, tmp_path, notes, rows)


def test_one_run_books_every_eligible_pair_at_the_committed_caps(env, capsys, tmp_path):
    # Joey, 15 Dec 2026: "make sure all the tasks are created when the notes
    # arrive on that day".
    fake = two_jobs(env, tmp_path)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    second = {
        **booked_line("tsk_400002/tsk_400003"),
        "note_id": NOTE_A2,
        "po_number": PO2,
        "pln": "pln_20002",
    }
    assert notes_of(lines) == [booked_line("tsk_400001"), second]
    assert not [x for x in lines if x.startswith(("ALERT", "INFO  run cap"))]
    # Each Variation carries its own job's PO, request text and PDF.
    request = "Fake second request"
    assert fake.variation_forms == [
        ("tsk_300002", PO, REQUEST_BODY, summit_file(PO)),
        ("tsk_300003", PO2, request, summit_file(PO2)),
        ("tsk_300002", PO2, request, summit_file(PO2)),
    ]
    # The second job is opened only once the first is finished.
    calls = after_list(fake)
    last_of_first = max(
        i for i, c in enumerate(calls) if c.split()[-1] in (NOTE_A, NOTE_B)
    )
    assert calls.index(f"find_again {NOTE_B2}") > last_of_first
    assert writes(fake) == [
        f"take {NOTE_B}",
        f"take {NOTE_A}",
        f"take {NOTE_B2}",
        f"take {NOTE_A2}",
    ]
    assert fake.assigned_users == ["Benson Hui", "Benson Hui"]
    assert [fake.notes[n].assignee for n in (NOTE_B, NOTE_B2)] == ["Benson Hui"] * 2
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["eligible"], summary["booked"]) == (2, 2)
    assert (summary["skipped"], summary["partial"]) == (0, 0)


def test_two_copies_of_a_po_in_one_minute_are_booked_once_over_two_runs(
    env, capsys, tmp_path
):
    # Joey, 15 Dec 2026: the higher Note ID is the second one, the one booked;
    # the lower one is Linked and Solved after it, and never booked, even if
    # a later run lists it again.
    lower, higher = NOTE_A, "500003"
    low_row, request_row = variation_rows(lower, NOTE_B)
    high_row, _ = variation_rows(higher, NOTE_B)
    notes = {
        lower: variation_note_a(),
        higher: variation_note_a(),
        NOTE_B: variation_note_b(),
    }
    fake = fake_mysys(env, tmp_path, notes, (low_row, high_row, request_row))

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [{**booked_line("tsk_400001"), "note_id": higher}]
    assert writes(fake) == [f"take {NOTE_B}", f"take {higher}", f"take {lower}"]
    assert solved_copies(lines) == [solved_line(lower)]
    assert fake.calls[-2:] == [f"gone {lower}", "closed"]

    fake.rows = (low_row,)
    calls = len(fake.calls)
    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == []
    assert len(fake.variation_forms) == 1
    assert not [call for call in fake.calls[calls:] if call.endswith(f" {lower}")]


def pool_after(fake: FakeMySys) -> None:
    """The Note Pool as the next run lists it: a Note the run took is no
    longer Unlocked and Pending (screen-map row 31), so its row is gone."""
    fake.rows = tuple(
        row for row in fake.rows if fake.notes[row.note_id].assignee == UNASSIGNED
    )


def job_sent_again(env, tmp_path, *, sent: str, requested: str) -> FakeMySys:
    """The usual job, and the same PO and client ref in a second, older pair
    (NOTE_A2, NOTE_B2) sent at the times given."""
    notes = {
        NOTE_A2: variation_note_a(),
        NOTE_B2: variation_note_b(),
        NOTE_A: variation_note_a(),
        NOTE_B: variation_note_b(),
    }
    rows = (
        *variation_rows(NOTE_A2, NOTE_B2, sent=sent, requested=requested),
        *variation_rows(NOTE_A, NOTE_B),
    )
    return fake_mysys(env, tmp_path, notes, rows)


SENT_TWICE = {"sent": "1 Dec 2026 08:00", "requested": "1 Dec 2026 08:10"}


def superseded(tmp_path) -> list[str]:
    """The Note IDs the trace remembers as older copies."""
    events = [
        json.loads(line)
        for path in (tmp_path / "trace").glob("*.jsonl")
        for line in path.read_text("utf-8").splitlines()
    ]
    return sorted(e["note_id"] for e in events if e["name"] == "superseded")


def copy_read(note_id: str, *what: str) -> list[str]:
    """V6's read of one older copy: still free, then what tells it apart."""
    return [f"{step} {note_id}" for step in ("find_again", "assignee", "2a", *what)]


def copy_done(note_id: str) -> list[str]:
    """V6 on one older copy: still free, taken, Linked, Solved."""
    steps = ("find_again", "assignee", "2a", "take", "2a", "find_again", "assignee")
    solved = ("link", "log_count", "solved", "solved_log", "gone")
    return [f"{step} {note_id}" for step in (*steps, *solved)]


def solved_line(note_id: str) -> str:
    return f'INFO  older copy linked and solved: {{"note_ids": ["{note_id}"]}}'


def solved_copies(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("INFO  older copy linked")]


def test_a_job_sent_twice_is_booked_once_and_its_older_copies_linked_and_solved(
    env, capsys, tmp_path
):
    # Joey, 15 Dec 2026: "book the note with newer one", "the duplicated note
    # can be linked to project and solved". Both are read and compared first.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)

    code, lines = run_cli(capsys, BOOK)
    pool_after(fake)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert "INFO  older copies ignored from now on: 2" in lines
    assert solved_copies(lines) == [solved_line(NOTE_B2), solved_line(NOTE_A2)]
    done = [
        *copy_read(NOTE_B2, "body", "names"),
        *copy_read(NOTE_A2, "download"),
        *copy_done(NOTE_B2),
        *copy_done(NOTE_A2),
    ]
    assert fake.calls[-len(done) - 1 :] == [*done, "closed"]
    assert len(fake.variation_forms) == 1
    assert fake.assigned_users == ["Benson Hui"]  # the latest request only
    assert fake.rows == ()


def held_by_jane(fake: FakeMySys, *note_ids: str) -> None:
    for note_id in note_ids:
        fake.notes[note_id].assignee = "Jane"


def test_an_older_copy_a_person_has_is_left_and_ignored_for_good(env, capsys, tmp_path):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    held_by_jane(fake, NOTE_A2, NOTE_B2)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert solved_copies(lines) == []
    assert writes(fake) == [f"take {NOTE_B}", f"take {NOTE_A}"]

    for note_id in (NOTE_A2, NOTE_B2):  # given back
        fake.notes[note_id].assignee = UNASSIGNED
    pool_after(fake)
    assert [row.note_id for row in fake.rows] == [NOTE_A2, NOTE_B2]
    # Days 91 and 182: the trace file with the marks is cleaned up (90 days),
    # and a long pause between two runs is the same.
    ignored = f'INFO  older copies ignored, in the pool: {{"note_ids": ["{NOTE_A2}", '
    for days in (0.04, 1, 60, 91, 182, 400):
        later = timedelta(days=days)
        env.setattr(controls, "now", lambda later=later: MONDAY_10_PERTH + later)
        code, lines = run_cli(capsys, BOOK)

        assert code == 0
        assert notes_of(lines) == []
        assert f'{ignored}"{NOTE_B2}"]}}' in lines
        summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
        assert (summary["seen"], summary["eligible"]) == (2, 0)

    assert len(fake.variation_forms) == 1


def linked_by_a_person(fake: FakeMySys, note_id: str) -> None:
    fake.notes[note_id].linked = True


@pytest.mark.parametrize("copy", [NOTE_A2, NOTE_B2])
@pytest.mark.parametrize("touched", [held_by_jane, linked_by_a_person])
def test_one_older_copy_not_free_leaves_them_all(touched, copy, env, capsys, tmp_path):
    # It was not compared, so the other is not known to be a duplicate.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    touched(fake, copy)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert solved_copies(lines) == []
    assert writes(fake) == [f"take {NOTE_B}", f"take {NOTE_A}"]


OTHER_PO_PDF = variation_pdf(PO, site_report=True)


@pytest.mark.parametrize(
    ("note_id", "other", "reason"),
    [
        (NOTE_B2, {"body": "Please also amend the slab."}, "OTHER_REQUEST"),
        (NOTE_B2, {"body": ""}, "OTHER_REQUEST"),  # or none that can be read
        (NOTE_B2, {"names": ("marked up plan.pdf",)}, "OTHER_REQUEST"),
        (NOTE_A2, {"pdf": OTHER_PO_PDF}, "OTHER_PDF"),
        (NOTE_A2, {"pdf": b"not a PDF"}, "OTHER_PDF"),
        (NOTE_A2, {"names": ()}, "OTHER_PDF"),
        (NOTE_A2, {"fail_at": "download"}, "OTHER_PDF"),
    ],
)
def test_an_older_note_that_is_not_the_same_is_left_with_a_line(
    note_id, other, reason, env, capsys, tmp_path
):
    # The same PO number or title, but not the same content: a person looks,
    # and neither older Note is taken.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    make = variation_note_a if note_id == NOTE_A2 else variation_note_b
    fake.notes[note_id] = make(**other)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    first, second = notes_of(lines)
    assert first == booked_line("tsk_400001")
    assert (second["note_id"], second["outcome"], second["reason"]) == (
        note_id,
        "untouched",
        reason,
    )
    assert solved_copies(lines) == []
    assert writes(fake) == [f"take {NOTE_B}", f"take {NOTE_A}"]


def test_a_po_pdf_saved_again_with_the_same_text_is_a_duplicate(env, capsys, tmp_path):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    again = variation_pdf(PO) + b"\n% saved again\n"
    fake.notes[NOTE_A2] = variation_note_a(pdf=again)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert solved_copies(lines) == [solved_line(NOTE_B2), solved_line(NOTE_A2)]


def test_an_older_copy_a_person_takes_after_the_read_is_left(env, capsys, tmp_path):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B2] = variation_note_b(person_takes_at="find_again#2")

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert solved_copies(lines) == []
    assert writes(fake) == [f"take {NOTE_B}", f"take {NOTE_A}"]


def test_an_older_copy_whose_take_fails_goes_back_and_the_job_stays_booked(
    env, capsys, tmp_path
):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B2] = variation_note_b(fail_at="2a#3")

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    assert notes_of(lines) == [booked_line("tsk_400001")]
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"]) == ("UNEXPECTED_SCREEN", NOTE_B2)
    assert [c for c in fake.calls if c.startswith("return")] == [f"return {NOTE_B2}"]
    assert fake.notes[NOTE_B2].assignee == UNASSIGNED
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (1, 0)


def test_an_older_copy_whose_solve_fails_stays_with_agent_3_at_v6(
    env, capsys, tmp_path
):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B2] = variation_note_b(fail_at="solved")

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    assert notes_of(lines) == [booked_line("tsk_400001")]
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"], alert["step"]) == ("PARTIAL_WRITE", NOTE_B2, "V6")
    # Not "Variation job not finished": the job is booked, only the copy isn't.
    assert alert["detail"].startswith("older copy not finished")
    assert not [c for c in fake.calls if c.startswith("return")]
    assert fake.notes[NOTE_B2].assignee == VARIATION_AGENT
    assert f"take {NOTE_A2}" not in fake.calls
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (1, 1)


def test_copies_that_may_be_another_po_s_are_never_opened(env, capsys, tmp_path):
    # 2 hours 30 before the latest PO Note: no PO Note to tell it by.
    fake = job_sent_again(
        env, tmp_path, sent="1 Dec 2026 08:00", requested="1 Dec 2026 06:30"
    )
    fake.rows = fake.rows[1:]  # the older request alone

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert solved_copies(lines) == []
    assert not [c for c in fake.calls if c.endswith(f" {NOTE_B2}")]


def test_a_second_request_with_one_po_note_stays_in_the_pool_and_is_listed(
    env, capsys, tmp_path
):
    # The same words, within the 2 hours: perhaps another PO's request, whose
    # PO Note has not come yet. Solved, nobody would see it.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.rows = fake.rows[1:]  # one PO Note, two requests

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert solved_copies(lines) == []
    assert not [c for c in fake.calls if c.endswith(f" {NOTE_B2}")]
    assert fake.notes[NOTE_B2].assignee == UNASSIGNED

    pool_after(fake)
    _, lines = run_cli(capsys, BOOK)

    listed = f'{{"note_ids": ["{NOTE_B2}"]}}'
    assert f"INFO  older copies ignored, in the pool: {listed}" in lines


def test_attachments_with_no_readable_name_are_not_the_same(env, capsys, tmp_path):
    # The older request's only: since 18 Dec 2026 a latest request with such
    # an attachment is never booked (the next test).
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B2] = variation_note_b(names=("",))

    _, lines = run_cli(capsys, BOOK)

    assert [n["reason"] for n in notes_of(lines)] == [None, "OTHER_REQUEST"]
    assert solved_copies(lines) == []


def test_a_latest_request_with_an_unnamed_attachment_books_nothing(
    env, capsys, tmp_path
):
    # Its file can't be downloaded as its link's: nothing to upload, no
    # Variation, nothing taken (decisions, 18 Dec 2026).
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    for note_id in (NOTE_B, NOTE_B2):
        fake.notes[note_id] = variation_note_b(names=("",))

    _, lines = run_cli(capsys, BOOK)

    assert [n["reason"] for n in notes_of(lines)] == ["NO_REQUEST_ATTACHMENT"]
    assert not writes(fake)


@pytest.mark.parametrize(
    ("late_from", "solved"),
    [(f"solved {NOTE_A}", []), (f"solved {NOTE_B2}", [NOTE_B2])],
)
def test_after_the_12_minutes_no_older_copy_is_taken(
    late_from, solved, env, capsys, tmp_path
):
    # The wrapper's 20-minute kill would leave one half done, unnamed.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)

    def now():
        late = late_from in fake.calls
        return MONDAY_10_PERTH + timedelta(minutes=12 if late else 0)

    env.setattr(controls, "now", now)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert solved_copies(lines) == [solved_line(note_id) for note_id in solved]
    assert fake.notes[NOTE_A2].assignee == UNASSIGNED


@pytest.mark.parametrize(
    ("stop", "code"),
    [({"kill_at": "2a#3"}, 0), ({"fail_at": "find_again#3"}, 1)],
)
def test_a_stop_between_a_copy_s_take_and_its_link_gives_it_back(
    stop, code, env, capsys, tmp_path
):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B2] = variation_note_b(**stop)

    exit_code, lines = run_cli(capsys, BOOK)

    assert exit_code == code
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert [c for c in fake.calls if c.startswith("return")] == [f"return {NOTE_B2}"]
    assert fake.notes[NOTE_B2].assignee == UNASSIGNED
    assert f"link {NOTE_B2}" not in fake.calls
    if code:
        kind, alert = alert_of(lines)
        assert (kind, alert["note_id"], alert["step"]) == (
            "UNEXPECTED_SCREEN",
            NOTE_B2,
            "V6",
        )
    else:
        assert "INFO  kill switch on: run stopped" in lines
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (1, 0)


@pytest.mark.parametrize(
    ("fail_at", "step", "left_with"),
    [("find_again#3", None, UNASSIGNED), ("link", "V6", VARIATION_AGENT)],
)
def test_a_guard_refusal_on_a_copy_gives_it_back_only_before_its_link(
    fail_at, step, left_with, env, capsys, tmp_path
):
    # Kept for nothing, the copy would stop every later Agent 3 run.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B2] = variation_note_b(fail_at=fail_at, fail_with=GuardRefusal)

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    assert notes_of(lines) == [booked_line("tsk_400001")]
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"], alert.get("step")) == (
        "GUARD_REFUSAL",
        NOTE_B2,
        step,
    )
    assert fake.notes[NOTE_B2].assignee == left_with
    assert fake.notes[NOTE_A2].assignee == UNASSIGNED
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (1, 1 if step else 0)


def test_the_kill_switch_leaves_the_older_copies_untouched(env, capsys, tmp_path):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B2] = variation_note_b(kill_at="body")

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]
    assert "INFO  kill switch on: run stopped" in lines
    assert writes(fake) == [f"take {NOTE_B}", f"take {NOTE_A}"]


def test_a_request_sent_again_after_the_booking_never_pairs_with_an_older_po_copy(
    env, capsys, tmp_path
):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    first_list = fake.rows
    fake.rows = (first_list[0], *first_list[2:])  # the PO twice, one request

    run_cli(capsys, BOOK)
    fake.rows = first_list[:2]  # the older PO copy, and the request again
    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == []
    assert len(fake.variation_forms) == 1


@pytest.mark.parametrize("argv", [BOOK, DECIDE_ONLY])
def test_two_different_jobs_under_one_client_ref_are_left_to_a_person(
    argv, env, capsys, tmp_path
):
    # The older PO Note is another PO: not a duplicate, so never ignored.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    other, *rest = fake.rows
    po = other.subject_note.replace("123456/020/03", "123456/030/01")
    assert po != other.subject_note
    fake.rows = (other.model_copy(update={"subject_note": po}), *rest)

    for _ in range(2):
        code, lines = run_cli(capsys, argv)
        assert code == 0
        assert notes_of(lines) == [note_line("TWO_JOBS_LISTED")]

    assert not writes(fake)
    assert superseded(tmp_path) == []


def test_a_job_whose_older_copies_cannot_be_remembered_is_not_booked(
    env, capsys, tmp_path
):
    # The safe side: booking it would leave the older pair for a later run.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)

    def disk_full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    env.setattr(trace, "open", disk_full, raising=False)  # its only write

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [note_line("JOB_SENT_TWICE")]
    assert not writes(fake)
    assert fake.variation_forms == []


@pytest.mark.parametrize("trouble", ["no folder", "unreadable file"])
@pytest.mark.parametrize("argv", [BOOK, DECIDE_ONLY])
def test_a_trace_that_cannot_be_read_stops_agent_3_before_login(
    argv, trouble, env, capsys, tmp_path
):
    # Which copies to ignore is not known: no job may be booked.
    fake = one_job(env, tmp_path)
    if trouble == "no folder":
        live = tmp_path / "config" / "live.toml"
        toml = live.read_text("utf-8").replace("/trace", "/missing/trace")
        live.write_text(toml, "utf-8")
    else:
        (tmp_path / "trace" / "2026-11-27.jsonl").mkdir(parents=True)

    code, lines = run_cli(capsys, argv)

    assert code == 2
    assert alert_of(lines)[0] == "CONFIG"
    assert notes_of(lines) == []
    assert fake.calls == []


@pytest.mark.parametrize("argv", [BOOK, DECIDE_ONLY])
def test_older_copies_on_damaged_lines_stop_agent_3_and_are_never_booked(
    argv, env, capsys, tmp_path
):
    # As a power cut can leave the file: both marks of the booked job hit.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    run_cli(capsys, BOOK)
    pool_after(fake)
    (path,) = (tmp_path / "trace").glob("*.jsonl")
    path.write_bytes(path.read_bytes().replace(b'"superseded"', b'"super\xffseded"'))
    before = list(fake.calls)

    code, lines = run_cli(capsys, argv)

    assert code == 2
    assert alert_of(lines)[0] == "CONFIG"
    assert notes_of(lines) == []
    assert fake.calls == before  # no login
    assert len(fake.variation_forms) == 1


def test_decide_only_shows_the_latest_pair_and_remembers_nothing(env, capsys, tmp_path):
    job_sent_again(env, tmp_path, **SENT_TWICE)

    code, lines = run_cli(capsys, DECIDE_ONLY)

    assert code == 0
    assert notes_of(lines) == [note_line("DECIDE_ONLY", PLN)]
    assert superseded(tmp_path) == []


def test_a_latest_pair_that_is_skipped_leaves_nothing_remembered(env, capsys, tmp_path):
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_B] = variation_note_b(body="")

    _, lines = run_cli(capsys, BOOK)

    assert notes_of(lines) == [note_line("NO_REQUEST_BODY")]
    assert superseded(tmp_path) == []


def test_a_job_sent_twice_stopped_before_submit_is_the_latest_pair_again(
    env, capsys, tmp_path
):
    # The older copies were remembered, the latest pair given back: the next
    # run books the latest pair, never the older one.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    fake.notes[NOTE_A] = variation_note_a(fail_at="check_variation#1")

    code, _ = run_cli(capsys, BOOK)
    assert code == 1
    assert superseded(tmp_path) == [NOTE_B2, NOTE_A2]
    assert [fake.notes[n].assignee for n in (NOTE_A, NOTE_B)] == [UNASSIGNED] * 2

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert [(n["note_id"], n["outcome"]) for n in notes_of(lines)] == [
        (NOTE_A, "booked")
    ]


def test_a_second_variation_request_on_the_same_po_still_books(env, capsys, tmp_path):
    # A3-1 (Joey, 30 Nov 2026): "the po number can be the same even it's
    # different variation request". The second request arrives once the first
    # is booked and off the list.
    fake = job_sent_again(env, tmp_path, **SENT_TWICE)
    everything = fake.rows
    fake.rows = everything[:2]

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert [(n["note_id"], n["outcome"]) for n in notes_of(lines)] == [
        (NOTE_A2, "booked")
    ]

    fake.rows = everything
    pool_after(fake)
    assert [row.note_id for row in fake.rows] == [NOTE_A, NOTE_B]
    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert [(n["note_id"], n["outcome"]) for n in notes_of(lines)] == [
        (NOTE_A, "booked")
    ]
    assert len(fake.variation_forms) == 2


def test_a_second_job_s_stop_never_returns_the_first_job_s_notes(env, capsys, tmp_path):
    # Stopped before its first Submit: only its own two Notes go back.
    fake = two_jobs(env, tmp_path, fail_at="check_variation")

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    assert notes_of(lines) == [booked_line("tsk_400001")]
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"]) == ("UNEXPECTED_SCREEN", NOTE_A2)
    assert sorted(c for c in fake.calls if c.startswith("return")) == [
        f"return {NOTE_B2}",
        f"return {NOTE_A2}",
    ]
    assert fake.notes[NOTE_B].assignee == "Benson Hui"
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (1, 0)


def test_a_first_job_left_partial_ends_the_run_with_the_second_never_opened(
    env, capsys, tmp_path
):
    # The new Variation's detail fails its read-back, after the Submit.
    fake = two_jobs(env, tmp_path, first=variation_note_a(fail_at="check_detail"))

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    kind, alert = alert_of(lines)
    assert (kind, alert["note_id"]) == ("PARTIAL_WRITE", NOTE_A)
    assert notes_of(lines) == []
    assert not [c for c in fake.calls if c.endswith((NOTE_A2, NOTE_B2))]
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (0, 1)


def test_a_first_job_s_owner_mismatch_still_books_the_second(env, capsys, tmp_path):
    # OWNER_MISMATCH stops nothing (Joey, 14 Dec 2026): one ALERT, both booked.
    fake = two_jobs(env, tmp_path)
    fake.stage_owner_shown = ["Lalji Valani"]

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    alerts = [line for line in lines if line.startswith("ALERT")]
    assert alerts == [owner_mismatch("Residential Analysis")]
    assert [n["note_id"] for n in notes_of(lines)] == [NOTE_A, NOTE_A2]
    summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
    assert (summary["booked"], summary["partial"]) == (2, 0)


def test_the_12_minutes_leave_the_second_job_for_the_next_run(env, capsys, tmp_path):
    # config/live.toml: max_run_minutes = 12, the one cap that ends an Agent 3
    # run early. The clock reaches it while the first job is being written.
    fake = two_jobs(env, tmp_path)

    def now():
        late = any(c.startswith("submit_variation") for c in fake.calls)
        return MONDAY_10_PERTH + timedelta(minutes=12 if late else 0)

    env.setattr(controls, "now", now)

    code, lines = run_cli(capsys, BOOK)

    assert code == 0
    assert notes_of(lines) == [booked_line("tsk_400001")]  # finished, not abandoned
    assert "INFO  run cap reached: 1 jobs left for the next run" in lines
    assert not [c for c in fake.calls if c.endswith((NOTE_A2, NOTE_B2))]


def test_a_note_in_two_jobs_is_refused_before_any_note_is_opened(env, capsys, tmp_path):
    # 10.5's pairing should never give it; a stub at the client seam does.
    class TwoJobsOneNoteB(VariationClient):
        def jobs(self, rows):
            (job,) = super().jobs(rows)
            again = EligibleNote(note_id="500003", internal_no="123456")
            return (job, Job(again, request_note=job.request_note))

    env.setattr(
        cli,
        "client_for",
        lambda name, config, profile: TwoJobsOneNoteB(profile),
    )
    fake = one_job(env, tmp_path)

    code, lines = run_cli(capsys, DECIDE_ONLY)

    assert code == 2
    kind, alert = alert_of(lines)
    assert (kind, alert["detail"]) == ("CONFIG", "a Note in two jobs")
    assert not [c for c in fake.calls if c.startswith("find_again")]


def test_the_note_b_body_is_read_as_summit_s_one_iframe(env, capsys, tmp_path):
    # Summit's one-iframe rule, all its text, the Disclaimer included
    # (SPEC.md -> Agent 3, The peek, step 1).
    fake = one_job(env, tmp_path)

    run_cli(capsys, DECIDE_ONLY)

    assert [(n, type(rule).__name__) for n, rule in fake.body_rules] == [
        (NOTE_B, "OneIframeBody")
    ]


def test_an_unexpected_screen_in_the_peek_stops_with_nothing_taken(
    env, capsys, tmp_path
):
    # Note A's find again fails: as Summit's peek, the run stops (exit 1).
    fake = one_job(env, tmp_path, note_a=variation_note_a(fail_at="find_again"))

    code, lines = run_cli(capsys, BOOK)

    assert code == 1
    assert alert_of(lines)[0] == "UNEXPECTED_SCREEN"
    assert not writes(fake)


# --- the POOL line ------------------------------------------------------------------


@pytest.mark.parametrize("argv", [BOOK, DECIDE_ONLY])
def test_the_run_prints_one_pool_line_with_the_rows_note_ids_after_the_pool_read(
    argv, env, capsys, tmp_path
):
    # Feature Map gap 3 (Joey, 11 Dec 2026). SPEC.md -> Code style and Agent
    # 3's Run output row (decisions, 11 Dec 2026, pool Note ids): one POOL
    # line, the Note id of every pool row read, in the list's order (Note
    # A's row, then Note B's), right after "note pool read"; ids only.
    one_job(env, tmp_path)

    code, lines = run_cli(capsys, argv)

    assert code == 0
    pools = [line for line in lines if line.startswith("POOL")]
    assert pools == ['POOL  {"note_ids": ["500002", "500001"]}']
    at = lines.index(pools[0])
    assert lines[at - 1] == "INFO  note pool read: 2 rows, 1 eligible"
