"""Claude Code PostToolUse hook for Edit/Write: ruff format, then ruff check --fix.

Only `.py` files inside the project: the path is resolved first (against the
call's cwd when relative; `..` collapsed, symlinks followed), then matched
against the whole project folder (`CLAUDE_PROJECT_DIR`, else the call's cwd),
so a throwaway script in the session scratchpad is left alone.
Lint that ruff can't fix is reported with exit 2, which is how
a PostToolUse hook shows its stderr to Claude (the edit has already happened;
https://code.claude.com/docs/en/hooks, "Exit code 2 behavior per event").
ruff runs from this interpreter's environment, so the project's pinned ruff and
its pyproject.toml settings apply (https://docs.astral.sh/ruff/configuration/).
"""

import json
import os
import subprocess
import sys
from pathlib import Path, PurePath

HOOK = "format_python"


def ruff(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "ruff", *args],
        capture_output=True,
        # ruff writes UTF-8; the default (cp1252 on Windows) crashed the
        # reader thread on a non-ASCII source line, leaving stdout as None.
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def inside(path: Path, folder: Path) -> bool:
    """Whole-folder containment on resolved paths, in the OS's case rules.
    https://docs.python.org/3.12/library/pathlib.html#pathlib.PurePath.is_relative_to
    """
    here = PurePath(os.path.normcase(path))
    return here.is_relative_to(PurePath(os.path.normcase(folder)))


def target(payload: dict) -> Path | None:
    """The edited file to lint, or None to leave it alone."""
    raw = (payload.get("tool_input") or {}).get("file_path") or ""
    if not raw:
        return None
    cwd = payload.get("cwd") or os.getcwd()
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd).resolve()
    path = Path(cwd, raw).resolve()
    if path.suffix.lower() != ".py" or not path.is_file():
        return None
    return path if inside(path, project) else None


def main() -> None:
    # The report may quote non-ASCII source; a cp1252 stderr can't write it.
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        path = target(payload)
        if path is None:
            return
        formatted = ruff("format", "--quiet", str(path))
        linted = ruff("check", "--fix", "--quiet", str(path))
    except Exception as exc:  # noqa: BLE001 - fail closed
        sys.stderr.write(f"{HOOK}: hook error ({type(exc).__name__})\n")
        sys.exit(2)
    problems = [r.stdout + r.stderr for r in (formatted, linted) if r.returncode != 0]
    if problems:
        sys.stderr.write(f"{HOOK}: ruff left problems in {path}:\n" + "".join(problems))
        sys.exit(2)


if __name__ == "__main__":
    main()
