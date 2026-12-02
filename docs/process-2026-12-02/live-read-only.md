# Live screens for fixtures: options (for Joey to choose)

**Status:** options only, nothing changed (decisions, 2 Dec 2026, leaner process). The rule and hook changes are Joey's.

**The ask** (Joey, 2 Dec 2026): "claude can login to read only agent account", so Claude can take the live screenshots a fixture needs (for example 10.8's) without Joey doing each one.

## What can't change

- **Claude never types a password into a site.** This is Claude's own safety rule, not a repo rule, and no setting, hook or decisions entry lifts it. So "Claude logs in" can only mean: a sign-in that Joey (or his password manager) does, and Claude works in the signed-in browser afterwards.
- Every value read stays in `private/`; nothing from live goes into a committed file, a PR or run output (CLAUDE.md Must never #6). `scripts/real_data.py` now backs this up at commit.

## Today

- CLAUDE.md Must never #3: never touch live in code, config, tests or commands; never log in to live from any test, command or seam.
- `SPEC.md` -> Boundaries, Live site: one standing exception (10 Nov 2026): after Joey logs in to live himself in the built-in pane, Claude may read the Projects search, a project's page and its Tasks list, typing only an internal number and clicking only the search, a result row and tabs. V.0 (30 Nov 2026) widened it once for four Agent 3 screens, Joey clicking.
- `.claude/hooks/guard_browser.py`: blocks Claude from navigating the pane to any MySys address, so Joey always opens the page; clicks and typing in the pane pass (for the 10 Nov lookups).

## The options

| | A. Read-only account, Joey signs in (recommended) | B. Standing "Claude only looks" with the agent account | C. Keep as is |
|---|---|---|---|
| Who signs in | Joey, once per session, in the built-in pane, as a new MySys user with **view-only rights** (MySys admin sets it up) | Joey, in the pane, as Agent 1/2/3 | Joey |
| What Claude does | Opens the pages it needs and reads them (read_page, get_page_text, screenshot); may click navigation (search, a result row, tabs, a Note in the list) | Only reads the page Joey opened; no clicks, no typing | Nothing on live; reads what Joey saves in `private/` |
| What stops a write | **MySys itself**: the account has no right to write, so even a wrong click can't save | Rules only (CLAUDE.md, SPEC); the agent account can write | Joey |
| Joey's time | One sign-in per session (the pane keeps the sign-in) | One sign-in and every navigation | Every screenshot |
| Needs | MySys admin: a view-only user, its rights checked by Joey once (try a write by hand: it must be refused). Must never #3: one more exception line ("read live in the built-in pane, signed in by Joey as the view-only account; values only in `private/`"). `SPEC.md` -> Live site: the same, replacing the per-screen exceptions. `docs/decisions.md`: a dated entry. `guard_browser.py`: let `navigate` reach the live host's read pages (Note Pool list, Projects, a project, a Note window), still blocking the test site and every other MySys address; tests in `tests/test_hooks.py`. Joey's PR (hooks). | Must never #3 and `SPEC.md` lines, a decisions entry; no hook change (Claude can't navigate there anyway) | Nothing |
| Risks | The account's rights are the one control: if it can write, it's option B with more reach. Client data enters Claude's context (already allowed by `SPEC.md` assumption 2, `private/` only). A session that reads live may copy a value into a test: `scripts/real_data.py` blocks it at commit only if the value is in `private/` or is a postcode. | A wrong click by the agent account can write to live; only the rules stop it | None new |

**Recommendation: A**, if MySys can give a user view-only rights; else C. A moves the "no write" guarantee from rules to MySys, which is the only control that holds when a click goes wrong. B adds reach without a hard stop, so it isn't worth it.

## What Joey would do for A

1. Ask the MySys admin for a view-only user (no Assign, Link, Create Task, Variation, Hold or Solve rights); test one write by hand and see it refused.
2. Tell the advisor "go A": a session then writes the decisions entry, the `SPEC.md` -> Live site and CLAUDE.md Must never #3 lines and the `guard_browser.py` patch with its tests, for Joey to merge (hooks are his).
3. Store nothing anywhere: the sign-in is Joey's, in the pane, each session.
