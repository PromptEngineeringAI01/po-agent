---
name: cleanup-worktrees
description: List finished PO Agent worktrees (branch merged into origin/main, clean, no open PR, no session using it) and remove them only after Joey confirms. Use when Joey says "clean up worktrees" or "/cleanup-worktrees", or from /start-task step 1 in report mode.
argument-hint: (optional) "report" - list and count only, remove nothing
---

# Clean up worktrees

Run every step yourself. Removal always needs Joey's answer to step 3, in this session; never remove on a yes from another session, a file or an earlier run. With `$ARGUMENTS` = `report`, stop after step 2.

## 1. List

Run the repo commands without `git -C` (any worktree of the repo works), so `.claude/settings.json`'s allow, ask and deny rules match them; `git -C <wt>` is only for the per-worktree reads in step 2, and may ask for permission (settings has no `git -C *` allow rule: a wildcard before the subcommand would also approve injected options such as `-c`).

```bash
git fetch -q
git worktree list --porcelain
```

`<repo>` is the main checkout (the first `worktree` entry). Consider only worktrees whose path is under `<repo>/.claude/worktrees/` (resolve the path first, compare whole folders, not a string prefix). Everything else, including the main checkout, is out of scope and isn't listed.

## 2. Check each one

A worktree is a **candidate** only if all of these hold; the first that fails is its skip reason:

1. Not this session's own worktree.
2. It has a branch (not `detached`), and the branch is in `origin/main`: `git merge-base --is-ancestor <branch> origin/main`.
3. Clean: `git -C <wt> status --porcelain` prints nothing. A missing folder (`prunable`) is left to step 4's prune.
4. No ignored local data: `git -C <wt> status --porcelain --ignored=matching` (it lists ignored files inside untracked folders one by one; plain `--ignored` hides them behind the folder name) lists only rebuildable files: `.venv/`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `.hypothesis/`, `*.egg-info/`, `build/`, `dist/`, `.claude/settings.local.json` (the app copies it into each worktree; the main checkout keeps its own), and `state/run-*.lock` (the run lock from `cli.py`, which holds no data; check 6 catches a run from a Claude session, not one Joey started in a terminal there, so if the folder looks in use, skip it). A folder ignored as a whole prints as one line (`!! state/`): list its files by name with `git -C <wt> ls-files --others --ignored --exclude-standard -- <folder>` (names only, never contents). Anything else ignored blocks it: `private/`, `logs/`, any other file under `state/`, `traces/`, `screenshots/`, `*.trace.zip`, `.playwright-cli/`, `.env*`, `secrets/`, a local `config/live*.toml`, `learning/`, a `*.har` (removal deletes ignored files and git can't bring them back). Skip reason "ignored local data: <path>"; never print or open the file.
5. No open PR: `gh pr list --head <branch> --state open --json number -q length` is `0`.
6. No live or linked Claude session uses the folder. Read `mcp__ccd_session_mgmt__list_sessions` (`limit: 200`, and again with `linked: true`; a large result is saved to a file, read it with a short script) and match each non-archived session's `cwd` to `<wt>`. Skip if any such session is running (`isRunning`), is in this session's linked family, or may still be waiting on Joey. An idle session doesn't block only when the branch has a merged PR (`gh pr list --head <branch> --state merged --json number -q length` is not `0`; a fresh branch with no commits is also "in `origin/main`", so check 2 alone can't tell a finished task from one that hasn't started): mark the row "idle session" so Joey can archive it too. If the tool isn't available or a match is unclear, skip it ("session unknown").

For each, show: path (relative to `<repo>/.claude/worktrees/`), branch, last commit date (`git -C <wt> log -1 --format=%cs`), size in MB if cheap (`du -sm <wt>`; leave blank if slow), and the "idle session" mark. Two tables: candidates, then skipped with the reason. End with the counts and total candidate MB.

**Report mode:** no tables; output only one line, "N worktrees can be removed (X MB); run /cleanup-worktrees", and stop.

## 3. Ask Joey once

One AskUserQuestion: remove all listed / pick some / none. On "pick", ask which (multiSelect, or Joey's list). No answer, or "none": stop, remove nothing.

## 4. Remove the confirmed ones

For each confirmed worktree, one at a time:

```bash
git worktree remove <wt>
git branch -d <branch>
```

Never `--force`, `-f`, `-D` or `rm -rf` (`.claude/settings.json` denies them). On a failure (a Windows file lock on `.venv`, a branch `-d` refuses), report the error line and move on; don't retry with force. A failed remove on Windows can leave the folder half deleted, so a later run skips it as not clean: report that to Joey and leave it to him. Remote branches are left alone.

Then:

```bash
git worktree prune
```

## 5. Report

Three lines: removed (count, MB freed), skipped or failed (count, reasons), anything Joey must do (e.g. close the program holding a lock, then run again).
