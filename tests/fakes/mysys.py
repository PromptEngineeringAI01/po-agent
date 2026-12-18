"""Seam 2's fake MySys: the driver's and the booker's MySys steps, faked at
the module-function seam, for the offline run-loop tests.

Nothing opens a browser: `install` patches every name in `DRIVER_NAMES`
(and, for the booker, `BOOKER_DRIVER_NAMES` and `BOOKING_NAMES`) with a
`FakeMySys` method. The decision engine and both PDF readers run for real
on a fake PDF built by seam 1's `text_pdf` (no committed PDF). The fake
keeps each Note's assignee, so a test can check where every Note ends.

A comment that cites `docs/screen-map.md` (row NN) or `docs/decisions.md`
(date, title) names where a behaviour of the fake comes from. A behaviour
with no such comment has no mapped source. Values are fake.
"""

from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import pytest
from seam1.seam1_cases import CASES, text_pdf

from po_agent.core import run
from po_agent.core.errors import AccuracyBreach, UnexpectedScreen, WriteNotStarted
from po_agent.core.models import (
    COMPACTION_TEST,
    Attachment,
    MySysLookup,
    NotePoolFilters,
    NotePoolRow,
    ProjectTask,
    SearchRow,
    TaskWithVariations,
    VariationSubRow,
)
from po_agent.mysys import booking, driver
from po_agent.mysys.guard import ActionGuard

# The test site's pool (screen-map "Live vs test") and the agent's user name
# (screen-map rows 03-04; config/test.toml, decisions, 1 Dec 2026, test-site
# Agent 1 renamed).
POOL = "Agent Pool"
AGENT = "Agent 1 (B1 Homes)"
PERSON = "<a person>"
CLEAN = next(case for case in CASES if case.id == "p1-clean")
FILE = "2600001B_048_1.pdf"  # the attachment's file name (screen-map row 05)
# Both readers read these lines alike (as tests/seam1/test_seam1_real_data.py).
PDF = text_pdf([line for line in CLEAN.pypdf_text.splitlines() if "(" not in line])


@dataclass
class FakeNote:
    """One Note as the fake MySys holds it. `fail_at`, `person_takes_at` and
    `kill_at` name a call ("check": every call of that name) or one call by
    its count for this Note ("check#2": the second)."""

    internal_no: str
    assignee: str = POOL
    linked: bool = False
    names: tuple[str, ...] = (FILE,)
    lookup: MySysLookup = CLEAN.lookup
    # How many projects B1's check before the take finds for this Note's
    # internal number (decisions, 15 Dec 2026, project check before the take).
    projects: int = 1
    body: str = CLEAN.note.body  # what the body read returns
    pdf: bytes = PDF  # the one PDF's bytes, when it downloads
    fail_at: str | None = None  # a call name that raises `fail_with`
    fail_with: type[BaseException] = UnexpectedScreen
    # A call during which a person takes it: the Note Pool list is read once
    # per run, so a person can take a listed Note before the agent reaches it
    # (decisions, 2 Nov 2026, decide-only: how each Note is opened).
    person_takes_at: str | None = None
    kill_at: str | None = None  # a call during which `enabled` is set false
    # A call during which a person links the Note to a project: Link to
    # Project no longer shows (screen-map rows 02, 13).
    link_at: str | None = None
    # A call during which the Note leaves the list (Solved, Discarded or
    # moved by a person): found again, it is no longer listed (row 25).
    unlist_at: str | None = None
    listed: bool = True
    taken: int = 0


class FakePage:
    """The page `open_browser` yields; closing its context is recorded."""

    def __init__(self, calls: list[str]) -> None:
        self.context = SimpleNamespace(close=lambda: calls.append("context_closed"))


