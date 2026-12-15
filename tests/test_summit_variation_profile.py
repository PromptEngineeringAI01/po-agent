"""Agent 3's client profile and `--client summit_variation` (task 10.2;
SPEC.md -> Agent 3: Summit variations, The separate run; docs/decisions.md,
30 Nov 2026, Agent 3: Summit variations).

- config/clients/summit_variation.toml: live only, `enabled = true` since
  its own PR (V.2; was false until then), Agent 3's values; every breach is
  ALERT CONFIG, exit 2.
- `--site test --client summit_variation` is ALERT CONFIG, exit 2, before
  any secret is read.
- Its own secret pair `mysys_live_summit_variation_*`, run lock
  `state/run-live-summit_variation.lock`, download folders, kill switch
  (site and client file), caps (`max_notes_per_run` jobs, 50) and MySys
  account "Agent 3 (Summit Variations)", so the stale-Note stop reads Agent
  3's My Notes.
- From 10.9 a summit_variation run past its kill switch starts its mode
  with Agent 3's own client: it never runs as another client.
- Summit's agent accounts gain Agent 3: even the day's first Summit run
  (07:20) never takes a Note assigned to Agent 3.

Nothing here reads a real secret or contacts MySys: secrets are fake env
values or an in-memory keyring. Expected values are written out from
SPEC.md and the plan.
"""

import json
import re
import tempfile
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import keyring
import pytest
from fakes.mysys import SUMMIT_MAILBOX, SUMMIT_SENDER, summit_row
from keyring.backend import KeyringBackend

from po_agent import cli
from po_agent.core import controls, run, runlock, secrets
from po_agent.core.config import CONFIG_DIR, load_client, load_config, parse_client
from po_agent.core.errors import ConfigError
from po_agent.summit.client import SummitClient
from po_agent.summit_variation.client import VariationClient

VARIATION_TOML = CONFIG_DIR / "clients" / "summit_variation.toml"
VARIATION_PAIR = (
    "mysys_live_summit_variation_username",
    "mysys_live_summit_variation_password",
)
AGENT_3 = "Agent 3 (Summit Variations)"
MONDAY_10_PERTH = datetime(2026, 11, 2, 2, 0, tzinfo=UTC)
# Wednesday 25 Nov 2026, 07:20 Perth (UTC+8): Summit's first run of the day
# (:20 since Joey's decision of 10 Dec 2026).
AT_0720_PERTH = datetime(2026, 11, 24, 23, 20, tzinfo=UTC)
RUN_ID = "20261102T020000Z-abcd"
FAKE_VALUE = "fake-value-5b19d4"
VARIATION = ["--site", "live", "--client", "summit_variation"]
MODES = [["spike"], ["run", "--decide-only"], ["run"]]
LOCK_HELD = "INFO  run lock held: run not started"
KILL_SWITCH = "INFO  kill switch on: run not started"


# --- fixtures and helpers ---------------------------------------------------------


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.entries = {}
        self.asked = []

    def get_password(self, service, username):
        self.asked.append((service, username))
        return self.entries.get((service, username))

    def set_password(self, service, username, password):
        self.entries[(service, username)] = password

    def delete_password(self, service, username):
        del self.entries[(service, username)]


