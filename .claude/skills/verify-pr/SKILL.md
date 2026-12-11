---
name: verify-pr
description: Verify a PO Agent pull request - commits, tests-only-in-test-commits, guard and safety changes, repo data, the local check and CI on the latest commit - then merge it with a merge commit if it passes, or report to Joey if not. Use when a task session reports a PR, or when Joey says "verify PR <n>" or "/verify-pr <n>".
argument-hint: <PR number>
---

# Verify a PR

Verify PR `$ARGUMENTS` in `PromptEngineeringAI01/po-agent`. Read-only except for running the check and the merge in step 7: never push to `main`, approve, comment on the PR, or edit the branch. If something fails, report it; fixing is a separate step Joey or the task session does.

## 1. Fetch

```bash
gh pr view $ARGUMENTS --json number,title,headRefName,headRefOid,baseRefName,mergeable,state
git fetch -q origin
```

- Base must be `main`, state `OPEN`. Note `headRefName` and `headRefOid`.
- If this checkout has uncommitted changes, or another session is working in it on that branch, don't switch branches: run every check against `origin/<headRefName>` and skip step 5's local run, saying so in the report.

## 2. Commits

```bash
git log --format='%h %s' origin/main..origin/<headRefName>
```

For each commit, list its files (`git show --name-only --format= <sha>`).

First run the mechanical rules of steps 2-4 (commit types, tests only in `test:` commits, em dashes, guarded actions, the live host and the key name in added lines, dependency files, the four PR sections and the stated risk):

```bash
uv run scripts/verify_pr.py origin/<headRefName> --pr $ARGUMENTS
```

Every `FAIL:` line is Important, with one exception: a guarded-action hit that plainly isn't a Playwright page call (a function of ours named `check`, a test's sample string) is named in the report as a likely false positive for Joey to decide. `WARN:` and `REVIEW:` lines are for the steps below to judge. Rules marked *(script)* below are this script's: don't redo them by hand. CI's advisory `verify-pr` job runs the same script on every PR push, but from the PR's own copy and not after a body edit, so this run (from `main`'s copy, in the advisor's checkout) is the one that counts.