@dataclass
class FakeMySys:
    notes: dict[str, FakeNote]
    rows: tuple[NotePoolRow, ...]
    fail_return: bool = False
    close_fails: bool = False  # closing a browser raises (Chromium gone)
    break_log_at: str | None = None  # a call after which the run log can't be written
    logs_dir: Path | None = None
    # What the stale-Note read (3.6) lists on page 1 of `agent_pages`.
    agent_rows: tuple[NotePoolRow, ...] = ()
    agent_pages: int = 1
    # What live's stale-Note read, My Notes, lists on page 1 of `my_notes_pages`.
    my_notes_rows: tuple[NotePoolRow, ...] = ()
    my_notes_pages: int = 1
    pool_pages: int = 1  # pages of the run's filtered Note Pool read
    config_dir: Path | None = None  # the run's config, for `kill_at`
    # The file `kill_at` turns `enabled` off in, under `config_dir`: the
    # site's, or a client's own (Summit: clients/summit.toml).
    kill_file: str = "test.toml"
    # The Note window's user and pool lists, placeholders left out, for
    # Summit's return to the original assignee (screen-map row 26).
    note_users: tuple[str, ...] = ()
    note_pools: tuple[str, ...] = ()
    task_no: str = "tsk_200002"  # the task the fake Submit creates
    # The Create New Task form's Creator options, placeholder left out
    # (screen-map row 08); None: every creator is an option. A creator not
    # among them stops W1 as the real form read does (task 9.14).
    creator_options: tuple[str, ...] | None = None
    current: str | None = None  # the Note last named in a call
    # The task names each project lookup was asked to settle on and read
    # with their Variations (Agent 3's peek, task 10.9); () for B1 and Summit.
    targets: list = field(default_factory=list)
    # Client Internal No. -> the Compaction Test tasks the fake Submit added
    # to that project, each with its PO Number: a later lookup of the project
    # lists them, as the real Tasks table and task detail do (screen-map rows
    # 10, 19), so a second Note for the same project reads the first one's.
    booked: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    filled_po: str = ""  # the PO Number last typed into Create New Task
    filled_name: str = ""  # the task last ticked there
    # Each task the fake Submit made -> its name.
    booked_names: dict[str, str] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)
    downloads: list[Path | None] = field(default_factory=list)
    reads: int = 0
    counts: Counter = field(default_factory=Counter)  # (Note ID, call name)
    # What the run passed in: the Note Pool filters, (Note ID, body rule),
    # (step, project rule), W2's Documents Type (task 9.4: the client's) and
    # (step, agent) where a read-back names the agent.
    filters: list = field(default_factory=list)
    body_rules: list = field(default_factory=list)
    rules: list = field(default_factory=list)
    document_types: list = field(default_factory=list)
    agents: list = field(default_factory=list)
    # (step, creator) where the booker sets or reads back the Creator, and
    # (step, names) where it reads back the Documents file name (task 9.14).
    creators: list = field(default_factory=list)
    document_names: list = field(default_factory=list)
    # With `record_actions`, each fake step appends to the run's guard
    # history the actions the real step takes through guard.act (named after
    # mysys/driver.py and mysys/booking.py), so a test can read which kinds
    # of action a run took. Off: B1's tests see the history as before.
    record_actions: bool = False
    guard: ActionGuard | None = None  # the run's guard, kept at login
    # Agent 3's Variation writes (task 10.10; screen-map rows 35-39). The
    # New Variation form's Creator default: None, the task's Task Creator,
    # as live preselects it (row 36). `recheck_changed_at` names a reopen
    # call ("reopen_variation#2": the second) whose Tasks read shows every
    # target task with an open Variation: Status Variation, no Variation
    # button (row 35). Each Submit adds one Variation sub-row, numbered from
    # `variation_no`, Lodged By the agent that took the Note and Task
    # Creator the task's (row 35).
    form_creator: str | None = None
    form_creator_at: str | None = None  # the creator call it applies at; None: all
    recheck_changed_at: str | None = None
    variation_no: int = 400001
    taker: str | None = None  # the agent the last take named
    # What the writes were given: (task, PO Number, Note, the PDF's name) per
    # form filled and each user Note B went to. V3 (Joey, 14 Dec 2026): on
    # a Summit Homes Display job the run assigns each Variation's owner
    # (`stage_owners`, the owner given per assign); on any other Summit
    # company it only reads it: each read of the new Variation's Active
    # Stage owner records the owner the run expected, and shows the next of
    # `stage_owner_shown`, or, with none left, that expected owner.
    variation_forms: list = field(default_factory=list)
    # Per New Variation form: its task and each file uploaded to Client
    # Documents, (name, bytes), in upload order (decisions, 18 Dec 2026).
    variation_uploads: list = field(default_factory=list)
    stage_owners: list = field(default_factory=list)
    stage_owner_reads: list = field(default_factory=list)
    stage_owner_shown: list = field(default_factory=list)
    assigned_users: list = field(default_factory=list)
    variation_tasks: dict = field(default_factory=dict)  # task number -> task

    def _acted(self, guard: ActionGuard, *actions: str) -> None:
        if self.record_actions:
            guard.history.extend((action, "done") for action in actions)

    def _note(self, window: str) -> tuple[str, FakeNote]:
        note_id = window.removeprefix("window-")
        return note_id, self.notes[note_id]

    def _call(self, name: str, note_id: str | None = None) -> None:
        self.calls.append(f"{name} {note_id}" if note_id else name)
        if note_id:
            self.current = note_id
            self.counts[note_id, name] += 1
        note = self.notes.get(note_id) if note_id else None
        named = (name, f"{name}#{self.counts[note_id, name]}")
        if note and note.person_takes_at in named:
            note.assignee = PERSON
        if note and note.link_at in named:
            note.linked = True
        if note and note.unlist_at in named:
            note.listed = False
        if note and note.kill_at in named:
            toml = self.config_dir / self.kill_file
            text = toml.read_text("utf-8")
            assert "enabled = true" in text
            toml.write_text(text.replace("enabled = true", "enabled = false"), "utf-8")
        if self.break_log_at == name:
            # The run log becomes a folder: the next write raises OSError.
            self.break_log_at = None  # once
            (log,) = self.logs_dir.glob("*.jsonl")
            log.unlink()
            log.mkdir()
        if note and note.fail_at in named:
            if note.fail_with is UnexpectedScreen:
                raise UnexpectedScreen("fake failure", note_id=note_id)
            raise note.fail_with("fake failure")

    @contextmanager
    def open_browser(self, *, headed, slow_mo, downloads=None):
        self.calls.append("open_browser")
        self.downloads.append(downloads)
        try:
            yield FakePage(self.calls)
        finally:
            self.calls.append("closed")
            if self.close_fails:
                raise RuntimeError("fake close failure")

    def go_home(self, page, base_url):
        self.calls.append("go_home")

    def login(self, guard, page, username, password):
        self.calls.append("login")  # Username, Password, "Log in" (screen-map row 26)
        self.guard = guard
        self._acted(guard, "login_username", "login_password", "login_submit")

    def open_note_pool(self, guard, page):
        self.calls.append("open_note_pool")
        self._acted(guard, "open_project_tab", "open_note_pool")
        return "panel"

    def leave_menu(self, guard, page):
        self.calls.append("leave_menu")
        self._acted(guard, "move_pointer_off_menu")

    def set_note_pool_filters(self, guard, panel, filters: NotePoolFilters):
        # The list reloads by itself after a filter change (screen-map row 27).
        self.calls.append("filters")
        self.filters.append(filters)
        chosen = (
            ("set_pool_filter", filters.pool),
            ("set_source_filter", filters.source),
            ("set_locked_filter", filters.locked),
        )
        self._acted(guard, *(action for action, value in chosen if value))
        if filters.search is not None:  # B1 on live: fill, then Refresh (row 27)
            self._acted(guard, "search_note_pool", "refresh_note_pool")

    def read_note_pool(self, guard, panel, *, with_source=False):
        # Page 1 of `pool_pages`, as the footer "Page 1 of N" tells (screen-map
        # row 01); more than one page stops the run (decisions, 5 Nov 2026,
        # silent-skip alert and more pages). `with_source`: the Source column
        # is read too (screen-map row 01's columns; Summit, task 9.11).
        self.reads += 1
        self.calls.append("read with source" if with_source else "read")
        return driver.NotePoolList(
            rows=self.rows, total=len(self.rows), pages=self.pool_pages
        )

    def read_agent_notes(self, guard, panel, agent):
        # The stale-Note read: Pending Notes under All Users, All Pools, page 1
        # only (decisions, 3 Nov 2026, assignee check and stale-Note stop).
        self.calls.append("agent_notes")
        rows = self.agent_rows
        return driver.NotePoolList(rows=rows, total=len(rows), pages=self.agent_pages)

    def reload_home(self, guard, page, base_url, username, password):
        self.calls.append("reload_home")

    def open_my_notes(self, guard, page):
        # Live's stale-Note read (screen-map row 29; decisions, 10 Nov 2026,
        # live stale-Note read from My Notes).
        self.calls.append("open_my_notes")
        self._acted(guard, "open_project_tab", "open_my_notes")
        return "my-notes"

    def read_my_notes(self, panel):
        # The Notes assigned to the logged-in user, page 1 of
        # `my_notes_pages` (screen-map row 29).
        assert panel == "my-notes"
        self.calls.append("my_notes")
        rows = self.my_notes_rows
        return driver.NotePoolList(
            rows=rows, total=len(rows), pages=self.my_notes_pages
        )

    def find_note_again(self, guard, page, base_url, username, password, note_id):
        # The real one reloads base_url first: a reload before every Note
        # (decisions, 2 Nov 2026, decide-only: how each Note is opened;
        # screen-map row 25).
        self._call("find_again", note_id)
        self._acted(
            guard,
            "open_project_tab",
            "open_note_pool",
            "move_pointer_off_menu",
            "set_pool_filter",
            "set_locked_filter",
            "search_note_pool",
            "refresh_note_pool",
            "open_note",
        )
        if not self.notes[note_id].listed:
            raise UnexpectedScreen("Note not found again", note_id=note_id)
        return f"window-{note_id}"

    def find_listed_note(self, guard, page, base_url, username, password, note_id):
        # As find_note_again, but a Note no longer listed is None, not an
        # error (Agent 3's Note B, task 10.9; row 25).
        self._call("find_again", note_id)
        self._acted(
            guard,
            "open_project_tab",
            "open_note_pool",
            "move_pointer_off_menu",
            "set_pool_filter",
            "set_locked_filter",
            "search_note_pool",
            "refresh_note_pool",
        )
        if not self.notes[note_id].listed:
            return None
        self._acted(guard, "open_note")
        return f"window-{note_id}"

    def read_assignee(self, window):
        # "Assignee:" in the Note window (screen-map row 02), read from a
        # freshly opened window: an open one does not refresh (row 23).
        note_id, note = self._note(window)
        self._call("assignee", note_id)
        return note.assignee

    def take_note(self, guard, window, agent, log, note_id):
        # After Assign, "Assignee:" reads the agent (screen-map rows 03-04).
        _, note = self._note(window)
        note.taken += 1
        self.taker = agent
        self._call("take", note_id)
        self._acted(
            guard, "untick_send_email_notification", "select_note_user", "assign_note"
        )
        note.assignee = agent

    def is_unlinked(self, window, log, note_id):
        # Step 2a: Link to Project shows until the Note is linked; after, a
        # project button and Change Project (screen-map rows 02, 13).
        _, note = self._note(window)
        self._call("2a", note_id)
        return not note.linked

    def attachment_names(self, window):
        # Each "Download document" link's file_name (screen-map row 02).
        note_id, note = self._note(window)
        self._call("names", note_id)
        return note.names

    @contextmanager
    def note_downloads(self, page, folder):
        yield

    def download_pdf(self, guard, page, window):
        # Exactly one link whose file_name ends .pdf, else no download
        # (screen-map rows 21-23; decisions, 25 Oct 2026, M0b.1).
        note_id, note = self._note(window)
        self._call("download", note_id)
        if len(note.names) != 1 or not note.names[0].lower().endswith(".pdf"):
            return None
        self._acted(guard, "download_attachment")
        return driver.Pdf(file_name=note.names[0], data=note.pdf)

    def download_attachments(self, guard, page, window):
        # Agent 3's Note B: every link's file, each by its own name, any
        # type; none, with no click, when there is no link or one has no
        # file_name (decisions, 18 Dec 2026). A file's bytes: "fake <name>".
        note_id, note = self._note(window)
        self._call("download_all", note_id)
        if not all(note.names):
            return ()
        self._acted(guard, *["download_attachment"] * len(note.names))
        return tuple(
            Attachment(name=name, data=f"fake {name}".encode()) for name in note.names
        )

    def note_body(self, window, body):
        # The Note body: B1's one line ending with the file name (screen-map
        # row 02); a Summit Note's, the email iframe's text (SUMMIT_BODY).
        note_id, note = self._note(window)
        self._call("body", note_id)
        self.body_rules.append((note_id, body))
        return note.body

    def find_project(
        self, guard, page, base_url, username, password, internal_no, rule
    ):
        # The Projects search alone, no Note named and no project opened
        # (screen-map row 06): a missing number shows "No record found.".
        note = next(n for n in self.notes.values() if n.internal_no == internal_no)
        self.calls.append(f"find_project {internal_no}")
        self._acted(
            guard,
            "open_project_tab",
            "open_projects_subtab",
            "search_project",
            "submit_project_search",
        )
        if note.fail_at == "find_project":
            raise note.fail_with("fake failure")
        found = tuple(
            SearchRow(
                pln=f"pln_{10001 + i}", client_ref_no=internal_no, company="B1 Homes"
            )
            for i in range(note.projects)
        )
        return rule.match(found, False, internal_no)

    def project_lookup(
        self,
        guard,
        page,
        base_url,
        username,
        password,
        internal_no,
        rule,
        *,
        variation_targets=(),
        task_names=(COMPACTION_TEST,),
    ):
        # The real one reloads base_url: the Note window is gone after it
        # (screen-map rows 25, 27).
        matches = [n for n, v in self.notes.items() if v.internal_no == internal_no]
        # Two Notes for one project: the one in hand.
        (note_id,) = [self.current] if self.current in matches else matches
        self._call("lookup", note_id)
        self.rules.append(("lookup", rule))
        self.targets.append(tuple(variation_targets))
        self._acted(
            guard,
            "open_project_tab",
            "open_projects_subtab",
            "search_project",
            "submit_project_search",
            "open_project",
        )
        lookup = self.notes[note_id].lookup
        booked = self.booked.get(internal_no, [])
        if not booked:
            return lookup
        added = tuple(
            ProjectTask(
                task_no=task_no,
                name=self.booked_names[task_no],
                status="On Hold",
                task_creator="Fake Creator",
            )
            for task_no, _ in booked
        )
        return MySysLookup(
            search_rows=lookup.search_rows,
            more_pages=lookup.more_pages,
            project_internal_no=lookup.project_internal_no,
            address=lookup.address,
            project_tasks=(*lookup.project_tasks, *added),
            # Each live task's PO Number, read on its detail (row 19). Plain
            # values: the shared model checks them.
            task_pos=(
                *lookup.task_pos,
                *(
                    {"task_no": n, "po_number": po}
                    for n, po in booked
                    if self.booked_names[n] in task_names
                ),
            ),
        )

    def return_note(self, guard, window, agent, pool, log, note_id):
        # One Assign with --Select User-- and the pool: "Assignee:" reads the
        # pool (screen-map rows 15, 15b).
        _, note = self._note(window)
        self._call("return", note_id)
        self._acted(
            guard,
            "untick_send_email_notification",
            "select_note_user",
            "select_note_pool",
            "assign_note",
        )
        if self.fail_return:
            raise UnexpectedScreen("fake return failure", note_id=note_id)
        note.assignee = pool

    def return_to_assignee(self, guard, window, agent, assignee, log, note_id):
        # Summit's return (SPEC.md -> Return to the original assignee): one
        # Assign to the name as the window's lists show it; `---` by the
        # Assignee block's user Unlink (decisions, 27 Nov 2026); a name in
        # both lists or neither is not returned (decisions, 26 Nov 2026).
        _, note = self._note(window)
        self._call("return", note_id)
        name = assignee.strip()
        if name == UNASSIGNED:
            self._acted(guard, "untick_send_email_notification", "unlink_assignee")
            if self.fail_return:
                raise UnexpectedScreen("fake return failure", note_id=note_id)
            note.assignee = UNASSIGNED
            return
        if (name in self.note_users) == (name in self.note_pools):
            raise UnexpectedScreen("Note not returned", note_id=note_id)
        self._acted(
            guard,
            "untick_send_email_notification",
            "select_note_user",
            "select_note_pool",
            "assign_note",
        )
        if self.fail_return:
            raise UnexpectedScreen("fake return failure", note_id=note_id)
        note.assignee = name

    # --- the booker's MySys steps (4.5), named after the Note in hand ------------

    def _step(self, name: str) -> None:
        self._call(name, self.current)

    def search_note(self, guard, page, base_url, username, password, note_id):
        # The assignee check before W1 and W4 (controls.assignee_check): the
        # Note ID searched under All Pools lists its row with its Assignee
        # (screen-map row 27; decisions, 3 Nov 2026, assignee check and
        # stale-Note stop).
        self._call("check", note_id)
        note = self.notes[note_id]
        rows = (row(note_id, note.internal_no, assignee=note.assignee),)
        return "panel", driver.NotePoolList(rows=rows, total=1, pages=1)

    def reopen_project(
        self,
        guard,
        page,
        base_url,
        username,
        password,
        proceed,
        rule,
        *,
        task=None,
    ):
        # The project window (screen-map row 07).
        self._call("reopen", proceed.note_id)
        self.rules.append(("reopen", rule))
        return "project"

    def open_task_form(self, guard, page, project):
        self._step("form")  # Create New Task (screen-map row 08)
        return "form"

    def fill_task_form(
        self,
        guard,
        form,
        po_number,
        body,
        file_name,
        data,
        *,
        creator,
        filed_as=None,
        name=COMPACTION_TEST,
        look_first=False,
    ):
        self._step("fill")  # the task ticked and filled (screen-map row 09)
        self.filled_name = name
        self.filled_po = po_number
        self.creators.append(("fill", creator))
        self.document_names.append(("fill", filed_as))
        # The option is read before anything is selected: exactly one
        # option equal to the creator once both are stripped (decisions,
        # 26 Nov 2026, Summit booking).
        options = self.creator_options
        wanted = creator.strip()
        if options is not None and [o.strip() for o in options].count(wanted) != 1:
            raise WriteNotStarted(
                "creator not an option", reason="CREATOR_UNKNOWN", step="W1"
            )

    def submit_task(self, guard, form):
        self._step("submit")  # the write (screen-map row 08)
        guard.history.append(("submit_task", "done"))
        # From the click on the task exists, whatever stops the run after it.
        tasks = self.booked.setdefault(self.notes[self.current].internal_no, [])
        number = int(self.task_no.removeprefix("tsk_")) + len(tasks)
        tasks.append((f"tsk_{number}", self.filled_po))
        self.booked_names[f"tsk_{number}"] = self.filled_name

    def new_task_after_submit(self, form, project, before, *, name=COMPACTION_TEST):
        # One new task of that name on the project (screen-map row 10).
        self._step("new_task")
        task_no, _ = self.booked[self.notes[self.current].internal_no][-1]
        assert self.booked_names[task_no] == name
        assert task_no not in before  # step 10's numbers, older tasks' too
        return task_no

    def check_new_task_row(
        self, project, task_no, agent, *, creator, name=COMPACTION_TEST
    ):
        self._step("task_row")  # the new task's details row (screen-map row 10)
        self.agents.append(("task_row", agent))
        self.creators.append(("task_row", creator))
        return "details"

    def open_task_detail(self, guard, project, details, *, creator):
        self._step("open_detail")  # opened from the details row (screen-map row 19)
        self.creators.append(("open_detail", creator))

    def check_task_detail(
        self,
        page,
        task_no,
        po_number,
        body,
        agent,
        *,
        creator,
        name=COMPACTION_TEST,
    ):
        self._step("detail")  # the task detail screen (screen-map row 19)
        self.agents.append(("detail", agent))
        self.creators.append(("detail", creator))
        return "detail-window"

    def task_documents_shown(
        self, page, window, file_name, document_type, *, filed_as=None
    ):
        # The task's own Client Documents block (screen-map row 19), read
        # with no click; W2 uses it only when the project's Documents tab
        # shows nothing (issue 268), which this fake's tab never does.
        return False

    def back_to_project(self, guard, page, window, pln):
        self._step("back")  # "-- Select Task --" (screen-map row 19)

    def check_project_document(
        self,
        guard,
        page,
        pln,
        task_no,
        file_name,
        document_type,
        *,
        filed_as=None,
        task_documents=False,
        name=COMPACTION_TEST,
    ):
        # The new task's section of the project's Documents tab (screen-map
        # row 19).
        self._step("document")
        self.document_types.append(document_type)
        self.document_names.append(("document", filed_as))

    def project_window(self, page, pln):
        self._step("project_window")  # the project window (screen-map row 07)
        return "project"

    def open_hold(self, guard, page, project, task_no, name=COMPACTION_TEST):
        # Found by its number and name, as the real one's header row is.
        assert self.booked_names[task_no] == name
        self._step("open_hold")  # the Hold Task dialog (screen-map row 11)
        return "dialog"

    def fill_hold(self, guard, dialog):
        self._step("fill_hold")  # Note = ON HOLD UNTIL CALL UP (screen-map row 11)

    def confirm_hold(self, guard, page, dialog):
        self._step("confirm_hold")  # the dialog's own Hold (screen-map row 11)
        guard.history.append(("confirm_hold", "done"))

    def check_on_hold(self, project, task_no, name=COMPACTION_TEST):
        assert self.booked_names[task_no] == name
        self._step("on_hold")  # Un-Hold and "On-hold" (screen-map row 12)

    def link_project(
        self, guard, page, window, pln, *, log=None, note_id=None, step="W4"
    ):
        # The real one reads Send Email back unticked right before Link to
        # Project and again right before its committing select, each an
        # `email_notification_unticked` event in `log`, as guard.act records
        # them (decisions, 4 Nov 2026, W4 and W5; 20 Nov 2026, one Send Email
        # control; screen-map rows 13, 20).
        self._step("link")
        for action in ("link_to_project", "link_select_project"):
            _unticked(log, note_id, step)
            guard.history.append((action, "done"))

    def log_line_count(self, window):
        self._step("log_count")
        return 0

    def mark_solved(self, guard, window, agent, *, log=None, note_id=None, step="W5"):
        # Send Email read back unticked (an event in `log`), then Solved once
        # (decisions, 4 Nov 2026, W4 and W5; 20 Nov 2026, one Send Email
        # control; screen-map row 14).
        self._step("solved")
        self.agents.append(("solved", agent))
        _unticked(log, note_id, step)
        guard.history.append(("mark_solved", "done"))  # as guard.act records it

    def check_solved_log(self, window, before):
        self._step("solved_log")  # "Status changed: ... to Solved" (screen-map row 14)

    def gone_from_pending(self, guard, page, base_url, username, password, note_id):
        # A Solved Note leaves the Pending list (screen-map row 14).
        self._call("gone", note_id)

    # --- Agent 3's Variation writes (task 10.10), named after the Note in hand ---

    def reopen_variation_project(
        self, guard, page, base_url, username, password, pln, internal_no, rule, names
    ):
        # V1's reopen: the project found and opened again, its Tasks table
        # read once settled on the target tasks (screen-map rows 06, 07, 35).
        self._step("reopen_variation")
        self.rules.append(("reopen_variation", rule))
        self.targets.append(tuple(names))
        self._acted(
            guard,
            "open_project_tab",
            "open_projects_subtab",
            "search_project",
            "submit_project_search",
            "open_project",
        )
        tasks = self.notes[self.current].lookup.variation_tasks
        count = self.counts[self.current, "reopen_variation"]
        if self.recheck_changed_at in ("reopen_variation", f"reopen_variation#{count}"):
            tasks = tuple(
                t.model_copy(update={"status": "Variation", "variation_button": False})
                for t in tasks
            )
        self.variation_tasks.update({t.task_no: t for t in tasks})
        return "project", tasks

    def check_sub_rows(self, guard, project, task):
        # The task's existing sub-rows read as V2 will read the new one (read
        # only; review of 10.10).
        self._step("sub_rows")

    def open_variation_form(self, guard, page, project, task_no):
        # The task header's Variation opens New Variation (screen-map row 36).
        self._step("variation_form")
        self._acted(guard, "open_variation_form")
        return f"form-{task_no}"

    def variation_creator(self, form):
        # The Creator select's preselected option (screen-map row 36).
        self._step("creator")
        task = self.variation_tasks[form.removeprefix("form-")]
        count = self.counts[self.current, "creator"]
        at = (None, "creator", f"creator#{count}")
        if self.form_creator is None or self.form_creator_at not in at:
            return task.task_creator
        return self.form_creator

    def fill_variation_form(self, guard, form, po_number, body, uploads):
        # PO Number, Client Documents (each file its own upload: the PDF,
        # then Note B's; decisions, 18 Dec 2026), Note (row 36).
        self._step("fill_variation")
        self._acted(
            guard,
            "set_variation_po_number",
            *["upload_variation_client_document"] * len(uploads),
            "set_variation_note",
        )
        task = form.removeprefix("form-")
        self.variation_forms.append((task, po_number, body, uploads[0].name))
        self.variation_uploads.append(
            (task, tuple((upload.name, upload.data) for upload in uploads))
        )

    def check_variation_form(self, form, *, creator, po_number, body, uploads):
        self._step("check_variation")  # every field read back (row 36)

    def submit_variation(self, guard, form):
        self._step("submit_variation")  # the write (row 36)
        guard.history.append(("submit_variation", "done"))

    def reopen_after_submit(self, guard, page, login, form, proceed, rule, names):
        # V2: the form closed, the project reopened from a fresh page, as
        # V1's reopen (V.4, 3 Dec 2026: live's window held from before the
        # Submit never showed the new sub-row).
        self._step("reopen_after_submit")
        self._acted(
            guard,
            "open_project_tab",
            "open_projects_subtab",
            "search_project",
            "submit_project_search",
            "open_project",
        )
        return "project-after-submit"

    def new_variation(self, form, project, task_no, before, *, agent, creator):
        # The one new sub-row under the task, Lodged By the agent that took
        # the Note and Task Creator the task's (screen-map row 35). As live
        # (V.4, 3 Dec 2026): only a project window opened after the Submit
        # shows it; the one held from before it shows none.
        self._step("new_variation")
        if project != "project-after-submit":
            raise AccuracyBreach("not one new Variation", field="variation")
        number = f"tsk_{self.variation_no}"
        self.variation_no += 1
        task = self.variation_tasks[task_no]
        return VariationSubRow(
            task_no=number, lodged_by=self.taker, task_creator=task.task_creator
        )

    def open_variation_detail(self, guard, page, project, variation_no, creator):
        self._step("variation_detail")  # its details row clicked (row 37)
        self._acted(guard, "open_variation_detail")
        return f"detail-{variation_no}"

    def check_variation_detail(self, window, variation_no, po_number, body, uploads):
        self._step("check_detail")  # PO Number, Notes, Client Documents (row 37)

    def set_stage_owner(self, guard, page, window, owner):
        # V3 on a Summit Homes Display job: Active Stage's owner -> Assign
        # Stage Owner for Stage, the owner chosen, Submit (rows 38-39; Joey,
        # 14 Dec 2026).
        self._step("stage_owner")
        self._acted(
            guard, "open_stage_owner", "select_stage_owner", "submit_stage_owner"
        )
        self.stage_owners.append(owner)

    def read_stage_owner(self, page, window, expected):
        # V3 on any other Summit company: the new Variation's Active Stage
        # owner read, nothing pressed (screen-map row 38; Joey, 14 Dec 2026:
        # the admin sets it).
        self._step("stage_owner_read")
        self.stage_owner_reads.append(expected)
        return self.stage_owner_shown.pop(0) if self.stage_owner_shown else expected

    def assign_to_user(self, guard, window, agent, user, log, note_id, step):
        # V5: one Assign to a user, --Select Pool--; "Assignee:" reads the
        # user (screen-map rows 03-04).
        _, note = self._note(window)
        self._call("assign_to", note_id)
        self._acted(
            guard, "untick_send_email_notification", "select_note_user", "assign_note"
        )
        self.assigned_users.append(user)
        note.assignee = user


