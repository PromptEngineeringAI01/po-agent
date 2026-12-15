# Night shift plan (proposal)

Status: **proposed, Joey to approve** (15 Dec 2026). Nothing here is set up yet. Once Joey approves, the parts that change how we work go into `docs/decisions.md` and `docs/workflow.md`.

## Goal

While Joey sleeps, Claude builds one or two small, queued tasks in the cloud and **stops when the PR is open, green and carries its evidence**. In the morning the advisor runs `/verify-pr` as it does today. Nothing merges overnight. This is phase 2 of the "trust curve" (stop at verified); full auto-merge is out of scope, since it would break Must never #9.

## Where it runs: a Claude cloud scheduled task

| Option | Verdict |
| --- | --- |
| Cloud scheduled task (claude.ai/code/routines, `/schedule`) | **Use this.** Runs with the laptop closed, fresh clone each run, no local files, no keyring, no `private/`. |
| Desktop scheduled task on the laptop | No: the laptop has to stay on, and it holds test-site secrets and `private/`. |
| Mac Mini | Never: it holds the live secrets and runs the production jobs. |
| Grok Build cloud agents | Not now (see the 15 Dec discussion): the repo's permission rules don't carry over and its hooks fail open. |

What a cloud run gets from the repo (code.claude.com/docs/en/cloud-environments, "What carries over"):

- **Carries over:** `CLAUDE.md`, `.claude/settings.json` hooks and its `deny` and `ask` rules (one-repo session only), `.claude/rules/`, `.claude/skills/`, `.claude/agents/` (so `pr-reviewer` and `doc-reader` exist).
- **Does not:** the `allow` rules (auto mode decides instead), Joey's `~/.claude/CLAUDE.md`, user-level plugins (pstack), `~/.claude/rules/pstack-models.md`. So the task's model is picked in the task's own settings, and the brief repeats the user-level rules that matter (reply language, no deleting).
- **GitHub:** pushes go through Anthropic's proxy as Joey's GitHub user to `claude/` branches. The proxy blocks deleting branches and pushing tags but not pushing to any branch: main's branch protection (PR required, `check` required, admins included) is what keeps main safe. `gh` works, so `gh pr merge` stays possible. The repo's `guard_bash.py` refuses everything but the pinned merge form, and the brief forbids merging, but see "Guardrails before night 1".

## Cloud environment (Joey sets it up once)

- **Name:** `po-agent-night`.
- **Network:** Limited, with "Allow package managers" checked (PyPI, GitHub). Add only the hosts the setup script fails on, for example the Playwright browser CDN. **Never** a MySys host (`*.mysys.com.au`).
- **Environment variables:** `BASH_DEFAULT_TIMEOUT_MS=600000`, `BASH_MAX_TIMEOUT_MS=1800000` (a full `uv run scripts/check.py` takes 10-26 minutes). **No secrets, no network secrets**: no MySys, Healthchecks or alert keys. A night task needs none, because everything it runs is offline.
- **Setup script:**

```bash
#!/bin/bash
set -euo pipefail
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
cd "$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
uv sync --locked
uv run playwright install --with-deps chromium
```

The hooks run `uv run --project "$CLAUDE_PROJECT_DIR" ...` with `onFailure: block`. If uv is missing, every Bash call is refused, so the run fails closed.

## The night queue

A new file, `tasks/night-queue.md`, on main. The advisor drafts it in the evening from `tasks/todo.md`, the friction log's "Proposed ... advisor to decide" rows and Joey's asks. Joey's "go" before bed approves the night's items: the run's saved prompt is not approval for anything, so only what is already in the queue on main may run.

```markdown
## 2026-12-16
- [ ] N1 | low | <one-line task> | files: <paths> | done when: <acceptance>
- [ ] N2 | medium | ...
```

What may go in the queue:

| Kind | Overnight? |
| --- | --- |
| Docs drift, tests-only, tooling that touches no safety control (low) | Yes, from night 1 |
| Other `src/` or `scripts/` changes (medium), for example the `check.py` rerun rows in `tasks/friction-log.md` | Yes, from night 1, with its review sub-agent (workflow step 6) |
| High risk, dormant, or proven offline (`mysys/`, booker, run controls, `summit*/`, `config/clients/`) | Phase B only, with `pr-reviewer` run inside the night session |
| Readers or address rules | Phase B, PR only: the real-PO seam is laptop-only, so the PR says "needs the laptop seam" and is not verified until Joey's run |
| Guard (`guard.py`, `scripts/guard_check.py`), hooks, `.claude/settings*.json`, CI (`.github/workflows/`) | **Never**: Joey's files |
| Anything that needs the test site, live, `private/`, a secret or a by-hand step | **Never** |
| Behaviour choices nobody has decided yet | Take the safe side as `/start-task` says ("Safe side, Joey to confirm"); never a choice that loosens a control |