- *(script)* Test changes only in `test:` commits, no `test:` commit touching `src/` (CLAUDE.md, TDD), and every subject a Conventional Commit (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`).
- Flag a `test:` commit that changes an existing expected result. It passes without asking Joey only if the PR explains it as an intended behaviour change **and** the PR carries the `docs/decisions.md` entry that made that change: quote both. Otherwise it's Important (CLAUDE.md Must never #8; decisions, 6 Nov 2026). *(script, in part)* A PR that changes or deletes lines under `tests/` that are on main FAILs when it adds no `docs/decisions.md` lines (decisions, 11 Dec 2026, rule audit). Still yours: whether the entry explains the change, and added lines the script doesn't see (a new skip, xfail or overriding expected value).

## 3. Safety-sensitive files

```bash
git diff --name-only origin/main...origin/<headRefName>
```

Show the full diff, and say plainly whether it **loosens or tightens** a control, for any change to:

- `src/po_agent/mysys/guard.py`, `scripts/guard_check.py` (or any allowlist, denylist or action kind)
- `.claude/` (only Joey edits it from M1 on: any change here is Important unless Joey made it)
- `.github/workflows/`, `scripts/check.py`, the repo-data rule
- `config/test.toml`, `docs/macmini-setup.md`, `scripts/macmini-run.sh`, the launchd plist
- the model ID, the Claude prompt, or the address rules (then the live-Claude seam must have been run and shown `false PROCEED: 0`; *(script)* a PR touching `src/po_agent/*/reader_rules.py`, `src/po_agent/b1/readers.py` or `src/po_agent/*/address.py` FAILs without that line in its Testing section)

*(script)* In added lines: guarded page calls (`click(`, `fill(`, `check(`, `set_input_files(`, `evaluate(`, `dispatch_event(`) outside `guard.py`, the live host name outside its allowed files, and the Anthropic key name outside `tests/test_config_secrets.py`; and, in every commit of the branch, real client data (`scripts/real_data.py`: a postcode that isn't one of the tests' fakes, or a value from the main checkout's `private/` that isn't public already; decisions, 2 Dec 2026, leaner process). Each FAIL is Important (step 2's false-positive exception applies). A real-data FAIL in a commit that is already pushed stays in the public history even after a fix commit: report it to Joey, who decides (only he can rewrite history).

## 4. Repo hygiene

- No `.pdf`, image, `.env*`, trace or codegen file, and nothing under `private/`, `logs/`, `state/`.
- `uv.lock` and `pyproject.toml` unchanged, unless the PR says Joey approved the dependency.
- *(script)* No em dash in added lines.
- If the PR changes what the agent does in MySys or prints in run output, or loosens a safety control: a dated `docs/decisions.md` entry is in the PR, with the `SPEC.md` lines it changes in the same commit (`tasks/plan.md` only when a task's plan changes; decisions, 5 Nov 2026). *(script, in part)* A PR touching `src/po_agent/core/output.py`, the guard, `scripts/guard_check.py` or `config/` FAILs when it adds no `docs/decisions.md` lines; the rest of this rule is yours.
- Real data: only the 3 trial POs' internal numbers, PO numbers and test-site plns may appear. No addresses, client names or PDF text. *(script, in part)* `scripts/real_data.py` catches postcodes and values copied from `private/`; names and street words outside an address field are still for you to read.
- Versions (decisions, 2 Dec 2026): a task PR leaves `SPEC.md` line 3, `docs/spec-changelog.md` and `docs/screen-map.md`'s version line alone (they move at checkpoints); a bump in a task PR is a Nit.
- A PR that builds a task in `tasks/todo.md` ticks that task (`- [x] **<N>**`; the PR number is welcome but not required, since the tick is made before the PR exists); a missing tick is Important, so the list can't fall behind `main`.
- The PR has Intent, What changed, Risk and Testing. Risk names the **one fact** the change is safe because of (e.g. "only docs and skills changed; nothing under `src/`") and how far that fact was proven: **stated**, **line cited**, **walked through**, **run** (a command and its output in Testing) or **reproduced** (the old failure shown, then gone). Missing, or a high-risk PR proven no further than "stated", is Important. *(script)* The four sections are present and the stated risk isn't below `scripts/risk.py`'s (decisions, 19 Nov 2026, risk is computed); its 400-line REVIEW line is a Nit, not a blocker. High: the second-model findings and the must-fix triage are in the PR (decisions, 5 Nov 2026, lighter process), unless Risk says **high, dormant** (decisions, 2 Dec 2026, leaner process): then the medium review's findings and triage, and the two lines Risk cites must hold on the branch (`git grep` them): the client's `enabled = false` in its config and the run path's refusal of it. A PR that touches the guard, `mysys/`, the booker, hooks, CI, a script that grades a PR, secrets, the run controls, `config/`, an enabled client's readers, decision engine or address rules (all of `src/po_agent/summit/`), or any code an enabled client's run reaches (a shared helper a dormant client reuses included), or that turns a kill switch on or lifts any part of a refusal, is never dormant (*(script)* `scripts/verify_pr.py` FAILs a "high, dormant" Risk on a path under `src/`, `scripts/` or `config/`, or any other high file, outside `src/po_agent/summit_variation/`); the first PR that lifts any part of a dormant client's refusal or turns its kill switch on carries a second-model review of the whole slice.
- Scope (the agent stayed inside its task): every file in step 3's list is either in the task's **Files** in `tasks/plan.md` or named in the PR's What changed with a reason tied to the task. For a PR with no plan task (audit, docs, chore), check against its Intent instead. A file with neither, or a change the task didn't ask for (a refactor, a renamed helper, an unrelated fix), is Important: out of scope (CLAUDE.md, "Do only what the task asks"; "An unrelated failure you notice: report it, don't fix it").

## 5. Local check (only when CI can't vouch for it)

CI runs `scripts/check.py` on the PR's head commit, so a green CI in step 6 is the check (decisions, 6 Nov 2026, faster shipping). Run it locally only if the PR touches `scripts/check.py`, `.github/workflows/`, `pyproject.toml` or `uv.lock`, or step 1 found the CI runs aren't for `headRefOid`; otherwise skip this step and say "local check skipped: CI on <sha>" in the report.

When it runs, on the PR branch (only if step 1 allowed switching):

```bash
uv run scripts/check.py 2>&1 | tail -3
```

Must end with `check: all passed`. Run it in the background if it may take over 2 minutes.

## 6. CI on the latest commit

```bash
gh pr checks $ARGUMENTS --watch
gh pr view $ARGUMENTS --json headRefOid,mergeable -q '.headRefOid+" "+.mergeable'
```

The `check` job passes and its run is for `headRefOid` (not an older push), and `mergeable` is `MERGEABLE`. The advisory `verify-pr` job may be red for a false positive or a body fixed since; step 2's run already judged that. If it reads `UNKNOWN`, wait briefly and read it again.

## 7. Merge (decisions, 2 Nov 2026)

Merge only if all of these hold; otherwise report and ask Joey:

- The merge is offered or made only once `check` is green on `headRefOid`: if it is still running, say so and merge on Joey's next message after it is green (decisions, 25 Nov 2026, Checkpoint S-A friction decisions).

- Steps 2-6 found nothing Important, and CI passed on `headRefOid` (plus the local check when step 5 required it).
- The `check` job passed on `headRefOid`, and `mergeable` is `MERGEABLE`.
- The PR doesn't touch the guard (`src/po_agent/mysys/guard.py`, `scripts/guard_check.py`), the hooks (`.claude/hooks/`, `.claude/settings*.json`) or CI (`.github/workflows/`). Those PRs stay Joey's to merge (*(script)* `FAIL: Joey merges this PR`; decisions, 11 Dec 2026, rule audit); every other PR passing the steps above is merged here, including docs that loosen a rule with their decisions entry (decisions, 6 Nov 2026).

```bash
gh pr merge $ARGUMENTS --merge --match-head-commit <headRefOid>
```

`<headRefOid>` is the full 40-character commit from step 6, so GitHub refuses the merge if anything was pushed after the check. Only that form, as the whole command (nothing before or after it, no `bash -c`): never squash, rebase, `--admin`, `--auto` or `--delete-branch` (the hook blocks them). Then `git -C <repo> pull -q` on `main` if the main checkout is on `main` with no tracked changes, and say "merged" in the report.

## 8. Report

Three to five lines, in Joey's language:

- Merged, or not merged and the one reason why.
- The check result (`N passed, check: all passed`) and CI result.
- Anything Important from steps 2-4, then at most five Nits.
- Anything that makes `CLAUDE.md`, `SPEC.md` or `docs/macmini-setup.md` out of date.