def _unticked(log, note_id, step):
    # The real check's event for a box read back unticked; at W4 and W5 a
    # run-log write that fails never stops the booking (SPEC -> Safe trace).
    if log is None:
        return
    try:
        log.event("email_notification_unticked", note_id=note_id, step=step, ok=True)
    except OSError:
        pass


DRIVER_NAMES = (
    "open_browser",
    "go_home",
    "login",
    "open_note_pool",
    "leave_menu",
    "set_note_pool_filters",
    "read_note_pool",
    "read_agent_notes",
    "reload_home",
    "open_my_notes",
    "read_my_notes",
    "find_note_again",
    "read_assignee",
    "take_note",
    "is_unlinked",
    "attachment_names",
    "note_downloads",
    "download_pdf",
    "download_attachments",
    "note_body",
    "find_project",
    "project_lookup",
    "return_note",
)
# Summit's return to the original assignee (task 9.13).
SUMMIT_DRIVER_NAMES = ("return_to_assignee",)
# Agent 3's find of Note B, which may have left the list (task 10.9), and
# its Variation writes' driver steps (task 10.10).
VARIATION_DRIVER_NAMES = (
    "find_listed_note",
    "reopen_variation_project",
    "assign_to_user",
)
# Agent 3's Variation booker's MySys steps (task 10.10).
VARIATION_NAMES = (
    "check_sub_rows",
    "open_variation_form",
    "variation_creator",
    "fill_variation_form",
    "check_variation_form",
    "submit_variation",
    "reopen_after_submit",
    "new_variation",
    "open_variation_detail",
    "check_variation_detail",
    "set_stage_owner",
    "read_stage_owner",
)
# The booker's MySys steps (4.5).
BOOKER_DRIVER_NAMES = (
    "search_note",
    "reopen_project",
    "log_line_count",
    "gone_from_pending",
)
BOOKING_NAMES = (
    "open_task_form",
    "fill_task_form",
    "submit_task",
    "new_task_after_submit",
    "check_new_task_row",
    "open_task_detail",
    "check_task_detail",
    "task_documents_shown",
    "back_to_project",
    "check_project_document",
    "project_window",
    "open_hold",
    "fill_hold",
    "confirm_hold",
    "check_on_hold",
    "link_project",
    "mark_solved",
    "check_solved_log",
)