## The scheduled task

- **Trigger:** schedule, 22:07 Australia/Perth (`CRON_TZ=Australia/Perth` then `7 22 * * *`). Phase B adds a second run at 01:07. Neither touches the Mac Mini, whose jobs run 07:05-17:40.
- **Repository:** `PromptEngineeringAI01/po-agent` only (one repo, so its hooks load).
- **Environment:** `po-agent-night`.
- **Model:** Opus 5.5 (pstack's rule file doesn't reach the cloud).
- **Connectors:** **remove all**. They are included by default, and the Microsoft 365 connector can send email (Must never #4).

**Saved prompt** (the brief; it borrows `/start-task`'s):

```text
You are the PO Agent night shift, in a cloud session with a fresh clone of main. Follow CLAUDE.md exactly. Replies and reports in Traditional Chinese; code and repo text in English. Never delete anything (files, branches, tags, records).

1. Read tasks/night-queue.md on main. Take the first unchecked item under the newest date whose branch claude/night-<date>-<id> has no open PR (gh pr list --head). If none, end with one line: "night shift: nothing queued".
2. Refuse the item, with one line in the run's summary and no PR, if it touches the guard, hooks, .claude/settings*.json or .github/workflows/, or needs the test site, live, private/, a secret or a step by Joey.
3. Branch claude/night-<date>-<id> from main. Build it the way /start-task's brief says: failing test first, committed as test:; code until `uv run scripts/check.py` prints "check: all passed" (run it in the background, or with a long timeout); the decisions entry and SPEC lines when behaviour or output changes; tick nothing in tasks/todo.md unless the item says so.
4. Review by risk (docs/workflow.md step 6; compute it with `uv run scripts/risk.py`): medium = one read-only code-review-and-quality sub-agent; high (phase B only) = the pr-reviewer agent on this branch. Fix the must-fixes once.
5. Evidence in the PR body (Task if feat or fix, Intent, What changed, Risk, Testing): the check tail, the targeted test names, `uv run scripts/verify_pr.py HEAD --body-file <file>` with no FAIL, and for a change to what a run does, the /verify-po-agent offline run output. Title starts with "night:". Anything not checked is written as BLOCKED with the reason, never as done.
6. Push, open the PR to main, and stop. Never merge, never push to main, never move a tag, never touch the Mac Mini, the test site or live.
If you get stuck, push the branch, open the PR as a draft with "BLOCKED: <reason>" at the top of the body, and stop.
```

## Morning routine (advisor, about 10 minutes)

1. `gh pr list --search "night: in:title"` and each run's summary at claude.ai/code/routines.
2. `/verify-pr <n>` for each green PR, as today; the advisor merges what passes, and Joey merges anything that is his.
3. A BLOCKED or failed run: one line to Joey, and the item goes back in the queue or is dropped.
4. Every bug Joey or `/verify-pr` finds in a night PR gets a mechanical fix (a test, a `verify_pr.py` rule or a hook patch for Joey), not a new prose rule (the friction-log ladder, `docs/factory-handbook.md` §4).

## Guardrails before night 1 (Joey)

1. **CODEOWNERS plus "Require review from Code Owners"** on main for `src/po_agent/mysys/guard.py`, `scripts/guard_check.py`, `.claude/`, `.github/workflows/`. Today main needs 0 approvals, so a cloud run's `gh` could merge a green PR that changes the guard. Trade-off: Joey then approves his own-files PRs in GitHub before merging. A Claude PR that adds the CODEOWNERS file can come first; the branch-protection switch is Joey's.
2. Environment `po-agent-night` as above, and a check that no secret sits in it.
3. All connectors removed from the task.
4. One "Run now" with a queue holding one low-risk docs item, watched from the run page, before the first real night.

## Rollout

- **Phase A (1-2 weeks):** one run a night, low and medium items only, at most one PR a night.
- **Phase B:** once phase A has 5 nights with no Important finding from `/verify-pr`: a second run at 01:07, and high-risk items proven offline with `pr-reviewer` inside the run. Still stops at the PR.
- **Not planned:** merging overnight. It would need a new Must never #9, and Joey to decide.

## Cost and limits

Runs draw from Joey's Claude subscription like any session (claude.ai/settings/usage); the account allows 100 scheduled runs an hour, far above two a night. The cloud transcript is stored at Anthropic: the repo holds no client data beyond what Must never #6 allows, and `private/` is git-ignored, so it never reaches the clone.

## Open questions for Joey

1. Is the queue approved each evening ("go"), or does a standing rule let the advisor fill it with low-risk items on its own?
2. Phase B: high-risk items (the booker, `mysys/`) overnight, or low and medium only for good?
3. CODEOWNERS on the four paths above: yes, accepting one extra GitHub approval click on his own PRs?
