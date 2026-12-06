"""`booking.task_documents_shown`: the new task's own Client Documents block
on its detail screen (row 19), read with no click (issue 268; decisions,
6 Dec 2026).

Headless Chromium on a local fake of the task detail screen as the live
read-only look saw it on 4 Dec 2026 (shapes only, values fake): an upload
widget (Download All, Upload, a file input), the heading "Client Documents
(<n>)" over a table whose rows hold a date, a download link with no
accessible name, a link named by the file and a Remove control; then the
Certified Documents and Internal Documents blocks, each with its own table.

True only for heading "Client Documents (1)" with exactly one named link
starting with the PDF's name (or one of `filed_as`); everything else is
False, never "at least one". Nothing is clicked: no guard is passed in.
"""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Page

from po_agent.mysys import booking

# Local fakes: every MySys wait short (tests/fakes/browser.py).
pytestmark = pytest.mark.usefixtures("short_waits")

TASK = "tsk_200002"
FILE = "PO-123456-020-01-READY.pdf"
FILED = "PO_123456_020_01_READY.pdf"
TYPE = "Client Documents"


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(2000)
    yield page
    page.close()


def row(name: str) -> str:
    return (
        "<tr><td><span>drag_indicator</span></td><td>04 Dec 2026 10:34</td>"
        f'<td><a href="#"><i></i></a> <a href="#">{name}</a></td>'
        '<td><span aria-label="close">Remove</span></td></tr>'
    )


def block(heading: str, names: tuple[str, ...]) -> str:
    return (
        "<div><button>Download All</button><span>Drop files here to upload</span>"
        '<span>Upload</span><input type="file"></div>'
        f"<div><h4>{heading}</h4><table><tr><td>Date</td><td>Document</td><td>Remove</td></tr>"
        + "".join(row(name) for name in names)
        + "</table></div>"
    )


def detail(client: str, *, certified: tuple[str, ...] = ()) -> str:
    """The task detail screen with `client` as its Client Documents block."""
    return f"""
<div>
  <h3>TSK_{TASK[4:]} PLN_20001 Fake Builder</h3>
  <div><div><h3>{TASK} [Compaction Test]</h3></div>
    <ul><li><strong>PO Number:</strong> <span>123456/020/01</span></li></ul></div>
  <div><button>Certify Form</button><button>Documents</button></div>
  <div>{client}</div>
  <div>{block(f"Certified Documents ({len(certified)})", certified)}</div>
  <div>{block("Internal Documents (0)", ())}</div>
</div>"""


def shown(page: Page, html: str, file_name: str = FILE, **kwargs) -> bool:
    page.set_content(html)
    window = booking.task_detail_window(page, TASK)
    return booking.task_documents_shown(page, window, file_name, TYPE, **kwargs)


def test_one_row_with_the_pdfs_name_under_heading_1_is_shown(page):
    assert shown(page, detail(block(f"{TYPE} (1)", (FILE,))))


def test_a_name_that_starts_with_the_pdfs_name_is_shown(page):
    assert shown(page, detail(block(f"{TYPE} (1)", (f"{FILE} (1)",))))


def test_the_filed_as_name_is_shown_when_given(page):
    html = detail(block(f"{TYPE} (1)", (FILED,)))

    assert shown(page, html, filed_as=(FILE, FILED))


def test_the_heading_counts_by_its_accessible_name_not_its_shown_case(page):
    # A CSS text-transform changes the heading's rendered text, not its
    # accessible name (PR review U1: not seen live, not ruled out).
    html = detail(block(f"{TYPE} (1)", (FILE,))).replace(
        "<h4>", '<h4 style="text-transform: uppercase">', 1
    )

    assert shown(page, html)


def test_a_certified_document_does_not_count(page):
    html = detail(block(f"{TYPE} (1)", (FILE,)), certified=("other.pdf",))

    assert shown(page, html)


@pytest.mark.parametrize(
    ("heading", "names"),
    [
        (f"{TYPE} (0)", ()),
        (f"{TYPE} (2)", (FILE, FILE)),
        (f"{TYPE} (2)", (FILE, "other.pdf")),
        # The heading says one, the table holds two: never "at least one".
        (f"{TYPE} (1)", (FILE, FILE)),
        # The heading says two, the table holds one.
        (f"{TYPE} (2)", (FILE,)),
        (f"{TYPE} (1)", ("other.pdf",)),
        # The PDF's name inside another name is not "starts with".
        (f"{TYPE} (1)", (f"copy of {FILE}",)),
        (f"{TYPE} (1)", ()),
        (f"{TYPE} (11)", (FILE,)),
    ],
    ids=[
        "none",
        "two",
        "two-one-wrong",
        "heading-1-two-rows",
        "heading-2-one-row",
        "wrong-file",
        "name-inside",
        "heading-1-no-row",
        "heading-11",
    ],
)
def test_anything_but_one_row_with_the_pdfs_name_is_not_shown(page, heading, names):
    assert not shown(page, detail(block(heading, names)))


def test_the_filed_as_name_is_not_shown_without_filed_as(page):
    assert not shown(page, detail(block(f"{TYPE} (1)", (FILED,))))


def test_no_client_documents_block_is_not_shown(page):
    assert not shown(page, detail(""))


def test_two_client_documents_blocks_are_not_shown(page):
    one = block(f"{TYPE} (1)", (FILE,))

    assert not shown(page, detail(f"<div>{one}</div><div>{one}</div>"))


def test_a_closed_page_is_not_shown_and_does_not_raise(page):
    page.set_content(detail(block(f"{TYPE} (1)", (FILE,))))
    window = booking.task_detail_window(page, TASK)
    page.close()

    assert not booking.task_documents_shown(page, window, FILE, TYPE)