def row(note_id: str, internal_no: str, *, assignee=POOL) -> NotePoolRow:
    # Project reads "---" until the Note is linked (screen-map row 01).
    return NotePoolRow(
        note_id=note_id,
        subject_note=f"Please find attached file {internal_no}_048_1.pdf",
        project="---",
        assignee=assignee,
    )


# Summit-shaped Note Pool rows (SPEC.md -> Client 2, Which Notes). Live's
# Note Pool shows a Summit email Note's title alone in Subject/Note and the
# bare sender address in Source (Joey's 23 Nov 2026 screenshot, kept in
# private/summit/). Fake mailbox, sender domain and companies.
SUMMIT_MAILBOX = "support@fake-mailbox.test"  # the Source filter's value
SUMMIT_SENDER = "noreply@fake-builder.test"  # the Source column's value
SUMMIT_AGENT = "Agent 2 (Summit Homes)"  # config/clients/summit.toml
UNASSIGNED = "---"  # an empty Assignee cell (screen-map row 01)


def summit_title(po: str = "123456/020/01", word: str = "READY") -> str:
    return f"Fake Builder Homes - Lot 1 St No 2 Sample Street - PO: {po} - {word}"


def summit_row(
    note_id: str,
    *,
    title: str | None = None,
    source: str = SUMMIT_SENDER,
    project: str = UNASSIGNED,
    assignee: str = UNASSIGNED,
) -> NotePoolRow:
    return NotePoolRow(
        note_id=note_id,
        subject_note=summit_title() if title is None else title,
        project=project,
        assignee=assignee,
        source=source,
    )


