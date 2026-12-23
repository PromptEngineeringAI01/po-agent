"""`booking.task_documents_shown`: the new task's own Client Documents block
on its detail screen (row 19), read with no click: W2's only check of the
PDF (Joey, 23 Dec 2026; before that its fallback, issue 268).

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


# Live's layout (issue 298: the page Joey saved on 9 Dec 2026, a Variation's
# detail; a task's detail uses the same documents template, row 19): the
# Client, Certified and Internal Documents blocks are siblings in one
# container, each a heading bar (upload widget, then the heading) followed
# by its own table. A row's download link has an href and no text; the
# file's own <a> has no href, so it has no link role. A Certified library
# document shows its name as text and a Preview <a>.


def live_row(name: str) -> str:
    return (
        '<tr><td><div><label title="Hold and drag to re-sort"><i>drag_indicator</i>'
        "</label><span>04 Dec 2026 10:34</span></div></td>"
        f'<td><a download="" href="#"><i></i>&nbsp;&nbsp;</a> <a>{name}</a></td>'
        '<td title="Remove"><label>close</label></td></tr>'
    )


def live_library_row(name: str) -> str:
    return (
        "<tr><td><span>14 Aug 2026 09:57</span></td>"
        f'<td><a download="" href="#"><i></i>&nbsp;&nbsp;</a> <span>{name}</span></td>'
        "<td>Library Document</td><td>---</td><td><a>Preview</a></td><td>---</td>"
        '<td title="Remove"><label>close</label></td></tr>'
    )


def live_block(heading: str, rows: list[str]) -> str:
    return (
        '<div class="heading-container"><div><button>Download All</button>'
        "<div><span>Drop files here to upload</span>"
        '<div>Upload<input type="file"></div><ul></ul></div></div>'
        f"<div><span><i></i></span><h3>{heading}</h3></div></div>"
        "<table><thead><tr><th>Date</th><th>Document</th><th>Remove</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def live_detail(
    client: tuple[str, ...],
    *,
    certified: tuple[str, ...] = (),
    library: tuple[str, ...] = ("Fake Library Detail",),
    heading: str | None = None,
) -> str:
    """The task detail screen with live's documents container."""
    blocks = (
        live_block(heading or f"{TYPE} ({len(client)})", [live_row(n) for n in client])
        + live_block(
            f"Certified Documents ({len(certified) + len(library)})",
            [live_row(n) for n in certified] + [live_library_row(n) for n in library],
        )
        + live_block("Internal Documents (0)", [])
    )
    return f"""
<div>
  <h3>TSK_{TASK[4:]} PLN_20001 Fake Builder</h3>
  <div><div><h3>{TASK} [Compaction Test]</h3></div>
    <ul><li><strong>PO Number:</strong> <span>123456/020/01</span></li></ul></div>
  <div><button>Certify Form</button><button>Documents</button></div>
  <div><div>{blocks}</div></div>
</div>"""


def test_live_s_block_with_the_pdf_once_is_shown(page):
    assert shown(page, live_detail((FILE,)))


def test_live_s_block_with_the_filed_as_name_is_shown(page):
    assert shown(page, live_detail((FILED,)), filed_as=(FILE, FILED))


@pytest.mark.parametrize(
    ("client", "certified", "heading"),
    [
        ((), (FILE,), None),
        ((FILE, FILE), (), None),
        (("other.pdf",), (), None),
        ((FILE, "other.pdf"), (), f"{TYPE} (1)"),
        ((), (), f"{TYPE} (1)"),
    ],
    ids=[
        "only-certified",
        "two",
        "wrong-file",
        "heading-1-two-rows",
        "heading-1-no-row",
    ],
)
def test_live_s_block_without_the_pdf_once_is_not_shown(
    page, client, certified, heading
):
    assert not shown(page, live_detail(client, certified=certified, heading=heading))


def test_live_s_next_block_table_is_never_read_as_client_documents(page):
    # Heading "Client Documents (1)" with no table of its own: the first
    # table after it is Certified Documents', holding the PDF. Its nearest
    # heading is not Client Documents', so it is not read (PR 299 review).
    html = live_detail((), certified=(FILE,), heading=f"{TYPE} (1)")
    first_table = html.index("<table>")
    html = html[:first_table] + html[html.index("</table>") + len("</table>") :]

    assert not shown(page, html)
