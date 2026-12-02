# Live read-only look (built-in pane)

How Claude looks at live MySys by itself, read only, for any read-only use (Joey: "所有唯讀用途"), such as fixtures, the screen map or a live skip's cause (decisions, 2 Dec 2026, live read-only look; `SPEC.md` -> Boundaries -> Live site). Laptop only, in the Claude desktop app's built-in browser pane, with a MySys account that cannot write. Joey signs in; Claude never types, reads or handles a password.

Account: user name `AgentReadOnly` (Joey, 2 Dec 2026); MySys shows it as `AgentReadOnly@` followed by the company's email domain, which also passes the account check. Its password is Joey's alone: he types it in the pane; it goes nowhere else.

Checked can't write: **not required** (Joey, 2 Dec 2026). His check found write controls still shown on `AgentReadOnly`; he chose to use it as it is (decisions, 2 Dec 2026, read-only look without the can't-write check). So the account is no longer a control on MySys's side: Claude's May and Never lists below are the only one, and hold in full.

## Joey: one-time setup

1. **Create the read-only account** in MySys (admin): a user whose role can view Projects and Notes but cannot create, edit, Assign, Link, Solve, Hold or upload anything.
2. **Check it can't write.** Best: give a test-site user the same role and try Assign, Link and Create New Task there; MySys must refuse each. On live, signed in as `AgentReadOnly`, only look: a project window shows no Create New Task, a Note window no Assign, Link or Solved; if one shows, fix the role and don't press it. Open one Note and check its status and assignee are unchanged. Then write the date in the "Checked can't write" line above (a small docs PR).
3. **If MySys shows another name** for the signed-in user than `AgentReadOnly`, add it to the Account line; until then Claude stops at its account check.
4. **Sign in in the pane:** if the pane is signed in to live as any other account (an Agent account from the 10 Nov lookups or V.0), sign out of it first. Then sign in as `AgentReadOnly`. Again whenever the sign-in expires; Claude asks when it sees the login page.
5. **Install the hook change** (`tasks/live-readonly-look.patch`, below) in your own PR. Until it is merged the pane can't open live.

Claude uses none of this until steps 4 and 5 are done (step 2 is not required since 2 Dec 2026, Joey: the line above).

## Claude: each look

- **Where:** only the laptop's built-in pane (`mcp__Claude_Browser__*`). Never Playwright CLI, the agent's code, a test, Claude in Chrome or the Mac Mini (Must never #3).
- **Open:** `navigate` or `preview_start` to live's start page, exactly config/live.toml's `base_url` (the hook allows nothing else on MySys). In a `browser_batch` only reading may follow it.
- **Login page:** the sign-in expired. Stop and ask Joey to sign in. Type nothing on it, not a user name, not a password, not any account's: the hook can't see which page is open, so this rule is the only control there.
- **Account check first:** before any click, typing or key, read the signed-in user's name on the page. Not exactly the Account above, or not found: stop, touch nothing, tell Joey.
- **May:** read (`find`, `read_page`, `get_page_text`, screenshots); type a search term (an internal number, PO number or client ref) into a list's search box; click a search button, a result row, a tab, a paging control, or a Note in a list to open its window.
- **Never:** a button that saves, submits or writes (Create New Task, Assign, Link, Solved, Hold, Submit, an upload), any other field, a filter or select, anything in CLAUDE.md Must never #2, or a MySys window's close (X). To clear the screen, open the start page again or close the pane tab. A filter Joey wants changed, he changes by hand.
- **Values:** what Claude reads also sits in the session's transcript on the laptop, as every pane read does. Anything kept goes only in `private/captures/live/<task>/` as files Claude writes (page text, the values a fixture needs). A pane screenshot is seen by Claude but isn't saved as a file: when a screenshot file is needed, Joey takes it. Chat, messages to sessions, side-session notes, commits, PRs and `action_summary` text name only file paths and fake values: "Types the search term", never the value.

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

**It allows:** `navigate` and `preview_start` (also inside `browser_batch`) to live's start page, read from config/live.toml's `base_url` and matched character for character. The hook checks that value's shape (https, a one-label MySys host, so not the test site, no port or user info; `/index.php`; no fragment) and blocks if config/live.toml is missing or unreadable (fails closed). No new file names the live host.

**It tightens:** `navigate` and `preview_start` take only `http://` or `https://` addresses, `back` or `forward`; a relative or scheme-less address (`?task=...`, `/index.php?...`, `docs.python.org`) is now blocked, since it would resolve against an open live tab. In a `browser_batch`, after live's start page only `get_page_text`, `read_page`, `find`, `tabs_context`, a screenshot or zoom, or the start page again may follow, so the account check comes before any click, typing or key.

**It still blocks:** any other MySys address (an added query or fragment, http, another case or spelling, the test site), a MySys address anywhere else in a pane input (typed text, a `find`, another key), WebFetch to MySys, Claude in Chrome, and the pane's `javascript_tool`, `form_input` and `read_network_requests`. Clicks and typing in their own calls still pass, as before: the hook can't tell a search click from a write, or the login page from a search page, so the read-only account is the control on MySys's side, and the rules above are Claude's.