# A fake Summit PO as both readers read it (SPEC.md -> Client 2, PDF
# patterns: the company line on top, "Purchase Order No:", the item row
# between the DESCRIPTION header and the totals). Company names and
# creators may be committed (config/clients/summit.toml); everything else is
# fake.
SUMMIT_COMPANY = "Summit Homes Group"  # creator Compactions
SUMMIT_PO = "123456/020/01"
# A Summit email body: a header table, the PO details table, one line of
# text and a Disclaimer (Joey's live screenshots, 25 Nov 2026; shapes only).
SUMMIT_BODY = (
    "Fake Builder Header\n"
    "Purchase Order\t123456/020/01\n"
    "Fake line of text\n"
    "Disclaimer: fake disclaimer text"
)


def summit_pdf(
    po: str = SUMMIT_PO,
    company: str = SUMMIT_COMPANY,
    item: str = "COMPACTION TEST",
    items: tuple[str, ...] | None = None,
) -> bytes:
    """A PO ordering `item`, or each of `items`."""
    return text_pdf(
        [
            company,
            f"Purchase Order No: {po}",
            "Fake Supplier Order To",
            # The site address (decisions, 10 Dec 2026): SUMMIT_ADDRESS's.
            "Delivery:Lot No 1 St No 2",
            "FAKE STREET",
            "FAKEVILLE WA 6999",
            "DESCRIPTION Quantity Unit Price Total",
            *(items or (item,)),
            "Sub Total: $99.00",
            "Plus GST: $9.90",
            "Order Total: $108.90",
        ]
    )


