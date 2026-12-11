---
name: verify-po-agent
description: Verify a PO Agent change by running the agents the way a run does, offline - B1, Summit (Agent 2) and Agent 3 on the fake MySys, real run loop, decision engine and readers - and keeping the run-output lines as evidence; plus what to compare in the first live hourly run after the production tag moves. Use before opening a PR that changes what a run does or prints, when Joey says "verify it runs" or "/verify-po-agent", or when a release needs its after-the-tag checklist.
argument-hint: "b1 | summit | agent3 | all (default - the agents the diff touches)"
---

# Verify PO Agent (offline)

PO Agent's surface is a CLI run (`po-agent run`) that drives MySys, a third-party site. This skill never drives MySys: no live site, no test site (CLAUDE.md Must never #3; seam 2 is by hand only since 3 Dec 2026). The run is driven offline: `cli.main` or the run loop for real, the decision engine and both PDF readers for real, MySys faked at the driver seam (`tests/fakes/mysys.py`). What it proves: the run's decisions, writes asked of MySys, returns and printed lines. What it can't: MySys's real screens (that's the first live run, last section).

Never run `po-agent run`, `spike`, `demo`, `preflight` or `scripts/macmini-run.sh` from this skill, and never a `tests/seam2` file or `-m testsite`/`-m real_data`.

## Doctor (read-only, run first)

```bash
uv sync --locked --dry-run          # "Would make no changes"; else run `uv sync --locked` first
uv run python -c "import po_agent.cli, po_agent.b1.client, po_agent.summit.client, po_agent.summit_variation.client; print('imports ok')"
git check-ignore -q logs/verify/x && echo "logs/ ignored"
```

No secret is needed: each scenario sets fake ones itself. Any other result: stop and report it (an unrelated failure is reported, not fixed here).

## Launch and Drive

There is no server to start. One command launches each scenario's run in-process, serially, with the offline marker filter always on:

```bash
uv run scripts/verify_drive.py b1        # or summit, agent3, all
```

Healthy: one `PASS  <agent> <scenario>` line per scenario, last line `verify-drive: all passed`, exit 0 (1 any failed, 2 a bad argument). A few seconds for `all`. Pick the agents the diff touches (`src/po_agent/b1/` B1; `summit/` Summit; `summit_variation/` Agent 3; `core/`, `mysys/`, `cli.py` all three).

Each scenario is an existing offline end-to-end test whose assertions are the oracle (`scripts/verify_drive.py` -> `SCENARIOS`). The Feature Map says what each one proves. When the change adds a flow no scenario covers, its own new offline test is the scenario: add it to `SCENARIOS` in the same PR (a code change, through `check.py`).

## Evidence

- Where: `logs/verify/<YYYYmmdd-HHMMSS>/` (git-ignored; `--out` must resolve inside `logs/`). `summary.txt`, then one `<agent>-<scenario>.txt` per scenario: the test, each case's outcome, and the run-output contract lines it printed (`INFO`, `NOTE`, `ALERT`, `POOL`, `RUN_SUMMARY`; `core/output.py`).
- What counts: the scenario passed, and its lines show the expected end state, e.g. a `NOTE` with `"outcome": "booked"` and its `pln`/`task_id`, an `"untouched"` or `"skipped"` with its `reason`, an `ALERT` with its `step`, and `RUN_SUMMARY`'s `booked`/`skipped`/`partial`/`exit_code`. The where-every-Note-ended checks (assignee, returns, stage owners) are the test's own assertions.
- In the PR's Testing section: `summary.txt` and the lines of the scenarios the change affects. All values are fakes, but paste only these contract lines: never a capture, screenshot or anything from `private/` (Must never #6).
- Summit's and Agent 3's lines say `"site": "live"`: their client profile is live-only. MySys is faked and the credentials are the test's fake values; no browser opens and no network is used.

## Cleanup

Nothing to tear down: no process, browser or port is started, and each scenario's temp files are pytest's own (`tmp_path`). Never kill a process by name. Keep the evidence folder until the PR merges; delete old `logs/verify/` folders only when Joey asks.

## Helpers

`scripts/verify_drive.py` (tests: `tests/test_verify_drive.py`; through `check.py` like every script). Every run passes the offline marker filter, so a site-marked test is deselected and its scenario FAILs as "not run"; its tests keep `SCENARIOS` to `tests/test_*.py` outside `tests/seam1|seam2`. It refuses an evidence folder outside `logs/`.

## Feature Map

`features/README.md`: one file per key flow, from the user's view, with the observable end state and the scenario that drives it. Read the file for the flow the change touches before reading the evidence. Check the run against its Actions table: for each action the diff touches, its tests pass (`check.py`) and its Drive line is in the evidence; a touched row marked GAP is named in the PR (gaps: `features/README.md`). When a change adds, removes or alters an action, outcome or end state, update its row in the same PR.

## After the production tag moves

Joey runs it on the Mac Mini; this skill only says what to compare: read `after-production-tag.md` when drafting a release summary or when Joey asks what to check.
