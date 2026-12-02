# Process changes, 2 Dec 2026

Why and what was decided: `docs/decisions.md` (2 Dec 2026, leaner process). The rules themselves live in `docs/workflow.md` v5.27 and `.claude/skills/start-task/SKILL.md`; this folder holds only what Joey applies by hand and what was scoped, not built.

## Patches for Joey (`.claude/` outside `skills/` is his; Must never 9)

Apply from the repo root on a branch, run `uv run scripts/check.py`, open a PR:

```powershell
git apply docs/process-2026-12-02/verify-pr-skill.patch.txt
```

```powershell
git apply docs/process-2026-12-02/pr-reviewer-agent.patch.txt
```

```powershell
git apply docs/process-2026-12-02/settings-allow.patch.txt
```

| Patch | What it changes | Until it is applied |
|---|---|---|
| `verify-pr-skill.patch.txt` | `/verify-pr` step 3 names the real-data rule (a FAIL in an already-pushed commit goes to Joey); step 4 accepts "high, dormant" with the medium review when the two cited lines hold, and says a task PR bumps no version | A "high, dormant" PR stops at `/verify-pr` for the missing second-model findings, so its merge is Joey's |
| `pr-reviewer-agent.patch.txt` | `pr-reviewer` may run `git diff <base>..<branch>` for a slice review at the task that wires a dormant slice in | The advisor reviews the wiring task's own PR only |
| `settings-allow.patch.txt` | Six read-only allow rules (below) | Those calls keep asking |

### The allow rules (`/fewer-permission-prompts`, 50 most recent transcripts)

| # | Pattern | Count | Notes |
|---|---|---|---|
| 1 | `Bash(uv run scripts/verify_pr.py *)` | 21 | The mechanical PR check; reads git and the PR body. Same trust as the allowed `uv run scripts/check.py *` (both run repo code) |
| 2 | `mcp__ccd_session_mgmt__list_events` | 19 | Reads a linked session's events |
| 3 | `mcp__ccd_pr__get_status` | 12 | Reads a PR's status |
| 4 | `mcp__ccd_session_mgmt__list_sessions` | 8 | Lists sessions |
| 5 | `mcp__ccd_session_mgmt__get_session` | 3 | Reads one session |
| 6 | `Bash(uv run scripts/real_data.py *)` | new | Sessions now run it (through `verify_pr.py`) before every push |

Left out: `grep`, `head`, `sed`, `cat`, `ls`, `tail`, `wc`, `cut`, `sort`, `find`, `diff` and every git and gh read (Claude Code already allows them); `gh api` (in `ask` on purpose); `python`, `bun`, `bunx`, `awk` and `uv run python` (they run any code); `git add`, `commit`, `apply`, `config`, `push`, `cp`, `mkdir`, `rm`, `curl` (they write or reach out); the browser tools (few calls, and `guard_browser.py` gates them).

## Scoped, not built

### Test-site reset (workflow step 10)

Today each batch of test-site runs waits for Joey's reset (`docs/workflow.md` 6.1): cancel every non-cancelled Compaction Test task of the 3 trial POs, leave exactly one Pending Note per trial PO in the Agent Pool, nothing assigned to the agent. What automating it would take:

- **Cancel** is on Must never #2's list, for the agent and for Claude, so a reset script needs its own Cancel exception: test site only (`config/test.toml`), only a Compaction Test task whose PO is one of the 3 trial POs, through `guard.py` as a pinned action. That is a guard and CLAUDE.md change, Joey's.
- **Placing a fresh trial Note** isn't written down yet (6.1, "Placing a fresh trial Note": open questions on the New Note form and the PDF upload), so it can't be scripted until someone maps it on the test site.
- **Moving extra Notes out of the Agent Pool** is the existing pool return (an Assign), already guarded.

Suggested order if Joey wants it: map the New Note form (by hand, Claude observing), then a spec slice and a decisions entry for the test-site-only Cancel exception, then a `po-agent reset --site test` command built like any other task, with seam 2 runs as its proof. Until then: one reset per batch, at its end.

### Live screens for fixtures

`live-read-only.md` (options A, B, C; recommendation A, a view-only MySys user that Joey signs in).