def summit_file(po: str = SUMMIT_PO) -> str:
    # The attachment link's file name: the PDF's name, with "_" in the PO
    # (Joey's live screenshots, 25 Nov 2026).
    return f"Fake Order {po.replace('/', '_')}.pdf"


# The project's Address as live shows a Summit project (screen-map row 07):
# the street and suburb of summit_pdf's Delivery block (decisions, 10 Dec
# 2026).
SUMMIT_ADDRESS = "Lot 1 Fake Street Fakeville 6999 WA"


def summit_lookup(
    client_ref: str = "123456",
    *,
    company: str = SUMMIT_COMPANY,
    pln: str = "pln_20001",
    internal_no: str | None = None,
    address: str = SUMMIT_ADDRESS,
) -> MySysLookup:
    # One project by Client Ref No. under a table company, its Client
    # Internal No., Address and tasks (screen-map rows 06, 07, 10).
    return MySysLookup(
        search_rows=(SearchRow(pln=pln, client_ref_no=client_ref, company=company),),
        more_pages=False,
        project_internal_no=client_ref if internal_no is None else internal_no,
        address=address,
        project_tasks=(
            ProjectTask(
                task_no="tsk_300001",
                name="Site Start",
                status="Complete",
                task_creator="Fake Staff One",
            ),
        ),
    )