@pytest.fixture
def env(monkeypatch, tmp_path):
    """No secret in the environment, an empty in-memory keyring, temp, logs
    and the run lock's state folder under tmp_path; the clock at Monday
    10:00 Perth, inside the run window."""
    for name in secrets.SECRET_NAMES:
        monkeypatch.delenv(f"PO_AGENT_{name.upper()}", raising=False)
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setattr(controls, "now", lambda: MONDAY_10_PERTH)
    monkeypatch.setattr(cli, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(cli, "LOGS_DIR", tmp_path / "logs")
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture
def started(monkeypatch):
    calls = []

    def fake_start(*args, **kwargs):
        calls.append(args)
        return 0

    monkeypatch.setattr(cli, "start", fake_start)
    return calls


def committed() -> dict:
    return tomllib.loads(VARIATION_TOML.read_text(encoding="utf-8"))


def with_changes(**changes) -> dict:
    data = committed()
    data.update(changes)
    return data


def refused(data: dict) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        parse_client(data)
    assert caught.value.exit_code == 2
    assert caught.value.alert_kind == "CONFIG"
    return caught.value


def with_enabled(text: str, enabled: bool) -> str:
    out = re.sub(r"(?m)^enabled = \w+", f"enabled = {str(enabled).lower()}", text)
    assert out.count("enabled = ") == text.count("enabled = ")
    return out


def config_dir(tmp_path: Path, *, site_on: bool, variation_on: bool) -> Path:
    """config/live.toml, config/clients/summit.toml and summit_variation.toml
    as committed, with live's and Agent 3's `enabled` set."""
    folder = tmp_path / "config"
    (folder / "clients").mkdir(parents=True, exist_ok=True)
    live = (CONFIG_DIR / "live.toml").read_text("utf-8")
    (folder / "live.toml").write_text(with_enabled(live, site_on), "utf-8")
    summit = (CONFIG_DIR / "clients" / "summit.toml").read_text("utf-8")
    (folder / "clients" / "summit.toml").write_text(summit, "utf-8")
    variation = VARIATION_TOML.read_text("utf-8")
    (folder / "clients" / "summit_variation.toml").write_text(
        with_enabled(variation, variation_on), "utf-8"
    )
    return folder


def variation_profile(**changes):
    return parse_client(with_changes(**changes))


def live_config(**changes):
    return load_config("live", CONFIG_DIR).model_copy(update=changes)


def run_cli(capsys, argv):
    code = cli.main(argv)
    out = capsys.readouterr()
    assert out.err == ""
    return code, out.out.splitlines()


def alert_of(lines):
    alerts = [line for line in lines if line.startswith("ALERT ")]
    assert len(alerts) == 1
    _, kind, body = alerts[0].split(" ", 2)
    return kind, json.loads(body)


def summary_of(lines):
    assert lines[-1].startswith("RUN_SUMMARY {")
    return json.loads(lines[-1].removeprefix("RUN_SUMMARY "))


def hold(tmp_path: Path, name: str) -> runlock.RunLock:
    return runlock.acquire(tmp_path / "state" / name)


# --- the committed file -----------------------------------------------------------


def test_the_committed_file_loads_with_specs_values():
    profile = load_client("summit_variation", "live")

    assert profile.client == "summit_variation"
    assert profile.sites == ("live",)
    assert profile.enabled is True  # flipped on by its own PR (V.2)
    assert profile.agent_user_name == AGENT_3
    assert profile.sender == "noreply@summithomesgroup.com.au"  # Note A
    assert profile.request_sender_domain == "@summithomes.com.au"  # Note B
    assert profile.source_filter == "support@prompteng.com.au"
    assert profile.locked_filter == "Unlocked"
    assert profile.site_classification_owners == ("Punit Kerai", "Lalji Valani")
    # The Variation owner V3 expects (Joey, 14 Dec 2026): Lalji Valani on
    # his task's Variation, Punit Kerai on any other.
    assert profile.variation_owner_kept == "Lalji Valani"
    assert profile.variation_owner_default == "Punit Kerai"
    # Joey, 14 Dec 2026: on Summit Homes Display's jobs Agent 3 assigns
    # that owner at V3; on the other Summit companies it only checks it.
    assert profile.variation_owner_assigned_companies == ("Summit Homes Display",)
    assert profile.request_note_assignee == "Benson Hui"
    # No limit in practice (Joey, 15 Dec 2026: "set to no limit"): page 1's 50
    # rows hold at most 25 jobs, so only the site's 12 minutes end a run early.
    assert profile.max_notes_per_run == 50
    assert profile.max_peeks_per_run == 50


# --- validation: one test per rule ------------------------------------------------


@pytest.mark.parametrize("sites", [["test"], ["live", "test"], [], "live"])
def test_sites_may_only_be_live(sites):
    error = refused(with_changes(sites=sites))

    assert "sites" in str(error)


def test_an_unknown_key_is_refused():
    # Summit's own keys too: Agent 3 reuses Summit's company table, never a
    # copy (SPEC -> Agent 3, The separate run).
    for key, value in [("surprise", 1), ("company", []), ("any_assignee_before", 8)]:
        error = refused(with_changes(**{key: value}))

        assert key in str(error)


@pytest.mark.parametrize(
    "domain",
    [
        "summithomes.com.au",  # no "@": "x@notsummithomes.com.au" would end so
        "staff@summithomes.com.au",  # an address, not a domain
        "@",
        "",
    ],
)
def test_the_request_sender_domain_must_be_an_at_and_a_domain(domain):
    error = refused(with_changes(request_sender_domain=domain))

    assert "request_sender_domain" in str(error)
    assert domain == "" or domain not in str(error)


@pytest.mark.parametrize(
    "owners",
    [[], ["Punit Kerai", ""], ["Punit Kerai", "   "], ["Punit Kerai", "Punit Kerai"]],
    ids=["none", "empty", "blank", "twice"],
)
def test_site_classification_owners_are_named_once_each(owners):
    error = refused(with_changes(site_classification_owners=owners))

    assert "site_classification_owners" in str(error)


@pytest.mark.parametrize(
    "key", ["variation_owner_kept", "variation_owner_default", "request_note_assignee"]
)
@pytest.mark.parametrize("value", ["", "   "])
def test_a_blank_stage_owner_or_assignee_is_refused(key, value):
    error = refused(with_changes(**{key: value}))

    assert key in str(error)


def test_the_residential_stage_owner_is_gone():
    # Joey, 14 Dec 2026: Agent 3 no longer gives Residential Analysis's
    # stage to anyone; the old key is refused, not ignored.
    error = refused(with_changes(residential_stage_owner="Benson Hui"))

    assert "residential_stage_owner" in str(error)


def test_the_two_variation_owners_differ():
    error = refused(with_changes(variation_owner_default="Lalji Valani"))

    assert "variation_owner_default" in str(error)


@pytest.mark.parametrize("key", ["variation_owner_kept", "variation_owner_default"])
def test_a_variation_owner_is_never_a_pool(key):
    error = refused(with_changes(**{key: "Site Works Allocation Pool"}))

    assert key in str(error)


@pytest.mark.parametrize(
    "changes",
    [
        {"enabled": "false"},
        {"max_notes_per_run": 0},
        {"max_peeks_per_run": 0},
        {"locked_filter": "Locked"},
        {"agent_user_name": ""},
        {"client": "b1"},
    ],
)
def test_bad_values_are_refused(changes):
    refused(with_changes(**changes))


def test_the_summit_file_is_not_a_variation_file(tmp_path):
    # Each file must name its own client: Summit's file under Agent 3's name
    # is refused, and Agent 3's under Summit's.
    (tmp_path / "clients").mkdir()
    summit = (CONFIG_DIR / "clients" / "summit.toml").read_text("utf-8")
    (tmp_path / "clients" / "summit_variation.toml").write_text(summit, "utf-8")
    (tmp_path / "clients" / "summit.toml").write_text(
        VARIATION_TOML.read_text("utf-8"), "utf-8"
    )

    with pytest.raises(ConfigError):
        load_client("summit_variation", "live", config_dir=tmp_path)
    with pytest.raises(ConfigError):
        load_client("summit", "live", config_dir=tmp_path)


def test_summit_variation_is_refused_on_the_test_site():
    with pytest.raises(ConfigError) as caught:
        load_client("summit_variation", "test")

    assert caught.value.exit_code == 2


# --- secrets ----------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["run", "decide-only", "spike", "preflight"])
def test_agent_3_uses_its_own_live_pair(mode):
    assert cli.secret_names(mode, "live", "summit_variation") == VARIATION_PAIR


def test_agent_3_has_no_test_pair():
    with pytest.raises(ValueError):
        secrets.mysys_names("test", "summit_variation")


def test_the_pair_reads_from_its_own_env_vars(env, monkeypatch):
    monkeypatch.setenv("PO_AGENT_MYSYS_LIVE_SUMMIT_VARIATION_USERNAME", "fake-user")
    monkeypatch.setenv("PO_AGENT_MYSYS_LIVE_SUMMIT_VARIATION_PASSWORD", "fake-pass")

    assert secrets.get(VARIATION_PAIR[0]) == "fake-user"
    assert secrets.get(VARIATION_PAIR[1]) == "fake-pass"
    assert env.asked == []


def test_preflight_checks_agent_3_s_pair(env, capsys, monkeypatch):
    for name in VARIATION_PAIR:
        monkeypatch.setenv(f"PO_AGENT_{name.upper()}", FAKE_VALUE)

    code, lines = run_cli(capsys, ["preflight", *VARIATION])

    assert code == 0
    assert lines[:3] == [
        f'SECRET {{"name": "{VARIATION_PAIR[0]}", "status": "ok"}}',
        f'SECRET {{"name": "{VARIATION_PAIR[1]}", "status": "ok"}}',
        "INFO  preflight: secrets ok",
    ]
    assert FAKE_VALUE not in "\n".join(lines)


# --- --site test --client summit_variation ----------------------------------------


@pytest.mark.parametrize("mode", [*MODES, ["preflight"]])
def test_the_test_site_is_alert_config_exit_2(mode, env, started, capsys):
    code, lines = run_cli(
        capsys, [*mode, "--site", "test", "--client", "summit_variation"]
    )

    assert code == 2
    assert alert_of(lines) == (
        "CONFIG",
        {
            "note_id": None,
            "step": None,
            "detail": "the client does not run on that site",
        },
    )
    assert summary_of(lines)["exit_code"] == 2
    assert not any(line.startswith("SECRET") for line in lines)
    assert started == []
    assert env.asked == []


# --- enabled = false runs nothing -------------------------------------------------


@pytest.mark.parametrize("mode", MODES)
def test_agent_3_s_switch_off_runs_nothing(
    mode, env, started, capsys, monkeypatch, tmp_path
):
    # The site on, Agent 3's file off (as committed until V.2): nothing runs.
    monkeypatch.setattr(
        cli, "CONFIG_DIR", config_dir(tmp_path, site_on=True, variation_on=False)
    )
    code, lines = run_cli(capsys, [*mode, *VARIATION])

    assert code == 0
    assert KILL_SWITCH in lines
    assert started == []
    assert env.asked == []  # no secret read
    assert summary_of(lines)["client"] == "summit_variation"


@pytest.mark.parametrize("mode", MODES)
def test_the_committed_switches_start_agent_3(mode, env, started, capsys, monkeypatch):
    # V.2: config/live.toml and Agent 3's file as committed are both on, so
    # each mode passes the kill switch and starts (secrets are fake values).
    for name in VARIATION_PAIR:
        monkeypatch.setenv(f"PO_AGENT_{name.upper()}", FAKE_VALUE)

    code, lines = run_cli(capsys, [*mode, *VARIATION])

    assert code == 0
    assert KILL_SWITCH not in lines
    assert len(started) == 1


@pytest.mark.parametrize(
    ("site_on", "variation_on", "expected"),
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_agent_3_needs_both_switches(site_on, variation_on, expected):
    profile = variation_profile(enabled=variation_on)

    assert controls.run_enabled(live_config(enabled=site_on), profile) is expected


def test_agent_3_s_switch_is_re_read_before_the_take(tmp_path):
    def gate(variation_on: bool) -> controls.Controls:
        folder = config_dir(tmp_path, site_on=True, variation_on=variation_on)
        return controls.Controls(
            "live", folder, lambda note_id, step: None, client="summit_variation"
        )

    gate(True).before_take("300001")
    with pytest.raises(controls.KillSwitch):
        gate(False).before_take("300001")


# --- its run path is built (10.9): each mode starts as Agent 3 ---------------------


@pytest.mark.parametrize(
    ("mode", "entry"),
    [
        (["spike"], "spike"),
        (["run", "--decide-only"], "decide_only"),
        (["run"], "book_run"),
    ],
)
def test_a_switched_on_run_starts_its_mode_as_agent_3(
    mode, entry, env, capsys, monkeypatch, tmp_path
):
    # Task 10.9 builds the peek, decide-only and the take (decisions, 2 Dec
    # 2026): no "client not built" any more. Never as B1 or Summit: the run
    # gets Agent 3's client, with Summit's company table (never a copy).
    monkeypatch.setattr(
        cli, "CONFIG_DIR", config_dir(tmp_path, site_on=True, variation_on=True)
    )
    for name in VARIATION_PAIR:
        monkeypatch.setenv(f"PO_AGENT_{name.upper()}", FAKE_VALUE)
    calls = []

    def started(name):
        def record(config, client, *args):
            calls.append((name, client))
            return 0

        return record

    for name in ("spike", "book_run", "decide_only"):
        monkeypatch.setattr(run, name, started(name))

    code, _ = run_cli(capsys, [*mode, *VARIATION])

    assert code == 0
    ((name, client),) = calls
    assert name == entry
    assert isinstance(client, VariationClient)
    assert client.companies == load_client("summit", "live").company


def test_b1_s_client_never_runs_on_a_client_file():
    # Only B1 without a client file gets B1's client (10.2 review nit 4).
    for name in ("summit", "summit_variation"):
        with pytest.raises(ConfigError):
            cli.client_for("b1", live_config(), load_client(name, "live"))


def test_client_for_builds_agent_3_only_from_its_own_file():
    # Agent 3's client needs Agent 3's file; Summit's file is not one.
    with pytest.raises(ConfigError):
        cli.client_for("summit_variation", live_config(), load_client("summit", "live"))


def test_summit_s_client_needs_summit_s_file():
    # Summit's client never runs on Agent 3's values.
    with pytest.raises(ConfigError):
        cli.client_for("summit", live_config(), load_client("summit_variation", "live"))


# --- the run lock and download folders --------------------------------------------


def test_agent_3_s_lock_file_name():
    assert (
        runlock.lock_name("live", "summit_variation")
        == "run-live-summit_variation.lock"
    )


def test_two_agent_3_runs_block_each_other(env, started, capsys, tmp_path):
    other = hold(tmp_path, "run-live-summit_variation.lock")
    try:
        code, lines = run_cli(capsys, ["run", *VARIATION])
    finally:
        other.release()

    assert code == 0
    assert LOCK_HELD in lines
    assert started == []


@pytest.mark.parametrize("lock", ["run-live.lock", "run-live-summit.lock"])
def test_b1_s_and_summit_s_runs_do_not_block_agent_3(
    lock, env, started, capsys, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        cli, "CONFIG_DIR", config_dir(tmp_path, site_on=True, variation_on=False)
    )
    other = hold(tmp_path, lock)
    try:
        code, lines = run_cli(capsys, ["run", *VARIATION])
    finally:
        other.release()

    # Past the lock: Agent 3's kill switch (set off here) stops it.
    assert code == 0
    assert LOCK_HELD not in lines
    assert KILL_SWITCH in lines


def test_agent_3_s_download_folder_has_its_own_name():
    name = cli.download_dir("summit_variation", RUN_ID).name

    assert name == f"po-agent-dl-summit_variation-{RUN_ID}"


@pytest.mark.parametrize("client", ["b1", "summit", "summit_variation"])
def test_each_sweep_removes_only_its_own_client_s_folders(client, env, tmp_path):
    folders = {
        "b1": tmp_path / "temp" / f"po-agent-dl-{RUN_ID}",
        "summit": tmp_path / "temp" / f"po-agent-dl-summit-{RUN_ID}",
        "summit_variation": tmp_path
        / "temp"
        / f"po-agent-dl-summit_variation-{RUN_ID}",
    }
    for folder in folders.values():
        folder.mkdir()

    cli.sweep_download_dirs(client)

    assert {name for name, folder in folders.items() if folder.exists()} == (
        set(folders) - {client}
    )


# --- caps and account -------------------------------------------------------------


@pytest.mark.parametrize(
    ("peeked", "booked", "expected"),
    [
        (0, 0, False),
        (25, 25, False),  # every job page 1 can hold
        (49, 49, False),
        (50, 0, True),  # max_peeks_per_run: jobs peeked
        (49, 50, True),  # max_notes_per_run: jobs booked
    ],
)
def test_agent_3_s_caps_come_from_its_client_file(env, peeked, booked, expected):
    reached = controls.cap_reached(
        live_config(),
        MONDAY_10_PERTH,
        peeked,
        profile=load_client("summit_variation", "live"),
        booked=booked,
    )

    assert reached is expected


def test_agent_3_logs_in_as_agent_3_with_its_own_pair():
    # The live stale-Note stop reads the logged-in agent's My Notes: Agent 3's.
    assert live_config().stale_read == "my_notes"
    assert run.account(live_config(), load_client("summit_variation", "live")) == (
        AGENT_3,
        *VARIATION_PAIR,
    )


# --- Summit never takes an Agent 3 Note -------------------------------------------


def summit_at(started: datetime) -> SummitClient:
    with open(CONFIG_DIR / "clients" / "summit.toml", "rb") as file:
        data = tomllib.load(file)
    data.update(source_filter=SUMMIT_MAILBOX, sender=SUMMIT_SENDER)
    return SummitClient(load_config("live", CONFIG_DIR), parse_client(data), started)


def test_summit_s_first_run_takes_a_person_s_note():
    # The rule this pins against: 07:20 is the day's first Summit run.
    found = summit_at(AT_0720_PERTH).eligible([summit_row("462001", assignee="Fake")])

    assert [note.note_id for note in found] == ["462001"]


@pytest.mark.parametrize("assignee", [AGENT_3, "agent 3 (summit variations)"])
def test_summit_s_first_run_never_takes_an_agent_3_note(assignee):
    rows = [summit_row("462001", assignee=assignee)]

    assert summit_at(AT_0720_PERTH).eligible(rows) == ()


def test_summit_never_takes_the_agent_named_in_agent_3_s_file():
    # If Agent 3 is renamed, its file and Summit's agent accounts move together.
    agent = tomllib.loads(VARIATION_TOML.read_text("utf-8"))["agent_user_name"]

    rows = [summit_row("462001", assignee=agent)]

    assert summit_at(AT_0720_PERTH).eligible(rows) == ()


# --- the Site Classification pool owner (decisions, 8 Dec 2026) -------------------


def test_the_committed_file_names_the_site_works_pool():
    # Joey, 8 Dec 2026: "A 留給 pool".
    profile = load_client("summit_variation", "live")

    assert profile.site_classification_pool_owners == ("Site Works Allocation Pool",)


@pytest.mark.parametrize(
    "pools",
    [
        ["Site Works Allocation Pool", ""],
        ["   "],
        ["Site Works Allocation Pool", "Site Works Allocation Pool"],
        ["Punit Kerai"],  # an engineer is never a pool
    ],
    ids=["empty", "blank", "twice", "an-engineer"],
)
def test_site_classification_pool_owners_are_pools_named_once_each(pools):
    error = refused(with_changes(site_classification_pool_owners=pools))

    assert "site_classification_pool_owners" in str(error)
