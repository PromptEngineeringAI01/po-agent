"""Agent 3's real-PO seam fixture and its report after the run (task 10.8)."""

import pytest
from real_pos import PRIVATE_DIR_ENV, _selected_explicitly
from variation_real_pos import (
    CASES,
    SEAM_REPORT,
    SeamRun,
    evaluate_cases,
    find_variation_dir,
    seam_report_lines,
)


@pytest.fixture(scope="session")
def variation_real_seam(request: pytest.FixtureRequest) -> SeamRun:
    """Every case of private/summit_variation/fixtures/cases.toml decided.
    Without the PDFs: skipped, unless `-m real_data` was selected, where it
    is an error. Without cases.toml: skipped, never passed."""
    folder = find_variation_dir()
    if folder is None:
        message = (
            "private/summit_variation/pdfs/ not found"
            f" (set {PRIVATE_DIR_ENV} or use the laptop)"
        )
        if _selected_explicitly(request.config.option.markexpr or ""):
            raise FileNotFoundError(message)
        pytest.skip(message)
    if not (folder / CASES).is_file():
        pytest.skip("no private/summit_variation/fixtures/cases.toml yet")
    run = evaluate_cases(folder)
    request.config.stash[SEAM_REPORT] = seam_report_lines(run)
    return run


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """Print Agent 3's report once, after the run, without -s."""
    lines = config.stash.get(SEAM_REPORT, None)
    if lines:
        terminalreporter.section("Agent 3 real-PO seam")
        for line in lines:
            terminalreporter.write_line(line)
