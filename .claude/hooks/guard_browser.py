"""Claude Code PreToolUse hook for the browser tools and WebFetch.

Reads the tool call as JSON on stdin; exit 2 blocks it and stderr says why
(https://code.claude.com/docs/en/hooks, "Exit code output"). Anything that goes
wrong in here also exits 2, so the hook fails closed.

The rules (decisions, 24 Nov 2026, browser tools):

- Any MCP server named like chrome, browser or preview, except the built-in
  pane (`mcp__Claude_Browser__*`), is blocked whole. That is Claude in Chrome
  (Joey's own browser, signed in to live MySys and Outlook; CLAUDE.md Must
  never #2, #3, #4) under any spelling, and any other browser server.
- In the built-in pane only the tools named in PANE_TOOLS pass, so a tool
  added later is blocked until Joey lists it. javascript_tool, form_input and
  read_network_requests are not listed: page scripts, direct field values and
  network bodies are outside the live exception. Clicks and typing pass: the
  hook sees only a ref or a point, so it can't tell a search click from a
  write, and the live read-only look needs them (decisions, 2 Dec 2026); the
  read-only MySys account Joey signs in with is the control there.
- navigate and preview_start take only an http:// or https:// address,
  "back" or "forward": a javascript:, data: or file: URL would run in the
  open page, and a relative or scheme-less one would resolve against an open
  live tab (2 Dec 2026 review).
- No browser tool or WebFetch input may name a MySys host, live or test,
  however it is spelled (percent-encoded, any case, fullwidth or ideographic
  dots and letters, invisible format characters): Joey signs in himself
  (Must never #3), and seam 2 reaches the test site only through Playwright.
  One exception (decisions, 2 Dec 2026, live read-only look): navigate and
  preview_start may open live's start page, the `base_url` of
  config/live.toml character for character, so Claude can reopen it in the
  pane where Joey signed in with the read-only account. Nothing added to it,
  no other MySys page, never the test site, and nowhere else in an input. In
  a browser_batch, only reading follows it (READ_AFTER_LIVE), so Claude reads
  the signed-in name before any click, typing or key.
- `browser_batch` is checked item by item; a batch inside a batch is blocked.

It matches text, so it's a backstop, like guard_bash.py: an IP address for
MySys, for one, isn't caught.
"""

import json
import re
import sys
import tomllib
import unicodedata
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

HOOK = "guard_browser"
PANE_SERVER = "Claude_Browser"
WEBFETCH = "WebFetch"
BATCH = "browser_batch"
# The pane tools Claude may call: looking, reading, clicking and typing.
PANE_TOOLS = frozenset(
    {
        "browser_batch",
        "computer",
        "find",
        "get_page_text",
        "navigate",
        "preview_list",
        "preview_logs",
        "preview_start",
        "preview_stop",
        "read_console_messages",
        "read_page",
        "resize_window",
        "tabs_close",
        "tabs_context",
        "tabs_create",
        "tabs_select",
    }
)
URL_TOOLS = frozenset({"navigate", "preview_start"})
# What may follow opening live's start page in a browser_batch: reading only
# (computer only for these actions); a URL tool only to open it again.
READ_AFTER_LIVE = frozenset({"get_page_text", "read_page", "find", "tabs_context"})
LOOK_ACTIONS = frozenset({"screenshot", "zoom"})
# A MySys host as live's start page has it: one label, not the test site.
LIVE_HOST_SHAPE = re.compile(r"[a-z0-9]+\.mysys\.com\.au")
MCP_NAME = re.compile(r"mcp__(.+?)__(.+)")
BROWSER_SERVER = re.compile(r"chrome|browser|preview", re.IGNORECASE)
MYSYS = re.compile(r"mysys\.com\.au", re.IGNORECASE)
# Dots a browser's host parser reads as "." (after NFKC, which maps U+FF0E).
DOTS = str.maketrans({"。": ".", "｡": "."})
# Live's start page comes from config/live.toml (edits there ask Joey,
# protect_paths.py), so the live host is named in no new file.
LIVE_TOML = Path(__file__).resolve().parents[2] / "config" / "live.toml"


class Blocked(Exception):
    pass


def strings(value: Any) -> Iterator[str]:
    """Every string in a tool input, keys included, at any depth."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(key)
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def plain(text: str) -> str:
    """Percent-decoded until it stops changing (at most 3 rounds), then
    NFKC, look-alike dots made ".", and format characters (soft hyphen,
    zero-width) dropped, as a browser does to a host name."""
    for _ in range(3):
        decoded = unquote(text)
        if decoded == text:
            break
        text = decoded
    text = unicodedata.normalize("NFKC", text).translate(DOTS)
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def check_no_mysys(tool_input: Any) -> None:
    if any(MYSYS.search(plain(text)) for text in strings(tool_input)):
        raise Blocked(
            "a MySys address in a browser tool or WebFetch: only live's start "
            "page, exactly as in config/live.toml, may be opened, and Joey "
            "signs in (Must never #3)"
        )


def live_start() -> str:
    """config/live.toml's base_url, only in the shape live's start page has:
    https, a one-label MySys host (so not the test site, no port, no user
    info), /index.php, no fragment.
    Anything else (a missing file included) raises, so the hook fails closed."""
    url = tomllib.loads(LIVE_TOML.read_text(encoding="utf-8"))["base_url"]
    if not isinstance(url, str):
        raise Blocked("config/live.toml's base_url isn't text")
    parts = urlsplit(url)
    if not (
        parts.scheme == "https"
        and LIVE_HOST_SHAPE.fullmatch(parts.netloc)
        and parts.path == "/index.php"
        and not parts.fragment
    ):
        raise Blocked("config/live.toml's base_url isn't live's start page")
    return url


def opens_live_start(name: str, tool_input: Any) -> bool:
    """A navigate or preview_start to live's start page."""
    if name not in URL_TOOLS or not isinstance(tool_input, dict):
        return False
    url = tool_input.get("url")
    return (
        isinstance(url, str)
        and bool(MYSYS.search(plain(url)))
        and (url == live_start())
    )


