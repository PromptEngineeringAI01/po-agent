# MySys screen map (test site)

**Version:** 1.17 · 3 Dec 2026 (moves only at a checkpoint, not per PR, from 2 Dec 2026: decisions, 2 Dec 2026, leaner process; a task PR changes the rows only. 1.17: Checkpoint V-C: row 35, a Variation header's `↳` is text in its innerText, not in the accessibility tree (live read-only look, 3 Dec 2026; decisions, 3 Dec 2026, Agent 3 guard: stage owner and sub-row arrow); 1.16: row 01's Date cell, `<day> <Mon> <year> <hh>:<mm>`, is the email's received time (Joey), read for Agent 3's latest sent (decisions, 1 Dec 2026, Agent 3 Note Pool list); 1.15: row 35's Tasks read for Variations as built (task 10.6): the Owner column rule and the header read as the guard's; 1.14: Agent 3 flags 4 and 6 closed by Joey's own DevTools look on live, read only: the Active Stage owner is a `span.btn.btn-mini` bound to `click: $root.assignTask`, and Client Documents' file input is a Fine Uploader input at opacity 0 over the Upload button, visible to Playwright, so the upload needs no hidden-target exception; 1.13: Agent 3 flags 1 and 3 answered by Joey: the `NO_VARIATION_BUTTON` skip is wanted, Attach client file stays ticked (decisions, 1 Dec 2026, V.0 flags 1 and 3 answered); 1.12: Agent 3 V.0, rows 35-39: the Tasks table's Variation button and sub-rows, the New Variation form, a Variation's detail, Active Stage and the Assign Stage Owner dialog, proposed guard targets for 10.1 and nine flags; test site and live read-only (decisions, 30 Nov 2026, V.0 live read-only screens); 1.11: row 30, the agent presses the Assignee block's `unlinkUser` Unlink to return a taken `---` Note, guard action `unlink_assignee`; Joey saw no email from his test press (decisions, 27 Nov 2026, Summit `---` return by the Assignee Unlink); 1.10: row 26, live's Source select loads its options only when opened (decisions, 27 Nov 2026, Source options load on open); 1.9: row 15b, the pool return's log line can read "Unassigned from <agent> to" with an empty target (decisions, 26 Nov 2026, pool return log line); 1.8: row 32's Creator note, the creator table now says Alison Wells (decisions, 26 Nov 2026, Summit names from MySys); 1.7: Live: Summit S.0, rows 30-34, Joey's by-hand look for SPEC open questions S3-S6 and the Creator select (decisions, 26 Nov 2026, S.0 live findings); 1.6: row 02, a live Summit email Note's window, from Joey's 25 Nov 2026 live screenshots (task 9.12); 1.5: row 01's live Subject/Note and Source cells for email Notes, from Joey's 23 Nov 2026 live screenshot (task 9.11 review); 1.4: the Documents upload block after an upload (row 09) and where its PDF lands (row 19): the agent uploads to Documents, not PO Documents (decisions, 12 Nov 2026, upload to Documents); 1.3: slice M0b.2, rows 19, 20, 23 and 24, the label anchors for every weak Create New Task field and the Hold confirm button, the upload saved only by Submit; open items 2, 4, 5, 8 and 10 closed (decisions, 3 Nov 2026); 1.2: slice M0b.1, rows 25–28, 15b and the row-26 anchors; rows 21–22 not mapped and row 23 moved to M0b.2 (decisions, 25 Oct 2026); 1.1: corrections from the captures: one Creator field, the Note body is one line, the Note Pool joins title and body and sorts newest first; denylist note; open items moved to `SPEC.md` → MySys screen rules and slice M0b) · **Source:** the Stage 3A walkthrough (`docs/workflow.md`), rows 01–16, captured with Playwright CLI on 16 Oct 2026, slice M0b.1 (rows 15b, 25–28) on 25 Oct 2026, and slice M0b.2 (rows 19, 20, 23, 24) on 3 Nov 2026 (snapshots and screenshots in `private/captures/test/`, laptop only). No live captures yet (Stage 3B is view-only and optional for the MVP).

Every value below is **fake**. The real captures stay in `private/`. **The test site's 3 trial POs are real B1 POs** (16 Oct 2026), so test-site captures and screenshots are real data too: never commit them.

| Fake value | Stands for |
|---|---|
| `2600001B` | a client internal number |
| `2600001B/048` | its PO number |
| `2600001B_048_1.pdf` | the PO PDF attached to the Note |
| `300001` | a Note ID |
| `pln_10001` | a project |
| `tsk_200001` | a task |
| `Lot 123 (#45) Sample Lane Sampleville 6000 WA` | a project address |
| `<project creator>`, `<user>` | a person's name |

Names kept as they are, because the agent uses them: the agent's account **Agent 1 (B1 Homes)** (on live since 30 Nov 2026, on the test site since 1 Dec 2026, login unchanged: decisions, 30 Nov 2026 and 1 Dec 2026), the pool **Agent Pool** (test) / **PO Allocation Pool** (live), the Creator **Perth Scheduling**, the company **B1 Homes**, the office **Prompt Engineering Pty Ltd**. The test-site captures below were made before 1 Dec 2026 and show the account's old name **Agent 1 (MySys Only)**: read it as the agent's account.

## How MySys behaves (every screen)

- **One page, many windows.** The page title changes with the module (`Test Prompt Engineering - Note Pool`, `- Projects`, `- Tasks`), but the URL stays `…view=management&tmpl=component`. Notes, projects, Create New Task, Hold Task and PDF previews open as **floating windows**, each with a heading and `Close` / `Maximize` / `Minimize` controls (role `generic`, names "Close", "Maximize", "Minimize"), and an entry in the bottom taskbar with its own "Close".
- **Minimised windows stay in the page.** Their controls are still in the DOM but hidden. **Scope every locator to its window** (by the window's heading, e.g. "Note 300001 …", "Create New Task", "Hold Task: tsk_200001"), and close the windows the agent opened when it's done with them.
- **Generated ids change on every load:** e.g. `#project_list_<digits>`, `[id="p_<digits>.<digits>"]`, `[id="<digits>.<digits>_s_po_1_6"]`. Never use them. Several fields have no accessible name and only got a position-based locator (marked **weak** below): the agent needs a locator anchored on the field's visible label inside its window.
- **Focus can land on a dangerous button.** After Assign re-renders the Note window, keyboard focus was on the assignee's **Unlink**. The agent never sends key presses to whatever has focus; it acts only through named, guarded locators.
- **Uploads:** the agent calls `set_input_files` on the file input. (While Playwright CLI is attached, clicking Upload opens no dialog: the file chooser is intercepted. That only affects mapping.)
- **A banner may say the connection is lost.** Through the whole M0b.1 session the page showed "Your internet connection appears to be disconnected. Any changes you make may not be saved.", even after a reload, while every action still worked. The agent ignores it and relies on its read-backs.
- **Empty lists say different things:** Note Pool "No record could be found."; Projects "No record found.".

### Danger: never press or target

| Control | Where | What it does |
|---|---|---|
| button "Discard" | Note window, Status buttons | Discards the Note |
| button "Unlink" (two of them after linking) | Note window: beside Assignee, and beside the project | Unassigns the Note (assignee becomes blank, no pool); removes the project link |
| button "Change Project" | Note window, after linking | Relinks the Note to another project |
| button "Pending" | Note window, once Solved | Reopens the Note |
| button "Cancel" | Project → task row | Cancels the task |
| button "Undo Cancellation" | Project → cancelled task row | Reinstates a cancelled task |
| button "Un-Hold" | Project → on-hold task row | Releases the hold |
| cell "close" (×) beside the attached file | Create New Task → Documents (and PO Documents) | Removes the document |
| "close" beside Task Client | Create New Task → Compaction Test | Clears the task client |
| any checkbox | Hold Task dialog (reminder, reset turn-around time, related tasks) | Changes the hold or holds other jobs |
| "close" ("Delete") and "edit" cells, row checkboxes, "Document Actions" | Project → Documents tab (row 19) | Deletes or changes a document |
| "Save", "Complete", every Upload, any field | Task detail screen (row 19) | Certifies, completes or changes the task; the agent only reads there |

Match these by **substring or regex, not exact name**: "Undo Cancellation" contains "Cancel", and Playwright's own locator for the task's Cancel needed `exact: true`. The spec's denylist (`docs/specs/spec.md` §5, v1.6) covers all of these, matched as substrings; v1.6 added **close**, which also covers the window Close controls (the agent reloads the page instead of closing windows). The Note Pool's Status filter lists a **Discard** option, so the agent leaves that filter at its default (Pending).

---

## Part 1 — Check the PO email

### Row 01 · Note Pool

Project (top tab) → **Note Pool**.

| Role | Accessible name | Locator | Notes |
|---|---|---|---|
| textbox | "Search/filter" | `getByRole('textbox', { name: 'Search/filter' })` | Free-text filter |
| combobox | (label "Assigned User") | `select[name="filter_user_id"]` (row 26) | Default **All Users** |
| combobox | (label "Assigned Pool") | `select[name="filter_allocation_pool_id"]` (row 26) | Default **All Pools**; options include **Agent Pool** |
| combobox | (label "Status") | `select[name="filter_status"]` (row 26) | Default **Pending**; also All Status, Solved, Discard (filter only: never choose Discard) |
| combobox | (label "Locked/Unlocked") | `select[name="filter_lock_status"]` (row 26) | Default **All**; also Locked, Unlocked |
| combobox | (labels "Creator", "Source", "Note Type") | `select[name="filter_creator_id"]`, `filter_source`, `filter_note_type` (row 26) | All on All. **Source loads on open** (live, Joey's DevTools checks, 27 Nov 2026): until the select is opened it holds only "All Sources" (also every test-site capture); opened and closed with Esc, it lists the mailboxes. Focus alone is untested. The agent opens it with `open_source_filter` |
| checkbox | "Filter No Company Note" | `getByRole('checkbox', { name: 'Filter No Company Note' })` | Unticked |
| button | "Refresh", "Reset Filter", "New Note" | by role and name | |
| button | "edit Batch Edit (0)" | | Disabled until rows are ticked; the agent never ticks rows |
| table | columns ID, Assignee, Project, Task, Company, Date, Source, Subject/Note, Status, Note Type | | One row per Note; a row checkbox in the first cell; the row opens the Note. **Newest first.** Subject/Note shows the title and body joined; Project, Task and Company read `---` until the Note is linked |
| combobox | page size | | Default **50**; footer "Page 1 of 1(N Items)" |

**Read:** find the Note's row by the subject text and take the **ID cell** (e.g. `300001`).
**Date cell:** `<day> <Mon> <year> <hh>:<mm>` (e.g. `1 Dec 2026 09:15`, an afternoon `1 Dec 2026 14:36`; test site and live alike, 24-hour clock with two-digit hours, minutes only). For an email Note it is the email's **received** time (Joey, 1 Dec 2026). Not the list's order: live lists by ID, and a lower ID can hold a later Date. Read beside Source when the list shows it (task 10.5).
**Test-site findings:**
- The same PO can have **two Notes**: an older one titled only `Please find attached …` (title = body), and a newer one titled `[B1 Homes] Order 2600001B/048` with body `Please find attached …`; Subject/Note shows `[B1 Homes] Order 2600001B/048 Please find attached Purchase Order / Quotation file 2600001B_048_1.pdf`. Filtering by Agent Pool can hide a copy assigned elsewhere. `SPEC.md` → MySys screen rules: the first copy processed is booked, any other skips `DUPLICATE_TASK`.
- A Note that is linked shows the project in the **Project** column and **B1 Homes** in **Company**; the **Task** column stays `---`.

**Live finding (Joey's screenshot of live's Note Pool, 23 Nov 2026, in `private/summit/`; no capture):** an email Note's Subject/Note cell shows its **title alone**, one line (Summit's `<company> - <any text> - PO: <PO> - <word>`, B1's live title), while an internal Note's cell shows its body; the **Source** cell shows the sender's bare address. Summit's list eligibility matches the whole cell (`SPEC.md` -> Client 2, Which Notes); were live ever to join a body to it, every Summit Note would be untouched, which S.2's spike catches (at least 1 eligible when a Summit Note is known to be waiting).

### Row 02 · Note window

Opens from a Note Pool row. Heading **"Note 300001 - created on 12 Oct 2026"**; after linking it becomes **"Note 300001 - pln_10001 - created on …"** (seen when the window is reopened).

| Role | Accessible name | Locator | Notes |
|---|---|---|---|
| heading (3) | the Note title | | `[B1 Homes] Order 2600001B/048` (newer Notes, as on live) or `Please find attached …` (older Notes) |
| text | "Assignee:" + name | | e.g. **Agent Pool**, **Agent 1 (MySys Only)** |
| button | "Unlink" | `getByRole('button', { name: 'Unlink' })` | **Danger** |
| list | Logs | | Newest first: "16 Oct 2026 09:53 User Assigned: (By Agent 1 (MySys Only)) From X to Y", "Status changed: … From Pending to Solved" |
| textbox / button | "Add a comment...", "Add Comment" | | Not used |
| group "Status buttons" | buttons "Pending", "Solved", "Discard" | `getByRole('button', { name: 'Solved' })` | The current status's button is disabled. **Discard is danger** |
| combobox | user list (no name) | the select in this Note window that contains the option `--Select User--` (row 26) | **Pre-selects "Agent 1 (MySys Only)" even when the Note is in Agent Pool**: it doesn't show the assignee |
| combobox | pool list (no name) | the select in this Note window that contains the option `--Select Pool--` (row 26) | Default **--Select Pool--**; includes **Agent Pool** |
| button | "Assign" | `getByRole('button', { name: 'Assign' })` | |
| checkbox | "Send Email Notification" | `getByRole('checkbox', { name: 'Send Email Notification' })` | **Ticked every time a Note window opens.** The only screen where it appears |
| button | "Link to Project" | `getByRole('button', { name: 'Link to Project' })` | Replaced after linking (row 13) |
| text | Source, Created, Type, Status | | Status e.g. **Pending**, **Solved by Agent 1 (MySys Only)** |
| link | "Download document" | `getByRole('link', { name: 'Download document' })` | Next to the file name. The link's name is only "Download document": the **file name is in its URL** (`file_name=2600001B_048_1.pdf`). The file-name cell beside it shows the name on screen but has no accessible text |
| text | the Note body | | Below the attachment; on the test site one line: `Please find attached Purchase Order / Quotation file 2600001B_048_1.pdf`. This is the "email body" for the task Note. Test site: a `<pre>`. **Live email Notes (Joey's DevTools look, 10 Nov 2026): an `iframe`** in a bordered `div` (MySys's `get_email_body` for the Note), whose document body is two lines, e.g. `<p><font face="Calibri">Please find attached Purchase Order / Quotation file</font><br><font face="Calibri">2600001B_048_1.pdf</font></p>`; no `<pre>`. The agent reads the one source ending with the file name |

**Read:** title, body, file name, assignee, status.
**Opening a Note changes nothing visible:** no log line, no status change (check 3.5).

**Live Summit email Note** (Joey's live screenshots, 25 Nov 2026, kept in `private/summit/`; shapes only): "Assignee:" reads a staff user, a pool (e.g. **PO Allocation Pool**) or **---**, with a red **Unlink** (trash) button beside a user or a pool, none beside `---` (row 30; **danger**, never targeted); both lists open at **--Select User--** / **--Select Pool--** (no Agent 1 pre-select, unlike the test site); **Send Email Notification** ticked on open; **Link to Project** shown; one "Download document" link whose file name is the PDF's, with `_` in the PO; the email body is one `iframe` holding a header table, the PO details table, one line of text and a Disclaimer (task 9.12's body rule: SPEC.md -> Client 2, Email body).

### Rows 03–04 · Assign the Note to the agent

Untick **Send Email Notification** → choose **Agent 1 (MySys Only)** in the user list → **Assign**.

**Read back:**
- "Assignee:" reads **Agent 1 (MySys Only)**.
- A new log line "User Assigned: … From X to Agent 1 (MySys Only)".
- Both lists reset to **--Select User--** / **--Select Pool--** and **Assign is disabled** until one is chosen again.
- With **Assigned Pool = Agent Pool**, the Note drops off the Note Pool list.
- Send Email Notification keeps the state it had (unticked if the agent unticked it).

The user list is a native select (about 330 users): the agent selects by option label without opening it.

### Row 05 · Download the PDF

Click **Download document** (or the file row). The file row also opens a **preview window**, heading **"2600001B_048_1.pdf"** with a "Previewing" marker and the PDF in an iframe; the download fires once or twice.

**Agent:** wrap the "Download document" click in `expect_download` and save the file; don't use the preview window. The link's URL carries a `user_note_id` that is **not** the Note ID (`…task=get_note_file_content&download=1&user_note_id=<n>&file_name=2600001B_048_1.pdf`).
**Downloading changes nothing on the Note** (check 3.5).

## Part 2 — Create the task

### Row 06 · Projects search

Projects (sub-tab, not Tasks) → type the internal number in **Search**.

| Role | Accessible name | Locator | Notes |
|---|---|---|---|
| textbox | "Search..." (label "Search") | weak: playwright gave `locator('#project_list_<digits>')…`, a generated id. The page header has a second, hidden "Search..." textbox | Scope to the Projects panel by the "Search" label |
| textbox | "Select..." (label "Company") | | Empty |
| combobox | Status, Eng Type, Sales Type | | **All Projects**, **All Eng Types**, **All Sales Types** |
| button | "Reset Filter" | | |
| table | columns Project No., Title, Client Ref No., Date In, Address, Status, Company, Completed | | |
| link | "pln_10001" | `getByRole('link', { name: 'pln_10001' })` | Opens the project |

**Read:** exactly one row; **Client Ref No.** = `2600001B`; **Company** = **B1 Homes**; **Address** = `Lot 123 (#45) Sample Lane Sampleville 6000 WA`. Footer "Page 1 of 1(1 Items)".
**Status** cell: Summit (Agent 2) drops a row reading exactly `Cancelled` (trimmed) before its Client Ref No. match (decisions, 4 Dec 2026; live showed a Cancelled duplicate project with the same Client Ref No.). B1 and Agent 3 don't read it.
**No match:** see row 16.

### Row 07 · Project window

Heading **"pln_10001 B1 Homes Sample Lane, Sampleville WA 6000"** (with a `Client: B1 Homes` label).

| Role | Accessible name | Notes |
|---|---|---|
| combobox | "-- Select Task --" | Only the placeholder until the project has tasks |
| text | Title, Office, Created, Lodged By, **Client Internal No.**, Site Owner, **Address**, Estate, Shire, Latitude, Longitude; Soil block | Client Internal No. = `2600001B`; Address as in row 06 |
| link | "B1 Homes" (Project Company), `<project creator>` (Project Creator) | Client block: `strong` "Project Creator:" (its text in an inner element), the link beside it in the same list item. Summit (Agent 2) reads the text after the label as the creator only when no previous task names one (decisions, 23 Dec 2026); seen on the test site and on live Summit projects |
| button | "Tasks", "Stages", "Log", "Communication", "Documents", "Notes" | Tasks is shown by default |
| button | "Create New Task" | `getByRole('button', { name: 'Create New Task' })`: **the first write** |
| **Log** tab (live read-only look, 16 Dec 2026) | One table, header row Entity, Name, Type, Action, User, Date Time, Note; seven cells in every row, empty ones too. Oldest first, time `16 Dec 2026 09:48` (no seconds), **no pager** (138 rows in one table on the longest project seen). A hold is Action "Project Hold" on the task's own entity (`tsk_200001`), a person's release "Project Unhold"; the user is the display name, blank on some rows. One long project also had an unticked **"Show System Logs"** checkbox above the table: rows can be left out there | B1's hold re-check (`mysys/hold_again.py`; decisions, 16 Dec 2026, B1 holds a lost task again): guard target `open_project_log`, the button named exactly "Log", then `open_project_tasks` back. **Never clicked:** the checkbox |
| table | columns Lodged By, Task Creator, Create, Office, Stage, Owner, Turn Around Time, Days to Complete, Due Date, Price, Status | Each task takes two rows (below) |

**Each task in the table:** a header row with cell **"(tsk_200001) | Compaction Test"** plus its buttons, then a details row:

| Task state | Buttons in the header row | Status cell |
|---|---|---|
| Just created | **Cancel**, **Hold** | "New Project" (later "Inspection Analysis") |
| On hold | **Cancel**, **Un-Hold** | "On-hold Notes: ON HOLD UNTIL CALL UP" |
| Cancelled | **Undo Cancellation** | "Cancelled" |

**Read before any write (duplicate check):** every row whose header is "| Compaction Test". The project table shows the task number, type and status, **not the PO number**: to compare PO numbers the task must be opened: Summit's agent opens each live one (row 19; decisions, 15 Dec 2026, a second compaction).
The **Notes** tab lists linked Notes ("1 Notes"), each with its status and a **Manage Note** button (`getByRole('button', { name: 'Manage Note' })`).

### Row 08 · Create New Task (empty)

Window heading **"Create New Task"**.

| Role | Accessible name | Locator | Default |
|---|---|---|---|
| text | Office | | Prompt Engineering Pty Ltd (read-only) |
| checkbox | (label "Multiple Units") | label anchor (M0b.2): the checkbox in the block holding the text "Multiple Units" | Unticked |
| text | Project Client | | B1 Homes (read-only) |
| combobox | (label "Creator") | label anchor (M0b.2): the select in the block holding the text "Creator" (Client section) | **The project's creator**, not Perth Scheduling (about 170 options) |
| checkbox ×4 | Sales Template Bundle: "- 0. Site Classification Bundle", "- 1.Single Storey Engineering Bundle", "- 2.Two Storey Engineering Bundle", "- 3. Architectural Drafting" | | Unticked |
| checkbox ×54 | Individual services, incl. **"- Compaction Test"** | `getByRole('checkbox', { name: '- Compaction Test' })` | Unticked. The four bundle names repeat here, so exact names aren't unique for them; "- Compaction Test" is |
| button | "Submit" | `getByRole('button', { name: 'Submit' })`, scoped to this window | **The write** |

**Base Cut Inspection (live, 17 Dec 2026, opened once and never submitted):** the checkbox `- Base Cut Inspection` is in the same list. Only it ticked, the sub-form has the same fields in the same order as the compaction's (row 09). Agent 2 ticks it with its own guard action, `tick_base_cut_inspection` (CHECK, pinned to that exact name). **Its Hold** (Joey's own look at a Base Cut in Report Analysis, 17 Dec 2026): the same button and window as the compaction's (rows 11-12); the agent has not held one yet.

**No Send Email Notification on this form** (check 3.3).

## Part 3 — Fill in the form

### Row 09 · Create New Task, Compaction Test ticked

Ticking **- Compaction Test** opens a sub-form under it. (**Creator** isn't in the sub-form: the only Creator field is the one in the Client section, row 08, set to **Perth Scheduling** in the walkthrough.)

| Field | Role / name | Locator | Default / value |
|---|---|---|---|
| Task Client | text "Same as Project", button "Select Client", "close" | `getByRole('button', { name: 'Select Client' })` | Same as Project. **The "close" clears it: never touch** |
| Task Name | textbox "Task Name" | `getByRole('textbox', { name: 'Task Name' })` | Empty |
| PO Number | textbox (no name) | label anchor: the input in the block holding "PO Number" | **Empty** when the sub-form opens (row 24); `2600001B/048` |
| PO Contact | combobox (no name) | label anchor: the select in the block holding "PO Contact" | Choose... |
| PO Documents | "Upload" with button "Choose File" (the file input) | label anchor: the file input in the block holding "PO Documents" | After an upload a table row: cell "2600001B_048_1.pdf" + cell **"close"** (removes it: **danger**). **Empty: no table at all.** The walkthrough used it, but MySys files it only on the project, as Type Purchase Order: never on the task (row 19). **The agent leaves it empty** (decisions, 12 Nov 2026) |
| **Documents** | "Upload" with button "Choose File" (the file input) | label anchor: the file input in the block holding exactly "Documents" | **The admin's upload, and the agent's** (decisions, 12 Nov 2026). Empty: no table at all (M0b.2). After an upload (12 Nov 2026) a table with one row: cell **"2600001B_048_1.pdf"** + cell **"close"** (removes it: **danger**), the same shape as PO Documents. Filed as Type **Client Documents** and shown in the task's own Client Documents (row 19) |
| Sale Office | combobox (no name) | label anchor: the select in the block holding "Sale Office" | **Prompt Engineering Pty Ltd** |
| Delivery Office | combobox (no name) | label anchor: the select in the block holding "Delivery Office" | Choose... |
| Note | textbox (no name) | label anchor: the textarea in the block holding "Note" | **Empty in the walkthrough.** The SOP says Note = email body |

**Label anchors (M0b.2, 3 Nov 2026):** every field above sits in its own small block that holds only its label text and its control (for PO Documents also the upload table). The agent finds the **innermost** element in the `Create New Task` window holding the exact label text and the control, then the control inside it (`_container` / `_field` in `mysys/booking.py`). Label texts are matched exactly, so "Documents" never matches "PO Documents". Playwright's own `generate-locator` still offers only `nth`, `:nth-child` or generated ids (`[id="<digits>.<digits>_s_po_1_6"]`, `[id="p_<digits>.<digits>"]`) for all of them: never used.
**The upload is saved only by Submit:** with the PDF in PO Documents (3 Nov) or in Documents (12 Nov) and the form not yet submitted, then abandoned by closing the browser context, the project's Documents tab showed no new copy; after Submit it did (row 19). Abandoning the form leaves nothing behind.
**After Submit** a hidden textbox holding the Note text is left at the end of the page, outside every window. Reads stay scoped to their window, so it is never read.

**Read back before Submit:** Creator = Perth Scheduling; Compaction Test ticked and **nothing else ticked**; PO Number; the file name in the Documents table, and no file row in PO Documents; Note = email body; Task Client = Same as Project. Any mismatch → close the browser context (`WRITE_NOT_STARTED`).

### Row 10 · After Submit

The Create New Task window closes. On the project, a new task: header **"(tsk_200001) | Compaction Test"** with **Cancel** and **Hold**; details: Lodged By **Agent 1 (MySys Only)**, Task Creator **Perth Scheduling**, today's date, Office **Prompt Engineering Pty Ltd**, Turn Around Time "0 Days", Days to Complete "2 Days", a due date, a price, Status **New Project**.

**Read back:** a new Compaction Test task on this project, Task Creator = Perth Scheduling, and its task number (needed for Hold). **PO number and document aren't shown in this table:** they are read on the task detail screen (row 19).
The project window's **"-- Select Task --"** select gains the option **"(tsk_200001) [Compaction Test]"** (one option per task, cancelled ones too).

**When the task table renders** (read-only probe through the guarded driver, 4 Nov 2026, counts only, two trial projects, twice each): the project window shows with its task table, every task row and every `[Compaction Test]` option of the select **together**, about 0.6-1 s after the `pln_...` click; no read in between (every 50 ms) showed the window without them. A project with no tasks shows the table's header row only (no body rows), the placeholder option only, and no "no record" text, unchanged for 20 s. The probe could not say whether a list still loading looks the same, so the duplicate check counts an empty table as no tasks only after it has stayed empty for its full 15 s wait (`SPEC.md` -> Duplicate check). The page's source, below, explains what it saw.

**How the table fills** (from the project window's own page source, a private capture saved from live 9 Dec 2026, `private/captures/live/v2-298/`, read 23 Dec 2026; not seen happening): the Create New Task button, the table's header (`Lodged By`, `Task Creator`, `Create`, `Office`, `Stage`, `Owner`, `Turn Around Time`, `Days to Complete`, `Due Date`, `Status`), its body and the script holding the tasks are in one page. The body is a Knockout `foreach` over the tasks: it holds its row template (rows with no task number) until the script binds them, then the tasks' rows, none when there is no task. So a body with no row at all is a loaded, empty list, and Summit's creator read takes it as one, with the select's placeholder alone (decisions, 23 Dec 2026).

### Row 11 · Hold Task dialog

The task row's **Hold** opens window **"Hold Task"** with heading **"Hold Task: tsk_200001"**.

| Field | Role / name | Default |
|---|---|---|
| Confirm | button "Hold", top right beside the heading | Two "Hold" buttons are now on the page (this one and the task row's). Playwright could only tell them apart by generated id (`[id="p_<digits>"]`). **Anchor (M0b.2):** the window's own title is a plain heading "Hold Task"; inside it, the button "Hold" (exact) and the heading "Hold Task: tsk_200001" are the only two things in one small block. The confirm is the button "Hold" in the innermost element holding that heading and a "Hold" button |
| Active task after selected task complete | combobox | Choose... |
| Active task after this task changed task owner | combobox | Choose... |
| Reminder Email Setting | checkbox **"Send me a reminder email every days"** + spinbutton | **Ticked, with 0** ("0 days = no email reminders") |
| | checkbox "Send me a reminder email at this date:" + date box | Unticked; date box disabled |
| Reset turn around time | checkbox | Unticked |
| Note | textbox "Note" | `getByRole('textbox', { name: 'Note' })`: type **ON HOLD UNTIL CALL UP** |
| Hold Image | "Upload Image" / "Choose File" | Not used |
| Related Tasks | "There are N related jobs with the same sales type/ suburb/ estate. Select jobs to hold together." + a table with a Select-all checkbox and one checkbox per job | **All unticked** (58 jobs on the walkthrough project) |

**The agent touches no checkbox here** (Must never #2). **Read before confirming:** the heading names its own task number; every Related Tasks checkbox and the reset checkbox are unticked; the reminder is ticked with **0**; Note = "ON HOLD UNTIL CALL UP". Anything else → close the browser context.
No Cancel or Discard in the dialog: its only exits are Hold and the window controls.

### Row 12 · After Hold

The dialog closes. The task's header row now has **Cancel** and **Un-Hold**; Turn Around Time "0 Days (On Hold: 0 Days)"; Status **"On-hold Notes: ON HOLD UNTIL CALL UP"**. The Tasks module list shows Status **On-hold** for the same task.

**Read back:** the row for *this* task number has **Un-Hold** and a status starting **"On-hold"** with the hold note.

## Part 4 — Link and mark Solved

### Row 13 · Link to Project

On the Note: **Link to Project** → search the project → select (the search and select screens: row 20).

After linking, in the Note window:
- "Link to Project" is replaced by button **"pln_10001"**, button **"Change Project"** (danger) and a second **"Unlink"** (danger). Both Unlinks now share the name: `getByRole('button', { name: 'Unlink' })` matches two.
- Status stays **Pending**; Send Email Notification is still ticked.

In the Note Pool: Project = **pln_10001**, Company = **B1 Homes**, **Task = `---`**. This screen links the Note to the project only, not to the task.

**Read back:** the Note's project button is **pln_10001** (the project just booked).

### Row 14 · Solved

There is **no Resolve button** on the test site. Press **Solved** in the Note's Status buttons.

**Read back:**
- Status reads **"Solved by Agent 1 (MySys Only)"**.
- New log line "Status changed: (By Agent 1 (MySys Only)) From **Pending** to **Solved**".
- **Solved** is disabled and **Pending** is enabled (Pending would reopen it: danger).
- The Note leaves the Pending list ("No record could be found." when searched).
- On the project's Notes tab the Note shows **Solved**.

No Send Email Notification appears with Solved.

## Off the happy path

### Row 15 · Note back to the pool (the skip path)

On the Note: choose **Agent 1 (MySys Only)** → **Assign**; then choose **Agent Pool** in the pool list → **Assign**. No Unassign or Unlink needed (check 3.2).

**Row 15b (M0b.1):** one Assign with `--Select User--` + **Agent Pool** does the same from a freshly opened window; the agent uses that.

**Read back:** log line "User Assigned: … From Agent 1 (MySys Only) to **Agent Pool**"; "Assignee:" reads **Agent Pool**; Status still **Pending**; Note Pool Assignee column **Agent Pool**; lists reset and Assign disabled.

### Row 16 · Projects search, no match

Search an internal number that doesn't exist: no project rows, no pager, the text **"No record found."** in the list area. Playwright's locator (`getByText('No record found. Project No.')`) includes a hidden header and is brittle: match the exact text inside the Projects panel.

**Agent rule:** wait for the search to finish, then: no `pln_` row **and** "No record found." → `PROJECT_NOT_FOUND`.

### Rows 17–18 · not captured

Row 17 (a Create New Task error) was skipped as optional. Row 18 (a cancelled task) is covered by the cancelled task seen in rows 09–10 (table in row 07).

## Slice M0b.1: moving between screens, anchors, searches (25 Oct 2026)

Joey clicked in the Playwright window, logged in as the agent; Claude observed only. Fake values as above (`300001`, `300002` are two Note IDs).

### Row 26 · Anchors for controls with no name

| Screen | How the agent finds it | Notes |
|---|---|---|
| Login page | Page title `Test Prompt Engineering - Login`; textbox "Username", textbox "Password", button "Log in" | All three have names and are unique. A "Microsoft account login" link is there too: never used |
| Module tabs | Project (top menu) → the section tab bar `#dash_board_section_buttons` (a fixed id, no digits) → the tab by exact text ("Projects", "Note Pool") | The tabs are `generic` elements with text, not buttons. **After a reload the page lands on Dashboard and the tab bar is hidden until Project is clicked** (Joey, row 27) |
| Note Pool panel | No heading; its container id is generated (`#user_note__<digits>`). Anchor: the panel that holds button "New Note" **and** textbox "Search/filter" | Filters: each select has a fixed `name` (row 01). Page size: the select in the footer (`.limit > select`) |
| Projects panel | No heading; container id generated (`#project_list_<digits>`). Anchor: the panel that holds the label "Search", button "Reset Filter" and the Status select with option **All Projects** | Its textbox is named "Search...", like the page header's search box: always scope it to this panel. Its selects (Status, Eng Type, Sales Type) have no name; the agent never changes them. **No Refresh button** |
| Note window user list | Inside the window scoped by heading `Note <id> - …`: the select that contains the option `--Select User--` | Next to the pool list and **Assign** |
| Note window pool list | Same window: the select that contains the option `--Select Pool--` | |
| Taskbar | Bottom bar, one entry per open window: a `paragraph` with the window's heading text (`Note 300001 - created on …`, `pln_10001…`), with its own "Close" beside it | Entry ids are generated (`…__dockTabText`) |

**Danger seen again:** "close" beside Company in both the Note Pool and the Projects panel (clears the company filter); **Unlink** beside "Assignee:" in the Note window; Discard; each window's and each taskbar entry's Close. All are on the denylist.

### Row 27 · The Note Pool after a filter change, a search, a reload and a login

| Action | What happened |
|---|---|
| Change **Assigned Pool** to Agent Pool | The list **reloads by itself** (29 rows → 2); no Refresh needed. The footer "Page 1 of 1(N Items)" updates with it |
| Put a Note ID into **Search/filter** with no key press (pasted) | **Nothing happens while the box keeps focus.** The search runs only when focus leaves the box (a click elsewhere), then the list shows the one row (`(1 Items)`) |
| Search/filter, then the panel's **Refresh** | Filtered, but the **same Note showed twice** in the table while the footer said `(1 Items)` (two searches, one from leaving the box and one from Refresh, both added rows). A second Refresh: one row |
| Reload the page (F5) | Still logged in; the page lands on **Dashboard**; **every open window is gone**; the Note Pool tab appears after clicking Project. **The filters and the Search/filter text persist** (Agent Pool and the Note ID were still set) |
| Log out and log in again | Every filter back to its default (All Users, All Pools, Pending, All) and Search/filter empty |
| Live, 7 Dec 2026 (Joey's look, his own account): `/048` typed into **Search/filter** with B1's filters set (PO Allocation Pool, Locked, Pending, All Sources) | "Page 1 of 1", every row a `[B1 Homes] Order <n>/048` title, no `/023` or `/025` row; the filters stayed set. B1's live run now does this: fill `/048` -> Refresh -> read the box and the filters back (decisions, 7 Dec 2026, B1 pool search). **Not mapped:** whether the search also matches Note bodies (an over-match is left untouched by step 0) |

**Answer: `fill` alone does not run the Note Pool search.** `fill` sets the text without moving focus, and the search runs when focus leaves the box. The agent fills, then clicks **Refresh** (a guarded click that also moves focus), as in `SPEC.md` → MySys screen rules.
**Not mapped:** whether `fill` alone runs the **Projects** search (row 06; Joey typed and the list was shown). The Projects panel has no Refresh button; task 1.8 or 3.2 tests it (see `SPEC.md`).

### Row 25 · Note window → Projects → project window → back to the Note

1. With Note `300001`'s window open, the **Projects** tab: the Note window **stays open and on top**, covering most of the Projects results (the `pln_10001` link is mostly hidden behind it). The Search box above stays visible.
2. Joey minimised the Note window, then opened `pln_10001`: the project window opens; the minimised Note window stays in the page (hidden) and in the taskbar.
3. Clicking the taskbar entry `Note 300001 - created on …` brings back **the same Note window** (same state, not reopened).

**For the agent:** it never clicks Minimize or a taskbar entry. It reloads `base_url` after the Note-window steps (windows gone, nothing in MySys changes), does the Projects search and project reads, then reloads again and reopens the Note from the Note Pool (`SPEC.md` → MySys screen rules → Moving between windows).

### Row 28 · Opening a project that's already open

Clicking `pln_10001` again while its window is open: **still one window** and one taskbar entry. No second copy.

### Row 15b · Returning a Note from a freshly opened window

The Note was assigned to Agent 1 (one Assign, Send Email unticked). Page reloaded, Note reopened from the Note Pool: user list **pre-selects Agent 1 (MySys Only)**, pool list `--Select Pool--`, **Send Email Notification ticked again**. Untick it, choose `--Select User--` and **Agent Pool**, **one Assign**:
- "Assignee:" reads **Agent Pool**; new log line "User Assigned: … From **Agent 1 (MySys Only)** to **Agent Pool**". At other times (28 Oct-3 Nov captures; Checkpoint S-C, 26 Nov 2026) the same return logged "User Assigned: (By Agent 1 (MySys Only)) Unassigned from **Agent 1 (MySys Only)** to" with an empty second `<strong>`: the agent accepts both (decisions, 26 Nov 2026, pool return log line).
- Both lists reset (`--Select User--`, `--Select Pool--`), Assign disabled, Send Email stays unticked.

**Answer: one Assign is enough** (`--Select User--` + pool). The walkthrough's two Assigns (row 15) aren't needed.

### Rows 21–23 · not mapped in M0b.1

- **Rows 21–22** (a Note with no attachment, one with two PDFs) were dropped for the MVP (decisions, 25 Oct 2026): no such Notes were made. `SPEC.md` → Attachment and download sets the rule without them: exactly one "Download document" link whose URL `file_name` ends `.pdf`, else skip.
- **Row 23** (does an open Note window refresh its Assignee after someone else reassigns it) moved to **M0b.2**, before task 3.6: mapped below. The Note Pool search by Note ID under All Pools is mapped in row 27.

## Slice M0b.2: task detail, Link to Project, PO prefill, assignee refresh (3 Nov 2026)

Joey clicked in the Playwright window, logged in as the agent, and booked one trial PO by hand up to Hold and Link to Project; Claude observed only. Fake values as above (`tsk_200001` the new task, `tsk_200000` an older one).

### Row 23 · Does an open Note window refresh its Assignee?

**No.** With Note `300001` open in the Playwright window, Joey assigned it to himself from his own browser (his browser showed him as assignee and a new log line). About 30 s later the Playwright window still read the old "Assignee:", the old newest log line, and the old Assignee in the Note Pool row behind it. Tried twice (from Agent Pool, and from the agent). An open window and the Note Pool list show only what they loaded; the assignee check reads a fresh Note Pool after a reload (`SPEC.md` → Assignee check).

### Row 24 · Is PO Number prefilled?

**No.** After ticking **- Compaction Test**, the sub-form's PO Number was empty. The agent fills it and reads it back (row 09).

### Row 19 · The task detail screen

**Opening it:** the new task's **details row** (the second row, under "(tsk_200001) | Compaction Test") opens the task when clicked, e.g. its Task Creator cell. The project window's select (row 10) also navigates: choosing **"-- Select Task --"** in it went from the task back to the project. A click on the header row is never needed (it holds **Cancel** and **Hold**).

**It opens in the same floating window**, not a new one: the window's heading changes from "pln_10001 B1 Homes <address>" to **"TSK_200001 PLN_10001 B1 Homes <address>"** (upper case), and its taskbar entry with it. The select now reads "(tsk_200001) [Compaction Test]", and links "pln_10001" and "tsk_200001" sit above it.

| Area | What it shows | Notes |
|---|---|---|
| Section heading **"tsk_200001 [Compaction Test]"** | A list of label + value pairs (each label a bold `strong`, like the project's): Created, Turn Around Time, Due Date, Complete Date, Complete By, Certify By, **Lodged By:** `Agent 1 (MySys Only)`, Office, Delivery Office `---`, Price, PO Contact (link `---`), **PO Number:** `2600001B/048`; then bold **Notes** and the Note text: `Please find attached Purchase Order / Quotation file 2600001B_048_1.pdf` | **The W2 read-back for PO number and Note** |
| Section "Client" | **Project Company:** link B1 Homes; **Task Creator:** link Perth Scheduling | |
| Section "Active Stage" | Due date, "Unassigned", button **"Complete"**, "Report Analysis", button "Assign Logs (0)" | **Complete is danger** |
| Tab buttons | Certify Form (shown first), Stage Table, Communication, Documents, Result, Log, Timesheet, Dev Comm, AP Check | The agent's account; a person's account shows more tabs. Live 14 Dec 2026: a Residential Analysis task has an extra **Structural Model** tab, so a tab is found by its name, never its place |
| Certify Form | button **"Save"**, Engineer Signature select, Certify Date with "Edit", Merge Result checkbox (ticked), Invoice Statement, Note to Senior Analyst; "Client Documents (0)", "Certified Documents (0)", "Internal Documents (0)", each with an Upload; Preview Merged Doc, Select Library Documents | **Every control here is danger**: the agent only reads the left side, and the Client Documents block (no click): live 4 Dec 2026 (issue 268, read-only look), a block is an upload widget (Download All, Upload, a file input: **danger**), then the heading **"Client Documents (1)"** over a table: header cells Date / Document / Remove (not column headers), a row with the date, a download link with **no accessible name**, a link named by the file, and Remove (label "close": **danger**). W2's only read of the PDF (decisions, 23 Dec 2026) |
| **Stage Table** tab (live read-only capture, 14 Dec 2026; Agent 3's peek) | The task opened in the project's floating window from its details row's Task Creator cell (heading `TSK_<n>  PLN_<n>  <company>  <address>`, Certify Form tab active). The tab button, exact name **"Stage Table"**, shows in about 1-2 s: a filter bar (Search/filter textbox, All Stage Statuses and All Stage Owners selects, Complete After dates), a table, and a pager (page size 50, "Page 1 of N (k items)"). Header cells: Stage, Project, Task, Client, Stage Owner, Days, Stage Status, Task Status, Sales Type, Start Date, Complete Date, **Completed By**; then one row per stage of **this task only** (its Variations' stages are not in it; Task reads the task's own `tsk_<n>`). Stage, Project, Task and Client cells hold links. An empty cell has **no accessibility node**, so cells are counted by their place in the row. Completed By reads a full staff name, or a value that is not a person (e.g. a checking queue's name). Start Date can read `0000-00-00`. One Certify Analysis row per task seen; a re-certify duplicate not seen | Agent 3's peek (`mysys/stage_table.py`; decisions, 14 Dec 2026, Agent 3: the Variation's owner from the task's Certify Analysis person): `open_new_task_detail` on the Task Creator cell, `open_stage_table` on the button, reads the Certify Analysis row's Completed By (anything but exactly `Lalji Valani` is "anyone else"), then `back_to_project` ("-- Select Task --"). **Never clicked:** the filter bar, the pager, the stage links |
| Documents tab | The same three document areas. A PO Documents upload leaves them all **(0)**; a **Documents** upload is listed under **Client Documents (1)** (a row: date, the file name, Remove ×: **danger**), as on the admin's tasks (12 Nov 2026) | Not opened by the agent |

**Where the PO PDF is also listed:** the **project's** Documents tab (project window → button "Documents"). **The agent does not open it since 23 Dec 2026** (decisions, 23 Dec 2026); kept as a map. Live 4 Dec 2026 (issue 268): for one project this tab failed server-side (a short "Server Error" toast) and showed "No Document Found" in every section, old tasks' too, on every reopen, while the task's own Client Documents block showed the file. While the tab loads it shows only a spinner; then every section shows at once (live 23 Dec 2026, issue 357). The card on the window's left, on every tab, is headed "pln_10001" as well: it comes before the tab buttons and is not a section. A Variation has its own section, headed "tsk_200101 Variation" (live 23 Dec 2026). The tab lists documents in sections: a heading "pln_10001" (the project's own, "No Document Found"), then one heading **"tsk_…"** per task with "Document Actions" and either "No Document Found" or a table:

| Column | For the new task |
|---|---|
| (checkbox) | Unticked: never touched |
| Type | **Client Documents** for a Documents upload (the agent's since 12 Nov 2026, and the admin's); Purchase Order for a PO Documents upload (older bookings) |
| File | **2600001B_048_1.pdf** plus a link "file_download <size>" |
| Document | The same as Type |
| Note | empty |
| Creator | **Agent 1 (MySys Only)** |
| Create Date | today, with the time |
| (actions) | cell "edit" ("Edit") and cell **"close" ("Delete")**: **danger**, on the denylist (close) |

Every earlier booking's task has its own section with its own copy. The tab can show the new task's heading, or its table's header row, before the row itself (live, 3 Dec 2026, issue 256). The tab also has a "Search/filter" box and two selects: not used. The project's **Tasks** button brings the task table back.

### Row 20 · Link to Project: search and select

1. On the Note (assigned to the agent), **Link to Project** opens a floating window, heading **"Choose Project"**, with its own taskbar entry and textboxes **"Search/filter"**, **"After..."**, **"Before..."**. It opens on an unfiltered list, page 1 of the newest projects (20 rows, newest first; the 28 Oct 2026 probe's captures), and keeps it after Enter until the result replaces it (decisions, 16 Dec 2026, W4 select).
2. Search/filter = `pln_10001`, then **Enter**: a table with columns "#", Client Ref No, Create Date, Creator, Project Name, Client, Site Address, Postcode, and **one row**: cells `pln_10001`, `2600001B`, a date, `<project creator>`, (empty), `B1 Homes`, `Sample Lane Sampleville`, `6000`.
3. Clicking the **cell "pln_10001"** links the Note: Choose Project closes by itself (window and taskbar entry gone), and the Note window shows button **"pln_10001"**, **"Change Project"** and a second **"Unlink"** (row 13). Status reads "Pending by <user>" (the last person to set the status), so the read-back is "starts with Pending".

**The agent's target:** `getByRole('cell', { name: 'pln_10001', exact: true })` inside the Choose Project window. **Never the row:** the row's accessible name is the whole row text, **Site Address included** (Playwright offered `getByRole('row', { name: 'pln_10001 2600001B …' })`), so a project on a "… Close" street would trip the denylist's `close` and refuse every run. The cell's name is only the pln.

## Live: My Notes (Joey's look, 10 Nov 2026)

Joey looked at live with the agent account and sent screenshots; Claude saw no live page. Fake values (`300099` is a Note ID).

### Row 29 · My Notes (live's stale-Note read)

| | What Joey saw | How the agent uses it |
|---|---|---|
| Where | Project -> sub-tabs Projects, Tasks, My Tasks, Stages, Timesheets, Library Document, **My Notes**, Note Pool (the test site's Project menu has the same `generic` item "My Notes") | `open_my_notes`: the Project menu's list item whose text is exactly "My Notes", as Note Pool is opened (row 26), then the pointer off the menu |
| Panel | Buttons Refresh, Reset Filter, New Note, Batch Edit; filters Search/filter, Company, Date From/To, **Status (default Pending)**, Note Type, Filter No Company Note. **No Assigned User or Assigned Pool filter** | Anchor: the innermost visible element holding New Note, Search/filter and the list, and no Assigned User or Assigned Pool filter (never the Note Pool panel). Status found by its label block, outside the list |
| List | Columns ID, Assignee, Project, Task, Company, Date, Source, Subject/Note, Status, Note Type; footer "Page 1 of 1 (N Items)"; empty: "No record could be found." | Read by column header, page 1 only. Any row stops the run (`UNEXPECTED_SCREEN` with its ID); a second page is `MORE_PAGES` |
| What it lists | A `/048` Note Joey assigned to Agent 1 by hand showed there with Assignee "Agent 1 (MySys Only)", Status Pending | The Notes assigned to the logged-in user |

**Danger:** Company's "close" (clears the filter) and Reset Filter are never targeted; nothing on My Notes is clicked.

---

## Live: Summit S.0 (Joey's by-hand look, 25-26 Nov 2026)

Joey looked on live with Agent 2 and on the test site and sent screenshots (kept in `private/summit/s0-screens/`); Claude read Summit project pages under the 10 Nov 2026 live-lookup exception. Shapes only; names below are company, creator and staff user names (committable, decisions 23 Nov 2026), every other value is fake.

### Row 30 · The Note window's Assignee block and its Unlink

| Assignee | What the block shows (Knockout branches in the DOM) |
|---|---|
| A user (e.g. `Agent 2 (Summit Homes)`) | `ko if: assigned_user()`: the name, and `<button class="btn btn-danger btn-mini pull-right" data-bind="click: unlinkUser, disable: !can_assign_note()">` Unlink |
| A pool (e.g. Agent Pool) | `ko if: !assigned_user() && assigned_pool()`: the pool, and the same button bound to `click: unlinkPool` |
| `---` | `ko if: !assigned_user() && !assigned_pool()`: no button |

- The block is the "Current Assignee Section" (an HTML comment) inside a `well well-small`. The project's own Unlink, beside Change Project, is a different button (Must never #2).
- **Pressed by hand on the test site** (one test Note; nothing else changed): no confirm dialog; "Assignee:" reads `---` and the button goes. `unlinkUser`: toast "Notes reassigned successfully", log "User Assigned: (By Agent 2 (Summit Homes)) Unassigned from Agent 2 (Summit Homes) to". `unlinkPool`: toast "Note assigned to pool successfully", log "User Assigned: (By <user>) Unassigned from to". Whether either sends email: Joey pressed `unlinkUser` with Send Email ticked and saw no mail; Agent 2's MySys email is a dummy address (27 Nov 2026). The agent unticks Send Email first anyway.
- **The agent presses `unlinkUser`** (guard action `unlink_assignee`; decisions, 27 Nov 2026) only to return a taken Summit Note whose original assignee was `---`, located by its exact `data-bind` inside the block of the one "Assignee:" label. It never presses `unlinkPool` or the project's Unlink.
- **After the Unlink, the open window's user list still shows the old user** and Status still reads "Pending by <that user>": only the "Assignee:" text is the assignee (as row 23).
- **Assign with `--Select User--` and `--Select Pool--`** does nothing at all, even after a reload (SPEC open question S6).
- Send Email Notification is ticked again on every reopen.

### Row 31 · Locked, Unlocked and My Notes after an Assign to Agent 2 (test site)

A Note assigned to Agent 2 by hand is listed under the Note Pool's **Locked** filter, not under **Unlocked**, and on Agent 2's **My Notes** (SPEC open question S5). So a Summit Note the agent took drops out of its own Unlocked list, and the stale-Note read (row 29) sees it.

### Row 32 · The Creator select on Summit projects (live, Create New Task, abandoned by a reload)

- First option "Choose...", then a per-company list of staff users and group accounts. The select opens at the **Project Creator** when that user is an option, else (seen on a Summit Projects project) at "Choose...".
- Fixed creators seen as options: **NH Sub Floor** (Summit Easystart, Summit New Homes), **Compactions** (Summit Easystart, Summit Homes Group, Summit South West), **Alison Wells** (Summit Granny Flats; one L, as the creator table now says: decisions, 26 Nov 2026, Summit names from MySys). On a Summit Projects project, the creator the previous-task rule picks was an option.
- Other group accounts in the lists: Summit Sales, Summit Sales only, Summit SIR, NH Engineering, NH Clerical, NH Maintenance, SW DRAFTING, Renovations Admin (REN), test users.
- Option text quirks: some labels repeat (e.g. "Renovations Admin (REN) Renovations Admin (REN)", "<name> (left) <name> (left)"); one shows a mangled apostrophe. A Task Creator cell may then not equal its option exactly: `CREATOR_UNKNOWN` at W1, safe.
- **Sale Office** (in the Compaction Test sub-form, row 09) defaults to **Prompt Engineering Pty Ltd**.

### Row 33 · A past Summit Compaction Test's documents (live)

- The project's **Documents** tab, section `tsk_<n>`: a row Type **Client Documents**, File `PROMPT_ENGINEERING_<6 digits>_020_<nn>.pdf`, Document "Client Documents", Creator "Plans System", for a PDF that arrived as `PROMPT_ENGINEERING-<6 digits>_020_<nn>.pdf`: MySys files the `-` as `_` (SPEC open question S4; seen on staff uploads). A completed task's section also holds its Result row.
- The task detail (row 19): Client Documents (1) with the same `_` name; Office Prompt Engineering Pty Ltd; Delivery Office and PO Contact `---`; PO Number `<6 digits>/020/<nn>`; Notes = the email body.

### Row 34 · A Summit project page (live, read-only)

- The Projects search on a Summit internal number gave one row; Company reads MySys's spelling (Summit Easystart, Summit Granny Flats, Summit Projects).
- The **Notes** section under the Tasks table lists every Note linked to the project with its full title (Poster "Summit Homes", e.g. `New Gen and EasyStart - Lot No 1 St No 2 EXAMPLE STREET SUBURB WA 6000 - PO: 100001/020/03 - READY`), so a Solved Note's title can be read there. Older Summit titles also use "New Generation and EasyStart", one with no READY/ISSUED word.
- Variation rows (`↳ Variation (tsk_<n> Variation)`) sit under their task; the Tasks read takes only `(tsk_<n>) | <name>` headers (SPEC step 10).
- Each project window covers the Projects search; its close (X) is outside the live-lookup exception, so Joey closed each one.

---

## Agent 3: Summit variations, V.0 (30 Nov 2026)

Phase V step V.0 (`tasks/plan.md`; `SPEC.md` -> Agent 3): the screens Agent 3 writes on, mapped before the guard (10.1), the Tasks read (10.6) and the writes (10.10). Joey did every click; Claude only observed. **Test site** (Playwright CLI, logged in as Agent 3, which exists there too): a Summit project's Tasks table and the New Variation form, filled with fake values and abandoned by closing the browser (no Submit). The test site has almost no Variations, so the rest was read on **live** in the built-in pane, Joey logged in as Agent 3 and clicking, Claude reading only (`read_page`, `find`, screenshots), nothing filled or submitted, each window closed by Joey (decisions, 30 Nov 2026, V.0 live read-only screens). Joey's 30 Nov screenshots (`private/summit_variation/`) agree with what was read. Raw captures: `private/captures/test/v0/` and `private/captures/live/v0/` (laptop only).

Fake values as above, plus: `tsk_200001` a top-level task, `tsk_200101` and `tsk_200102` its Variations, `123456/020/03` a Summit PO, `<task creator>` and `<admin>` people. Kept as they are: task names, `Agent 3 (Summit Variations)`, `Benson Hui`, `Punit Kerai`, `Lalji Valani` (SPEC -> Agent 3 real data).

### Row 35 · Tasks table: top-level tasks, the Variation button, Variation sub-rows (live; test site)

Each task is still two rows (row 07): a **header row** and a **details row**. A Variation is two more rows right under its task, before the next task's header:

| Row | Live (accessibility tree) | Notes |
|---|---|---|
| Task header | one cell: generic `(tsk_200001)`, generic `\| Residential Analysis`, then the buttons | Cell text `(tsk_200001) \| Residential Analysis` + button labels, as `mysys/tasks.py` reads it |
| Task details | cells Lodged By, Task Creator, Create, Office, Stage, **Owner**, Turn Around Time, Days to Complete, Due Date, Status | **Live has no Price column** for the agent's role (the test site has one) |
| Variation header | one cell: generic **`Variation`** (a badge, not a button), generic **`(tsk_200101 Variation)`**, then its own buttons; drawn with `↳` and an indent. The `↳` is **text**: not in the accessibility tree, but the cell's innerText starts `↳ Variation (tsk_200101 Variation)` (live read-only look, 3 Dec 2026) | Never matches `(tsk_<n>) \| <name>`: the number and the word Variation are inside one pair of brackets, and there is no `\|` |
| Variation details | the same columns: Lodged By (the admin who pressed Variation), Task Creator (the task's), Create (its date), Owner, Status | On the table's own 10 columns, no spacer cell; the grey left bar is a border (read-only look, 3 Dec 2026). After a Variation's Submit (live V.4) the window held from before it did not show the new sub-row within 15 s: V2 reads it in the project reopened from a fresh page |

**Which buttons a header shows** (live, one Summit project, 6 tasks and 2 Variations; Joey's screenshots show the same):

| Task's state | Header buttons |
|---|---|
| Status **Certification Passed** (finished) | **Variation**, Unassign |
| Open (Under Analysis, Certify Analysis, Inspection Analysis, ...) | Cancel, Unassign, Hold |
| Status **Variation** (it has a Variation still open) | Cancel, Unassign, Hold: **no Variation button** |
| A Variation sub-row, open | Cancel, Unassign, Hold |
| A Variation sub-row, Certification Passed | Unassign only (never Variation) |

So the Variation button sits beside **Unassign only**, never beside Cancel or Hold, and only on a finished top-level task. Once a Variation is certified its task goes back to Certification Passed and shows Variation again (a Site Classification task with a certified Variation did). A second amended report for a task whose first Variation is still open finds no button: `NO_VARIATION_BUTTON`, safe (flag 1 below).

- **Test site:** the same button (`getByRole('button', { name: 'Variation' })` inside the header cell), but old test-site headers carry a Task Name before the bar, `(tsk_200001) Residential Analysis \| Residential Analysis` (name, then type), and every task there was Certification Passed with no Cancel, Unassign or Hold. Live Summit headers have an empty name, `(tsk_200001) \| Residential Analysis`, as B1's. `mysys/tasks.py`'s header pattern `\((tsk_[0-9]+)\) \| (.*)` doesn't match the named form, so such a task is not read at all (safe: `TASK_NOT_FOUND`; flag 7). **Live has the named form too** (read-only look, 23 Dec 2026): on a Summit Renovations project every task but the Compaction Test showed `(tsk_200001) <task name> | <type>`, and its select option `(tsk_200001) <task name> [<type>]`. Only Summit's creator read (`creator_rows`) takes it (decisions, 23 Dec 2026).
- **The sub-row's arrow (live read-only look, `AgentReadOnly`, 3 Dec 2026):** a Variation header's innerText, whitespace collapsed, is `↳ Variation (tsk_200101 Variation) Unassign`; the accessibility tree has only the badge, the number and the button. So whatever reads the header's text (the guard's `VARIATION_SUBROW`, V2's row lookup, `mysys/tasks.py`) must take an optional leading `↳` and whitespace (decisions, 3 Dec 2026, Agent 3 guard: stage owner and sub-row arrow). Both Variations seen were Certification Passed with a named Owner, so no open Variation's Active Stage owner was read (row 38).
- **The task select** (`-- Select Task --`, row 10) lists Variations as `↳ (tsk_200101 Variation) [Residential Analysis]` under their task's `(tsk_200001) [Residential Analysis]`.
- **The Notes table** under the Tasks table (row 34): a Pending Note's row has a button **"Resolve"** in its Control column. Never pressed; nothing in Agent 3 reads that table.

**Read for 10.6 (as built, `mysys/tasks.py` `tasks_with_variations`):** a top-level task = a header whose cell text matches `(tsk_<n>) | <name>` (the rows `project_tasks` reads; B1's and Summit's read unchanged); its name and Variation button read as the guard's `open_variation_form` reads the header: the name less the mapped button labels (Variation, Unassign, Cancel, Hold, Un-Hold, Undo Cancellation) at its end, whether innerText puts them on lines of their own, on one line or run on to the name (a fake page with the buttons in one block gives `VariationUnassign` on one line), and the button shown when one of them is "Variation"; a later line holding anything else is not read as buttons, and an unmapped label at the name's end stays in the name (`TASK_NOT_FOUND`, safe). Its Owner = the details row's sixth cell, read only when the row has live's 10 cells or the test site's 11 (Price sits between Due Date and Status, after the Owner), else empty (unknown). Its Variations = each following row whose first cell, whitespace collapsed, starts with the arrow, the badge and `(tsk_<n> Variation)` (as the guard's `VARIATION_SUBROW`; a Notes table row holding such a number is not one), up to the next top-level header, each with its details row's Lodged By and Task Creator (empty when missing or not in a mapped layout). A Variation header is never a top-level task. If V.3's decide-only skips every job `TASK_NOT_FOUND` or `NO_VARIATION_BUTTON`, the header's innerText is the first thing to check.

### Row 36 · New Variation form (test site, filled with fakes, not submitted; live, opened only)

The header's **Variation** opens a floating window, heading **"New Variation"** (taskbar entry "New Variation"), button **"Submit"** at the top right. Every field is a label + control block, as Create New Task (row 09):

| Field | Live | Test site | Agent 3 |
|---|---|---|---|
| Task Name | textbox "Task Name" (placeholder), empty | same | Left empty |
| Project Client | text, the project's company | same | Read only |
| Task Client | text "Same as Project" + button "Select Client" | same | Untouched |
| Creator | `<label>` "Creator" + a select (no name of its own), **preselected the task's Task Creator**; first option **"Same as Task Creator"**, then the company's people, one empty option | preselected **"Same as Task Creator"** (the test task's Task Creator is `---`) | Left as is; must read the task's Task Creator, else `CREATOR_UNKNOWN` (SPEC V1). "Same as Task Creator" is not a name: it is `CREATOR_UNKNOWN` |
| **PO Number** | `<label>` "PO Number" + textbox, no name, empty | **absent** | Filled with the full PO, read back |
| PO Contact | `<label>` "PO Contact" + select "Choose...", the same people | **absent** | Untouched |
| PO Documents | `<label>` "PO Documents" + a drop zone "Drop files here to upload" / "Upload" | **absent** | Untouched |
| No Charge | `<label>` "No Charge" + checkbox (name "on"), unticked; under it a `<label>` "No Charge Reason" + textbox "Reason" ("This reason appears on the client's invoice.") | checkbox, unticked; no Reason box | Untouched, read back unticked |
| **Client Documents** | `<label>` "Client Documents" + a Fine Uploader block (`div.qq-uploader`): its drop area is `display: none`; the **Upload** button (`div.qq-upload-button`, `overflow: hidden`) holds `input[type=file][name=file][multiple]`, `opacity: 0`, absolutely placed over the button; the accessibility tree shows only "Upload" | "Upload" + button **"Choose File"** (the file input) | The PDF uploaded (flag 6) |
| **Note** | `<label>` "Note" + textbox (no name) | label "Note" + textbox | Note B's body, read back |

- **After an upload (test site, a fake PDF `FAKE-123456_020_03.pdf`):** under Client Documents a table with one row: a cell holding a **link** `FAKE_123456_020_03.pdf` (MySys already shows `-` as `_` before Submit, Summit's rule, row 33) and a cell **"close"** (removes the file: **danger**, on the denylist). Abandoned by closing the browser context: nothing was submitted.
- **The test-site form lacks PO Number, PO Contact and PO Documents.** The test site can't prove the PO Number step; its proof is the fake-page tests and Joey's watched V.4 (flag 5).

### Row 37 · A Variation's detail (live, read only)

Opened by clicking the Variation's **details row** (as row 19). Same floating window; heading **"TSK_200101 PLN_10001 <company> <address>"**, links `pln_10001` and `tsk_200101 Variation` above the task select, which reads `↳ (tsk_200101 Variation) [Residential Analysis]`.

| Area | What it shows |
|---|---|
| Left, under the stage name | **Active Stage** panel (row 38) |
| Section heading **"Variation tsk_200101 Variation [Residential Analysis]"** | Label + value pairs: Created, Turn Around Time, Due Date, Complete Date, Complete By, Certify By, **Lodged By:** `<admin>`, Office, Delivery Office `---`, Site Inspection Type (a Site Classification Variation only), **PO Contact:** a link with the task's Task Creator (on both live Variations, though the admin leaves PO Contact at "Choose...": MySys fills it, so V2 doesn't read PO Contact), **PO Number:** `123456/020/03`; then **Notes** and Note B's whole body, the Disclaimer included (Joey's screenshot 9) |
| Certify Form tab (right) | the stage chain (e.g. Under Analysis > Certify Analysis), **Save**, Engineer Signature, Merge Result, Invoice Statement, **Client Documents (n)** with the PO PDF as `PROMPT_ENGINEERING_123456_020_03.pdf` (`_` for `-`), Certified and Internal Documents with Upload, Remove ×, Shift to Internal Files, Copy to Certified File. **All danger**: the agent only reads the left side and the Client Documents rows. Live (Joey's screenshot, V.4, 9 Dec 2026, issue 296): "Client Documents (1)" over a table, header Date / Document / Remove, one row with a PDF icon and a link with the file name; V2 reads it as W2 reads row 19's block. Live's markup (a page Joey saved, 9 Dec 2026, issue 298; the same documents template as row 19): the three blocks are siblings in one container, each a bar (`div.heading-container`: Download All, the Upload widget, a chevron and `h3` "<type> (<n>)") followed by its own `table` (Date / Document / Remove); a row's download link is `<a href download>` with an icon and no text, the file is `<a>` with **no href** (so no link role; a click previews it) holding the file name; a Certified library document shows its name in a `span` and a **Preview** `<a>` (decisions, 9 Dec 2026, documents block as live lays it out) |

A finished Variation's Active Stage reads **"There are no active task."**

### Row 38 · Active Stage: date, owner, Complete (live and Joey's screenshots)

`heading "Active Stage"`, then one line of three controls, then the stage name and button **"Assign Logs (n)"**:

| Control | Live accessibility tree | What it does |
|---|---|---|
| Due date, e.g. `04 Dec` with a clock icon (green, or red when overdue) | generic, text the date | Changes the stage's due date: **never pressed** |
| **Owner**, e.g. `Benson Hui` (or `Unassigned`, row 19; a new Variation on live, V.4 3 Dec 2026: the pool `Completed Layout`, in blue, as its task's Owner) | generic, text exactly the owner's name; a tooltip repeats the name | Opens "Assign Stage Owner for Stage" (row 39). Agent 3's V3 (decisions, 14 Dec 2026, Agent 3: the Variation's owner from the task's Certify Analysis person): for the 8 check-only Summit companies it only reads it, never presses it; for Summit Homes Display it presses it (`open_stage_owner`) to assign the owner, unless it already reads the wanted one |
| **Complete** (blue) | a button "Complete" (row 19; Joey's screenshot 3, stage Inspection Analysis) | Completes the stage: **danger**. Not shown at Certify Analysis for Agent 3's role |

- The owner and date controls are **not exposed as buttons** in the live accessibility tree (generic elements with text), so `getByRole('button')` won't find the owner. Joey's DevTools look (1 Dec 2026, flag 4): the owner is `<span class="btn btn-mini">` bound exactly `attr: { title: task.owner_display_name }, style: { color: task.has_allocation_pool ? '#007bff' : '' }, click: $root.assignTask, clickBubble: false`, its `title` the owner's display name, holding one `<b>` (bound `text: task.owner_display_name`) with the same text. The date control's binding was not read.
- **A Base Cut Inspection (live, read only, 17 Dec 2026):** at Report Analysis its Active Stage owner reads `Site Works Allocation Pool`, set by MySys when the task is made. A task that is On Hold shows no stage owner, so Agent 2, which holds its Base Cut, reads none.
- A new Variation opened at **Inspection Analysis** (Site Classification) or **Under Analysis** (Residential Analysis) in Joey's screenshots, so its Active Stage shows Complete.

### Row 39 · Assign Stage Owner for Stage (live, opened and closed by Joey, not submitted)

A floating window, heading **"Assign Stage Owner for Stage: <stage>"** (e.g. `: Certify Analysis`; taskbar entry "Assign Stage Owner for Stage:..."), with the usual Close / Maximize / Minimize:

| Field | Live | Agent 3 |
|---|---|---|
| **Assign Stage to** | `label "Assign Stage to"` + a select whose accessible name is its selected option; **preselected the stage's current owner**; first option `--- Select User ---`, then about 190 options **"Name (Role)"** | Choose the owner's option, read back |
| Pool | select `--- Select Pool ---` beside it | Left as is |
| **Attach client file** | `label` + checkbox "Attach client file", **ticked by default** | Left as is (ticked) (flag 3) |
| Note | `label "Note"` + textbox "Note", empty | Left empty |
| **Submit** | button "Submit" (bottom right) | Agent 3's V3 Submit (Summit Homes Display only since 14 Dec 2026; the other Summit companies' owner is set by the MySys admin and only read, row 38) |

- **Option text:** `Benson Hui (Team Leader)`, `Punit Kerai (Engineer Level 3)`, `Lalji Valani (Team Leader)`, each exactly once. The role can be empty (`<user> ()`); some names hold brackets themselves (`Agent 1 (B1 Homes) (Engineer Level 1)`, `Agent 3 (Summit Variations) (Engineer Level 1)`); a few names appear twice with the same role. So the owner is the text **before the last ` (`**, and exactly one option must match (flag 2).
- No Cancel in the dialog; its exits are Submit and the window controls. Joey closed it by hand.

### Not seen in V.0 (A3-4)

- **Note B's row in the filtered Note Pool** (Source column, Unlocked) and **Agent 3's My Notes**: not opened (outside the V.0 read-only screens). My Notes is row 29's screen for Agent 3's account. Joey's screenshots show Note B's window: From a staff address `@summithomes.com.au`, To `support@prompteng.com.au`; and Note A's window: From `noreply@summithomesgroup.com.au`, **To `support@promptcertification.com.au`**. If the Source filter is the receiving mailbox (SPEC -> Client 2), Note A may not list under `support@prompteng.com.au`: the V.2 spike shows both (flag 8).

### Proposed guard targets (10.1)

Each new action pinned as the existing ones are (`mysys/guard.py`): one visible scope window, one visible target inside it, the role and exact name or text checked, the denylist on the target's own name and text.

| Action | Kind | Scope | Pin |
|---|---|---|---|
| `open_variation_form` | CLICK | the project window | role `button`, own text exactly **"Variation"**, and its table cell's text matches `^\(tsk_\d+\) \|` (a top-level header; never a `(tsk_<n> Variation)` sub-row, which has no such button anyway). The caller finds the cell by the task's name; the guard checks the cell shape |
| `set_variation_po_number` | FILL | window headed exactly **"New Variation"** | the `input` in the innermost block holding the exact label text "PO Number" (row 09's `_container`) |
| `upload_variation_client_document` | UPLOAD | "New Variation" | the `input[type=file]` in the innermost block holding exactly the label "Client Documents" (never "PO Documents"), found as B1's `upload_document` finds Documents; on live it is Fine Uploader's opacity-0 input inside the Upload button, which Playwright counts as visible, so **no hidden-target exception** (flag 6) |
| `set_variation_note` | FILL | "New Variation" | the `textarea` in the innermost block holding exactly "Note" |
| `submit_variation` | CLICK | "New Variation" | role `button`, name exactly "Submit" |
| `open_variation_detail` | CLICK | the project window | role `cell` of the new Variation's details row (as `open_new_task_detail`, row 19); may simply reuse that action |
| `open_stage_owner` | CLICK | the task window, inside the panel under heading "Active Stage" | the one `span` in that panel bound exactly to the owner binding above (pinned whole, as `unlink_assignee` pins `unlinkUser`), whose text (whitespace collapsed) is exactly the owner read beforehand; the panel's only element with that binding; never the date, never "Complete" (denylist) |
| `select_stage_owner` | SELECT | window whose heading starts **"Assign Stage Owner for Stage:"** | the `select` in the innermost block holding the label "Assign Stage to"; never the Pool select (`--- Select Pool ---`); the option exactly once |

| `submit_stage_owner` | CLICK | "Assign Stage Owner for Stage:" | role `button`, name exactly "Submit" |
| `open_stage_table` (14 Dec 2026, Agent 3's peek, read only) | CLICK | the task window (row 19) | role `button`, name exactly **"Stage Table"** (pinned `("button", "Stage Table")`) |

**Denylist:** add **`complete`** (the Active Stage's Complete; also covers "Complete" on the task detail, row 19). Collateral to test in 10.1: a target whose own text holds "complete" is refused, e.g. a details-row cell (`open_new_task_detail`) whose Task Creator or Owner reads like "Completed Layout" (a live user name seen as a task Owner). B1's and Summit's targets (Task Creator cells, pln cells, Note textareas checked before filling) hold no such text today. Never targeted: the header's Cancel, Unassign, Hold; the date control; Pool, Attach client file and Note in the dialog; the form's Creator, PO Contact, PO Documents, No Charge, Task Client "Select Client"; any "close" (file Remove, window Close); the Notes table's Resolve.

### Flags: what the screens say against SPEC or plan (for Joey; 1 and 3 answered 1 Dec 2026, the rest open)

1. **Variation button** (SPEC -> Agent 3, Guard additions "never its Cancel, Unassign or Hold"; plan 10.1): live shows Variation beside **Unassign only**, on a finished (Certification Passed) task; a task with an open Variation shows Cancel / Unassign / Hold and **no Variation**. Joey said a missing button "will not happen", but a second amended report arriving while the first Variation is still open meets exactly that: `NO_VARIATION_BUTTON`, both Notes untouched, and every later run skips the pair again until the first Variation is certified. Safe. **Answered (Joey, 1 Dec 2026, "ok"): that is the wanted behaviour** (decisions, 1 Dec 2026, V.0 flags 1 and 3 answered).
2. **Stage owner option** (SPEC V3 "the option whose name before ` (` is exactly the owner"): names can hold brackets (`Agent 1 (B1 Homes) (Engineer Level 1)`). For the three owners the result is the same; the robust rule is "before the **last** ` (`". A SPEC wording fix with 10.10.
3. **Attach client file** (SPEC V3, A3-2 "left as they are"): it is a checkbox, **ticked** by default; "as it is" means ticked. Whether it sends the client file to the stage owner by email is not known. **Answered (Joey, 1 Dec 2026, "keep ticked"): left ticked; the agent never touches it** (decisions, 1 Dec 2026, V.0 flags 1 and 3 answered).
4. **The owner control** is not a button in the accessibility tree. **Closed (Joey's DevTools look, 1 Dec 2026):** it is `span.btn.btn-mini` bound to `click: $root.assignTask` (full binding in row 38's notes), `title` and inner `<b>` the owner's display name. 10.1 pins it by that binding plus the text (`open_stage_owner`); 10.10's fake page copies the shape. The raw outer HTML stays in `private/captures/live/v0/`.
5. **The test site's New Variation form has no PO Number, PO Contact or PO Documents**, and its Creator default is "Same as Task Creator" when the task has no Task Creator. Test-site evidence can't prove V1's PO step; it stays the fake-page tests plus Joey's watched V.4 (SPEC already says Agent 3 has no test-site run).
6. **Upload on live looked like a drop zone**: no file input in the accessibility tree. **Closed (Joey's DevTools look, 1 Dec 2026):** the drop area is `display: none`; the file input sits inside the visible Upload button, `opacity: 0`, `position: absolute`, clipped by the button's `overflow: hidden`. Playwright counts an opacity-0 element with a box as visible (only `display: none`, `visibility: hidden` or an empty box are not), so the guard's one-visible-target rule holds and **no exception is needed**. 10.10's fake page copies this shape (an opacity-0 input in a `qq-upload-button`) so a test proves `guard.act` uploads through it.
7. **Named test-site headers** (`(tsk_<n>) <Task Name> | <type>`) don't match the Tasks read; live Summit headers have no name. If a live Residential Analysis task ever carries a Task Name, Agent 3 skips `TASK_NOT_FOUND` (safe).
8. **Note A's receiving mailbox** in Joey's screenshot is `support@promptcertification.com.au`, not the Source filter `support@prompteng.com.au`. Summit compaction's Note As list under that filter on live today, so it may be fine; the V.2 spike must show at least one Note A and one Note B (A3-4).
9. **PO Contact** reads the task's Task Creator on created Variations though the form leaves it at "Choose...": V2's read-back must not expect `---` there (SPEC V2 doesn't).

---

## Live vs test

| | Test site | Live (from `docs/decisions.md`; no live captures yet) |
|---|---|---|
| URL | `test-prompt.mysys.com.au` | `prompt.mysys.com.au`: the MVP never touches it |
| Pool | **Agent Pool** | **PO Allocation Pool** |
| Locked filter | Default All; the SOP applies Locked | Locked |
| Note title | Both `[B1 Homes] Order 2600001B/048 Please find attached …` and plain `Please find attached …` | Always `[B1 Homes] Order 2600001B/048` |
| Source | Agent 1 (MySys Only) | The sender's email |
| Duplicate Notes for one PO | Seen (two per PO) | Unknown |
| Last step | **Solved** (no Resolve button) | **Unknown: check in Stage 3B** whether live has Resolve |
| Login | Username, Password, "Log in"; also a "Microsoft account login" link. No MFA step seen | Not checked |
| Everything else | As mapped | Assumed the same; not verified |

## Open items

1. ~~Duplicate Notes per PO~~ **Done:** the first copy processed is booked, any other skips `DUPLICATE_TASK` (`SPEC.md` → MySys screen rules → Note Pool).
2. ~~Read back PO number and document after Submit~~ **Done (M0b.2, row 19):** PO number and Note on the task detail screen, the PDF in the project's Documents tab under the new task's section. B1's duplicate check still counts any non-Cancelled Compaction Test task (it doesn't open each task); Summit's reads each live one's PO number the same way (decisions, 15 Dec 2026, a second compaction).
3. **Note field and upload:** Note = the Note's body (`SPEC.md` → MySys screen rules). Upload: **Documents**, as the admin does (decisions, 12 Nov 2026; `SPEC.md` open question 11); the walkthrough's PO Documents never reaches the task. The upload is saved only by Submit (M0b.2).
4. ~~Creator and PO Number~~ **Done:** one Creator field (row 08), set to Perth Scheduling; PO Number is not prefilled (row 24).
5. ~~Link to Project search screens~~ **Done (M0b.2, row 20).**
6. **Note-to-task link:** the Note links to the project only (Task `---`). That's what `SPEC.md` S4 checks.
7. ~~Denylist additions~~ **Done:** Pending, Undo Cancellation, Un-Hold and Change Project are in the spec's denylist (v1.5) and `SPEC.md` → Never (v1.9).
8. ~~Weak locators to anchor on labels~~ **Done:** the filters, Note window lists and Projects search in M0b.1 (row 26); Creator, Multiple Units, PO Number, PO Contact, Sale Office, Delivery Office, Note and both Choose File inputs by their label block (rows 08–09), the Hold confirm by its heading block (row 11), in M0b.2. None needs `nth` or a generated id.
9. **Live:** pool, title, Locked filter, whether a Resolve button exists, and which Projects search column ends with `/048` (3–4 results per internal number on live; Stage 3B). **Answered by Joey's look, 10 Nov 2026:** PO Allocation Pool + Locked; title `[B1 Homes] Order <internal no>/048`; Solved (no Resolve button); one Projects row per internal number with Client Ref No. the bare number, and W2's project Documents row has Type Purchase Order, as on test (G.7's first run; decisions, 11 Nov 2026, live document Type; the 10 Nov answer Client Documents was the task's own Documents tab).
10. ~~Notes with no attachment or two attachments~~ **Done without mapping:** the attachment rule in `SPEC.md` (decisions, 25 Oct 2026). An open Note window does not refresh its Assignee (row 23, M0b.2).
