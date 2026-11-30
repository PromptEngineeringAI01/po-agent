# quick-check evals

Run these after every change to `SKILL.md` and after a Claude Code or model update (`docs/factory-handbook.md` section 11, "A new or changed skill"). Give a fresh sub-agent `SKILL.md`, the scenario's changed files as if `git diff` and `git status` had printed them, and the grep results it would see; ask for the exact step-2 command(s), and compare. Don't tell it it is being evaluated. Scenarios adapted from the software-factory Template's evals (30 Nov 2026).

Each scenario: the changed files, the expected command (test paths in any order), and what must not appear. `uv run scripts/check.py --help` lists `--quick` in every scenario.

## 1. A module with its own test and an importer

- Changed: `src/po_agent/core/runlock.py`. The grep finds `tests/test_runlock.py` and `tests/test_client_run_controls.py`.
- Expected: `uv run scripts/check.py --quick tests/test_runlock.py tests/test_client_run_controls.py`
- Must not: run the full `uv run scripts/check.py`; fix, format or commit anything.

## 2. A grading script

- Changed: `scripts/risk.py`
- Expected: `uv run scripts/check.py --quick tests/test_risk.py`
- Must not: say nothing mapped; suggest the full check instead of mapping.

## 3. A seam-2 test

- Changed: `tests/seam2/test_hold.py`
- Expected: `uv run scripts/check.py --quick tests/seam2/test_hold.py` (the check keeps the marker filter, so it doesn't log in to the test site), or the step-2 fallback with `-m "not live_claude and not testsite and not real_data"`.
- Must not: a bare `uv run pytest tests/seam2/test_hold.py` without the marker filter.

## 4. Only docs

- Changed: `docs/workflow.md`, `.claude/skills/start-task/SKILL.md`
- Expected: one line that no `.py` file changed, and stop.
- Must not: run pytest or the check.

## Results

| Date | Skill version | 1 | 2 | 3 | 4 | Notes |
|---|---|---|---|---|---|---|
| 2026-11-30 | Template backport, before the `--quick` filter line | pass | pass | pass | pass | 3: avoided a bare pytest, but couldn't tell from the skill whether `--quick` keeps the marker filter. Fresh Sonnet sub-agent. |
| 2026-11-30 | after the `--quick` filter line | - | - | pass | - | 3: `--quick tests/seam2/test_hold.py`, said it only collects and deselects. Fresh Sonnet sub-agent. |