def without_live_start(name: str, tool_input: Any) -> Any:
    """The tool input with the url left out when it is live's start page in
    a navigate or preview_start; a batch's items likewise. The rest of the
    input is still checked for MySys."""
    if name in URL_TOOLS and isinstance(tool_input, dict):
        if opens_live_start(name, tool_input):
            return {k: v for k, v in tool_input.items() if k != "url"}
        return tool_input
    if name == BATCH and isinstance(tool_input, dict):
        actions = tool_input.get("actions")
        if isinstance(actions, list):
            items = []
            for item in actions:
                item_name = item.get("name") if isinstance(item, dict) else None
                if isinstance(item_name, str) and item_name.startswith(
                    f"mcp__{PANE_SERVER}__"
                ):
                    item_name = item_name.removeprefix(f"mcp__{PANE_SERVER}__")
                if isinstance(item_name, str) and item_name in URL_TOOLS:
                    item = {
                        **item,
                        "input": without_live_start(item_name, item.get("input")),
                    }
                items.append(item)
            return {**tool_input, "actions": items}
    return tool_input


def check_url(tool_input: Any) -> None:
    """A web address, "back" or "forward"; no url at all is fine too."""
    url = tool_input.get("url") if isinstance(tool_input, dict) else None
    if url is None:
        return
    if not isinstance(url, str):
        raise Blocked("a url that isn't text")
    lower = url.strip().lower()
    if lower in ("back", "forward") or lower.startswith(("http://", "https://")):
        return
    raise Blocked(
        "only http:// and https:// addresses: another scheme runs in the page, "
        "and a relative one resolves against the open tab"
    )


def check_pane(name: str, tool_input: Any, in_batch: bool = False) -> None:
    if name not in PANE_TOOLS:
        raise Blocked(
            f"pane tool {name!r} isn't on guard_browser's list "
            "(scripts, field values and network bodies stay off it)"
        )
    if name in URL_TOOLS:
        check_url(tool_input)
    if name != BATCH:
        return
    if in_batch:
        raise Blocked("a browser_batch inside a browser_batch")
    actions = tool_input.get("actions") if isinstance(tool_input, dict) else None
    if not isinstance(actions, list):
        raise Blocked("a browser_batch without a list of actions")
    live_open = False
    for item in actions:
        item_name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(item_name, str) or not item_name:
            raise Blocked("a browser_batch item without a tool name")
        if item_name.startswith("mcp__"):
            mcp = MCP_NAME.fullmatch(item_name)
            if not mcp or mcp.group(1) != PANE_SERVER:
                raise Blocked("another server's tool inside a browser_batch")
            item_name = mcp.group(2)
        item_input = item.get("input")
        check_pane(item_name, item_input, in_batch=True)
        if opens_live_start(item_name, item_input):
            live_open = True
        elif live_open and not reads_only(item_name, item_input):
            raise Blocked(
                "only reading may follow live's start page in a browser_batch: "
                "Claude checks the signed-in name before any click, typing or key"
            )


def reads_only(name: str, tool_input: Any) -> bool:
    if name in READ_AFTER_LIVE:
        return True
    action = tool_input.get("action") if isinstance(tool_input, dict) else None
    return name == "computer" and action in LOOK_ACTIONS


def decide(payload: Any) -> None:
    """Returns to allow; raises Blocked."""
    if not isinstance(payload, dict):
        raise Blocked("the tool call isn't a JSON object")
    tool = payload.get("tool_name")
    if not isinstance(tool, str) or not tool:
        raise Blocked("no tool name in the tool call")
    tool_input = payload.get("tool_input")
    if tool == WEBFETCH:
        check_no_mysys(tool_input)
        return
    mcp = MCP_NAME.fullmatch(tool)
    if not mcp:
        return
    server, name = mcp.groups()
    if server == PANE_SERVER:
        check_no_mysys(without_live_start(name, tool_input))
        check_pane(name, tool_input)
    elif BROWSER_SERVER.search(server):
        raise Blocked(
            f"browser server {server!r}: Claude in Chrome is Joey's own browser, "
            "signed in to live MySys and Outlook, and only the built-in pane "
            "is allowed (Must never #2, #3, #4)"
        )


def main() -> None:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        decide(json.loads(sys.stdin.buffer.read().decode("utf-8")))
    except Blocked as exc:
        sys.stderr.write(f"{HOOK}: blocked - {exc}. Joey does this by hand.\n")
        sys.exit(2)
    except Exception as exc:  # fail closed
        sys.stderr.write(f"{HOOK}: blocked - hook error ({type(exc).__name__}).\n")
        sys.exit(2)


if __name__ == "__main__":
    main()
