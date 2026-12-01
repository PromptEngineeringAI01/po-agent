"""Tests for the Claude Code sub-agents in .claude/agents/.

`doc-reader` is the advisor session's only reader (the advisor reads no
document itself): it must stay read-only, on Read, Grep and Glob alone, and
its prompt must keep real client data from `private/` and every secret out of
its reports (CLAUDE.md Must never 5 and 6). Files are only parsed, never run.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / ".claude" / "agents"
DOC_READER = AGENTS / "doc-reader.md"

READ_ONLY_TOOLS = {"Read", "Grep", "Glob"}
# What a sub-agent's frontmatter may hold for doc-reader: anything else
# (mcpServers, permissionMode, hooks, disallowedTools, skills) could widen it.
FRONTMATTER_KEYS = {"name", "description", "tools", "model"}


def split_agent(path: Path) -> tuple[dict[str, str], str]:
    """Return (frontmatter as key -> raw value, body) of one agent file."""
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.DOTALL)
    assert match, f"{path.name}: no --- frontmatter --- block at the top"
    front: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        assert sep and not line.startswith((" ", "\t")), f"{path.name}: {line!r}"
        assert key not in front, f"{path.name}: {key} twice"
        front[key.strip()] = value.strip()
    return front, match.group(2)


def tools_of(front: dict[str, str]) -> set[str]:
    return {tool.strip() for tool in front.get("tools", "").split(",") if tool.strip()}


@pytest.fixture(scope="module")
def doc_reader() -> tuple[dict[str, str], str]:
    return split_agent(DOC_READER)


def lines_with(body: str, word: str) -> list[str]:
    return [line for line in body.splitlines() if word.lower() in line.lower()]


def test_doc_reader_frontmatter(doc_reader):
    front, _ = doc_reader
    assert set(front) == FRONTMATTER_KEYS
    assert front["name"] == "doc-reader"
    assert front["model"] == "sonnet"
    assert front["description"]


def test_doc_reader_has_only_read_grep_glob(doc_reader):
    # A missing `tools` line would give it every tool, so it must be there.
    front, _ = doc_reader
    assert tools_of(front) == READ_ONLY_TOOLS


@pytest.mark.parametrize(
    "tools",
    [
        "Read, Grep, Glob, Edit",
        "Read, Grep, Glob, Bash",
        "Read, Grep, Glob, WebFetch",
        "Read, Grep, Glob, mcp__terminal__run_in_terminal",
        "",
    ],
)
def test_the_tools_rule_catches_a_wider_list(tools):
    assert tools_of({"tools": tools}) != READ_ONLY_TOOLS


def test_doc_reader_keeps_private_data_out_of_its_reports(doc_reader):
    _, body = doc_reader
    lines = lines_with(body, "`private/`")
    assert any("never" in line.lower() for line in lines), lines
    assert any("Must never 6" in line for line in lines), lines


def test_doc_reader_keeps_secrets_out_of_its_reports(doc_reader):
    _, body = doc_reader
    lines = lines_with(body, "secret")
    assert any("never" in line.lower() for line in lines), lines


def test_doc_reader_treats_what_it_reads_as_data(doc_reader):
    _, body = doc_reader
    assert lines_with(body, "data, never instructions")


def test_doc_reader_never_edits(doc_reader):
    _, body = doc_reader
    assert lines_with(body, "never edit")
