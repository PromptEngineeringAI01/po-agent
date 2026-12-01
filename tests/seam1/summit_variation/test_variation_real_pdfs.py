"""Agent 3's readers on Joey's 4 sample POs (task 10.4; laptop only).

`-m real_data`: reads private/summit_variation/pdfs/ in the main checkout
(or under SEAM1_PRIVATE_DIR), never in CI. Both readers agree on every
field of every sample, each sample's PO equals its file name's (a reader
cross-check only), and the cases are Joey's: 3 case b, 1 case a (SPEC.md ->
Agent 3 testing and go-live). Only counts are asserted, so a failure shows
no value (and tests/seam1/real_pos.py scrubs real_data failures to the test
name and exception type). Joey's per-PO expectations and the real-PO seam
are task 10.8.
"""

import os
import re
from collections import Counter
from pathlib import Path

import pytest
from real_pos import PRIVATE_DIR_ENV, _main_checkout_private, _selected_explicitly

from po_agent.core.models import Skip
from po_agent.summit_variation import reader_rules as rules

# "<sender prefix>-123456_020_03.pdf" -> 123456/020/03 (the samples' names).
_FILE_PO = re.compile(r"-([0-9]+)_([0-9]+)_([0-9]+)\.pdf", re.IGNORECASE)


@pytest.fixture(scope="module")
def sample_pdfs(request: pytest.FixtureRequest) -> list[Path]:
    """The sample PDFs; skipped when absent, unless `-m real_data` was
    selected, where it is an error (green with nothing run never counts)."""
    env = os.environ.get(PRIVATE_DIR_ENV)
    private = Path(env) if env else _main_checkout_private()
    pdfs = (
        []
        if private is None
        else sorted((private / "summit_variation" / "pdfs").glob("*.pdf"))
    )
    if not pdfs:
        message = f"private/summit_variation/pdfs/ not found (set {PRIVATE_DIR_ENV})"
        if _selected_explicitly(request.config.option.markexpr or ""):
            raise FileNotFoundError(message)
        pytest.skip(message)
    return pdfs


@pytest.mark.real_data
def test_the_samples_read_as_joeys_cases(sample_pdfs: list[Path]) -> None:
    agree: Counter[str] = Counter()
    outcomes: Counter[str] = Counter()
    po_as_file = 0
    for pdf in sample_pdfs:
        texts = rules.read(pdf.read_bytes())
        agree.update(name for name, same in rules.agreement(texts).items() if same)
        result = rules.check_pdf(texts)
        if isinstance(result, Skip):
            outcomes[result.reason.value] += 1
            continue
        outcomes[f"case {result.case.value}"] += 1
        match = _FILE_PO.search(pdf.name)
        po_as_file += match is not None and result.po_number == "/".join(match.groups())
    assert len(sample_pdfs) == 4
    assert agree == {"company": 4, "po number": 4, "case": 4}
    assert outcomes == {"case b": 3, "case a": 1}
    assert po_as_file == 4