def summit_note(
    po: str = SUMMIT_PO, *, assignee: str = UNASSIGNED, **kwargs
) -> FakeNote:
    """A Summit Note that PROCEEDs (Summit Homes Group, creator Compactions),
    unless `kwargs` change it."""
    values: dict = {
        "names": (summit_file(po),),
        "pdf": summit_pdf(po),
        "body": SUMMIT_BODY,
        "lookup": summit_lookup(po.split("/")[0]),
    }
    values.update(kwargs)
    return FakeNote(po.split("/")[0], assignee=assignee, **values)


def summit_titled(po: str = SUMMIT_PO, company: str = SUMMIT_COMPANY) -> str:
    return f"{company} - Lot 1 Fake Street Fakeville - PO: {po} - READY"


# Agent 3-shaped Notes (SPEC.md -> Agent 3: Two Notes per job, PDF patterns;
# task 10.9). The sender address and domain and the mailbox are Agent 3's
# committed file's (committable: SPEC.md -> Agent 3 real data); the PO,
# client ref, titles, body and names are fake.
VARIATION_AGENT = "Agent 3 (Summit Variations)"
VARIATION_SENDER = "noreply@summithomesgroup.com.au"  # Note A's Source
REQUEST_SENDER = "fake.staff@summithomes.com.au"  # Note B's: the file's domain
VARIATION_PO = "123456/020/03"
# Note B's email body, line breaks kept (SPEC.md -> Agent 3, The peek).
REQUEST_BODY = "Fake amended report request\nDisclaimer: fake disclaimer text"
# Note B's one attachment, the plan (decisions, 18 Dec 2026).
REQUEST_FILE = "fake-123456_PLANS.pdf"
RESIDENTIAL = "Residential Analysis"
SITE_CLASSIFICATION = "Site Classification & Footing Details"


def variation_pdf(
    po: str = VARIATION_PO,
    company: str = SUMMIT_COMPANY,
    *,
    site_report: bool = False,
    recertification: bool = True,
) -> bytes:
    """A case-b Note A PO as both readers read it: the re-certification
    item alone; with `site_report`, case a: one SITE REPORT item more; with
    `site_report` and not `recertification`, case c: the SITE REPORT
    item alone (SPEC.md -> Agent 3, PDF patterns)."""
    recert = (
        ["STRUCTURAL DRAWINGS 1.000 EA 99.00 99.00", "RE-CERTIFICATION SINGLE STOREY"]
        if recertification
        else []
    )
    site = ["SITE REPORT 1.000 EA 50.00 50.00"] if site_report else []
    return text_pdf(
        [
            company,
            f"Purchase Order No: {po}",
            "DESCRIPTION Quantity Unit Price Total",
            *recert,
            *site,
            "Sub Total: $99.00",
            "Plus GST: $9.90",
            "Order Total: $108.90",
        ]
    )


