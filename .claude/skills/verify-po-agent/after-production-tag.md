# After the production tag moves: the first live hourly run

The Mac Mini runs whatever commit the `production` tag is on; only Joey moves it. The first live hourly run after the move is the change's live proof (decisions, 3 Dec 2026). **Joey runs every command, on the Mac Mini as `poagent`. Claude never runs them, never reads live, and only says what to compare** (CLAUDE.md Must never #3).

## Before the tag moves (Claude, in the release summary)

For each change in the release, write an "expect" list from its PR's offline evidence (this skill's Drive):

- Which client's run shows it, and at what minute past the hour (CLAUDE.md -> Now has the current run minutes).
- Which lines change: a new or changed `INFO` text, `NOTE` outcome or reason, `ALERT` kind or step, `RUN_SUMMARY` field, `POOL` line; or "no printed change" for an internal one, then which trace step names (`read_back.*`, a guard action) show it.
- What must not change: the other clients' runs, exit code 0 for a normal run, no new `ALERT` kind.

## Joey's check (Mac Mini, `poagent`, after the first run of each affected client)

```zsh
cd ~/po-agent && uv run --no-sync scripts/macmini_status.py --since HH:MM
tail -50 ~/Library/Logs/po-agent/runs.log
```

`HH:MM` = when the tag moved. Find the first run after it: `=== <time> macmini-run.sh run live [summit|summit_variation] ===`, through its `RUN_SUMMARY`.

| Compare | Against |
|---|---|
| The run started and finished | `macmini_status.py`: last run with an exit code, no missed slot after the move, `overall: OK` |
| `RUN_SUMMARY` `exit_code` | 0, unless the change expects otherwise |
| `INFO` / `NOTE` / `ALERT` / `POOL` lines | the expect list: the changed line is there with the expected outcome, reason or step; nothing else new |
| A booking (if the run booked) | the Note in MySys as the Feature Map's end state for that client (task, PDF, On Hold or Variation and owner, Note Linked / Solved / assigned) |
| Internal changes | `grep <run_id> ~/Library/Logs/po-agent/trace/<YYYY-MM-DD>.jsonl`: the expected step names, all `pass` |

A run with no eligible Note proves only that the run starts and finishes: wait for the first run that reaches the changed step. A miss: `docs/ops-runbook.md` (Joey fixes and decides the restart).

## What comes back to Claude

Only what holds no client data: `macmini_status.py` output, `RUN_SUMMARY` counts and exit code, outcome and reason words, `ALERT` kinds and steps, and Joey's "matches" or "doesn't match". Never a Note ID, PO number, pln, address or Note text in chat, a PR or an issue (Must never #6).
