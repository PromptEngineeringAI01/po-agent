# Live read-only look (built-in pane)

How Claude looks at live MySys by itself, read only, for fixtures, the screen map and a live skip's cause (decisions, 2 Dec 2026, live read-only look; `SPEC.md` -> Boundaries -> Live site). Laptop only, in the Claude desktop app's built-in browser pane, with a MySys account that cannot write. Joey signs in; Claude never types, reads or handles a password.

## Joey: one-time setup

1. **Create the read-only account** in MySys (admin): a user whose role can view Projects and Notes but cannot create, edit, Assign, Link, Solve, Hold or upload anything.
2. **Check it can't write**, signed in as that user: a project window shows no Create New Task button, and a Note window shows no Assign, Link or Solved control. If any shows, fix the role; don't press it to test. Open one Note and check its status and assignee are unchanged afterwards.
3. **Its name** is in the "Account" line below (staff user names may be committed: decisions, 23 Nov 2026). If MySys shows the signed-in user under another display name, Claude stops at its account check and Joey adds that name here in a small docs PR.
4. **Sign in in the pane:** if the pane is signed in to live as any other account (an Agent account from the 10 Nov lookups or V.0), sign out of it first. Then sign in as the read-only user. Do this again whenever the sign-in expires; Claude asks when it sees the login page.
5. **Install the hook change** (`tasks/live-readonly-look.patch`, below) in your own PR. Until it is merged the pane can't open live, and until steps 2, 4 and 5 are done Claude doesn't use this.

Account: user name `AgentReadOnly` (Joey, 2 Dec 2026). Its password is Joey's alone: he types it in the pane; it goes nowhere else.

## Claude: each look

- **Where:** only the laptop's built-in pane (`mcp__Claude_Browser__*`). Never Playwright CLI, the agent's code, a test, Claude in Chrome or the Mac Mini.
- **Open:** `navigate` or `preview_start` to live's start page, exactly config/live.toml's `base_url` (the hook allows nothing else on MySys). The login page means the sign-in expired: stop, ask Joey to sign in, and type nothing.
- **Account check first:** before any click, read the signed-in user's name on the page. Not exactly the Account above (`AgentReadOnly`), or not found: stop, touch nothing, tell Joey.
- **May:** read (`find`, `read_page`, `get_page_text`, screenshots); type a search term (an internal number, PO number or client ref) into a list's search box; click a search button, a result row, a tab, a paging control, or a Note in a list to open its window.
- **Never:** a button that saves, submits or writes (Create New Task, Assign, Link, Solved, Hold, Submit, an upload), any other field, a filter or select, anything in CLAUDE.md Must never #2, or a MySys window's close (X). To clear the screen, open the start page again or close the pane tab. A filter Joey wants changed, he changes by hand.
- **Values:** screenshots and page text only in `private/captures/live/<task>/` (laptop). Chat, messages to sessions, side-session notes, commits, PRs and `action_summary` text name only file paths and fake values: "Types the search term", never the value.

## The hook change (Joey's to apply)

`.claude/hooks/` is Joey's to change by hand, so the change comes as a tested patch: `tasks/live-readonly-look.patch` (`guard_browser.py` and `tests/test_hooks.py`; no `settings.json` change). Apply it on a branch from `main` and run the hook tests:

```powershell
git switch -c chore/live-readonly-hook main
```
```powershell
git apply tasks/live-readonly-look.patch
```
```powershell
uv run pytest tests/test_hooks.py -q
```

**It allows:** `navigate` and `preview_start` (also inside `browser_batch`) to live's start page, read from config/live.toml's `base_url` and matched character for character. The hook checks that value is https, a MySys host that isn't the test site, `/index.php` and no fragment, and blocks if config/live.toml is missing or unreadable (fails closed). No new file names the live host.

**It still blocks:** any other MySys address (an added query or fragment, http, another case or spelling, the test site), a MySys address anywhere else in a pane input (typed text, a `find`, another key), WebFetch to MySys, Claude in Chrome, and the pane's `javascript_tool`, `form_input` and `read_network_requests`. Clicks and typing still pass, as before: the hook can't tell a search click from a write, so the read-only account is the control on MySys's side, and the rules above are Claude's.