def variation_lookup(
    client_ref: str = "123456",
    *,
    pln: str = "pln_20001",
    case_a: bool = False,
    site_owner: str = "Punit Kerai",
    residential: bool = True,
    residential_owner: str = "Benson Hui",
    company: str = SUMMIT_COMPANY,
    certified_by: dict[str, str] | None = None,
) -> MySysLookup:
    """One Summit project of `company` by Client Ref No. whose Residential
    Analysis task (tsk_300002, Owner `residential_owner`) is finished and
    shows its Variation button (screen-map row 35), read once as every task
    and as Agent 3's Tasks read (task 10.6). With
    `case_a`, a finished Site Classification & Footing Details task too
    (tsk_300003), Owner `site_owner` (Punit Kerai, one of SPEC's two, unless
    given), with an older Variation. Without `residential`, no Residential
    Analysis task (case c needs none). `certified_by`: task number ->
    Completed By of its Stage Table's Certify Analysis row as the peek read
    it ("" none or blank; Joey, 14 Dec 2026); a task left out was not read;
    None: no Stage Table read at all."""
    task = TaskWithVariations(
        task_no="tsk_300002",
        name=RESIDENTIAL,
        status="Certification Passed",
        task_creator="Fake Creator",
        owner=residential_owner,
        variation_button=True,
        variations=(),
    )
    site = TaskWithVariations(
        task_no="tsk_300003",
        name=SITE_CLASSIFICATION,
        status="Certification Passed",
        task_creator="Fake Creator",
        owner=site_owner,
        variation_button=True,
        variations=(
            VariationSubRow(
                task_no="tsk_300103",
                lodged_by="Fake Admin",
                task_creator="Fake Creator",
            ),
        ),
    )
    tasks = (task, site) if case_a else (task,)
    if not residential:
        tasks = tuple(t for t in tasks if t.name != RESIDENTIAL)
    # The Stage Table read as plain values: the shared model checks them.
    certified = (
        {}
        if certified_by is None
        else {
            "certified_by": tuple(
                {"task_no": task_no, "completed_by": name}
                for task_no, name in certified_by.items()
            )
        }
    )
    return MySysLookup(
        search_rows=(SearchRow(pln=pln, client_ref_no=client_ref, company=company),),
        more_pages=False,
        project_internal_no=client_ref,
        project_tasks=tuple(
            ProjectTask(
                task_no=t.task_no,
                name=t.name,
                status=t.status,
                task_creator=t.task_creator,
            )
            for t in tasks
        ),
        variation_tasks=tasks,
        **certified,
    )


def case_a_note_a(po: str = VARIATION_PO, **kwargs) -> FakeNote:
    """Note A of a case-a job: two Variations, Site Classification &
    Footing Details then Residential Analysis (SPEC.md -> Agent 3)."""
    values: dict = {
        "pdf": variation_pdf(po, site_report=True),
        "lookup": variation_lookup(po.split("/")[0], case_a=True),
    }
    values.update(kwargs)
    return variation_note_a(po, **values)


def case_c_note_a(po: str = VARIATION_PO, **kwargs) -> FakeNote:
    """Note A of a case-c job: one Variation, Site Classification &
    Footing Details (decisions, 9 Dec 2026); the project shows no
    Residential Analysis task unless `lookup` says so."""
    values: dict = {
        "pdf": variation_pdf(po, site_report=True, recertification=False),
        "lookup": variation_lookup(po.split("/")[0], case_a=True, residential=False),
    }
    values.update(kwargs)
    return variation_note_a(po, **values)


def variation_note_a(po: str = VARIATION_PO, **kwargs) -> FakeNote:
    """Note A, the PO, unassigned: a case-b job that PROCEEDs with its Note
    B, unless `kwargs` change it."""
    values: dict = {
        "names": (summit_file(po),),
        "pdf": variation_pdf(po),
        "body": "Fake PO email words",
        "lookup": variation_lookup(po.split("/")[0]),
    }
    values.update(kwargs)
    return FakeNote(po.split("/")[0], assignee=UNASSIGNED, **values)


def variation_note_b(client_ref: str = "123456", **kwargs) -> FakeNote:
    """Note B, the AMENDED REPORT request, unassigned, with one attachment,
    the plan: each of its files is downloaded at the peek and uploaded to
    every Variation (decisions, 18 Dec 2026)."""
    values: dict = {"names": (REQUEST_FILE,), "body": REQUEST_BODY}
    values.update(kwargs)
    return FakeNote(client_ref, assignee=UNASSIGNED, **values)


def variation_rows(
    note_a: str,
    note_b: str,
    *,
    po: str = VARIATION_PO,
    sent: str = "1 Dec 2026 09:00",
    requested: str = "1 Dec 2026 09:10",
    company: str = SUMMIT_COMPANY,
) -> tuple[NotePoolRow, NotePoolRow]:
    """Note A's and Note B's Note Pool rows, both unassigned and unlinked,
    with the list's Source and Date (SPEC.md -> Agent 3, Two Notes per
    job); Note A's title names `company`."""
    ref = po.split("/")[0]
    return (
        NotePoolRow(
            note_id=note_a,
            subject_note=summit_titled(po, company),
            project=UNASSIGNED,
            assignee=UNASSIGNED,
            source=VARIATION_SENDER,
            date=sent,
        ),
        NotePoolRow(
            note_id=note_b,
            subject_note=f"AMENDED REPORT - {ref} - Lot 1 Fake Street Fakeville",
            project=UNASSIGNED,
            assignee=UNASSIGNED,
            source=REQUEST_SENDER,
            date=requested,
        ),
    )


def install(
    monkeypatch: pytest.MonkeyPatch,
    fake: FakeMySys,
    *,
    booker: bool = True,
    summit: bool = False,
    variation: bool = False,
) -> FakeMySys:
    """Patches the driver's MySys steps (`DRIVER_NAMES`) and, with `booker`,
    the booker's (`BOOKER_DRIVER_NAMES`, `BOOKING_NAMES`) with `fake`'s;
    with `summit`, Summit's return too (`SUMMIT_DRIVER_NAMES`); with
    `variation`, Agent 3's too (`VARIATION_DRIVER_NAMES`). Every name
    must exist in its module, so a renamed driver function fails here
    instead of staying silently unpatched."""
    names = DRIVER_NAMES + BOOKER_DRIVER_NAMES if booker else DRIVER_NAMES
    if summit or variation:
        names += SUMMIT_DRIVER_NAMES
    if variation:
        names += VARIATION_DRIVER_NAMES
    for name in names:
        monkeypatch.setattr(run.driver, name, getattr(fake, name))
    if booker:
        for name in BOOKING_NAMES:
            monkeypatch.setattr(booking, name, getattr(fake, name))
    if booker and variation:
        from po_agent.mysys import variation as variation_booker

        for name in VARIATION_NAMES:
            monkeypatch.setattr(variation_booker, name, getattr(fake, name))
    return fake
