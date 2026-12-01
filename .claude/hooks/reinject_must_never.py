"""Claude Code SessionStart hook ("compact"): re-inject CLAUDE.md "Must never".

A SessionStart hook's plain stdout is added to Claude's context, and the
"compact" matcher fires after every manual and auto compaction
(https://code.claude.com/docs/en/hooks, SessionStart). A summary can drop or
blur the safety rules; this puts them back word for word.

It reads CLAUDE.md from the project this script sits in (two folders up) at
run time and prints its `## Must never` section, the heading through the line
before the next `## ` heading, under one lead-in line. The rules are never
copied in here, so they can't drift. If CLAUDE.md or the heading is missing,
or anything else goes wrong, it prints one line telling Claude to re-read the
section. It always exits 0: it never blocks or fails a session start.
"""

import sys
from pathlib import Path

HEADING = "## Must never"
LEAD = "Context was compacted. These rules from CLAUDE.md still hold:"
FALLBACK = (
    'Context was compacted. Re-read the "## Must never" section of CLAUDE.md '
    "now: its rules still hold."
)
CLAUDE_MD = Path(__file__).resolve().parents[2] / "CLAUDE.md"


def must_never(text: str) -> str | None:
    """The section's lines, trailing blank lines dropped; None if absent."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.rstrip() == HEADING]
    if not starts:
        return None
    start = starts[0]
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
        len(lines),
    )
    section = lines[start:end]
    while section and not section[-1].strip():
        section.pop()
    return "\n".join(section)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdin.buffer.read()  # the SessionStart input; not needed
        section = must_never(CLAUDE_MD.read_text(encoding="utf-8"))
    except Exception:
        section = None
    if section is None:
        print(FALLBACK)
    else:
        print(LEAD + "\n" + section)


if __name__ == "__main__":
    main()
