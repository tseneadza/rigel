"""Rigel's direct line to God's Eye View, with no ToolBox in between.

God's Eye View is a local globe app (``npm run dev`` or the launchd agent
``com.fritz.gods-eye-view``, http://localhost:4173) plus a stateless stdio MCP
bridge (``server/mcp/stdio.js``) that reads from it. This module:

- checks whether the globe app answers (``health``), and
- calls one of the bridge's tools (``call_tool``) by starting the bridge over
  stdio, running one request, and shutting it down again.

A fresh bridge per call is slower than a long-lived session, but it has no
state to go stale when the globe app restarts. That suits a window that is
only opened now and then.

``to_card`` turns a tool result into the one generic card the floating window
shows (decision (a): one card for all tools).
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_API_BASE = "http://localhost:4173"
DEFAULT_BRIDGE_DIR = Path.home() / "fritz" / "gods-eye-view"
CALL_TIMEOUT_S = 30.0
HEALTH_TIMEOUT_S = 3.0
SOURCE_NAME = "God's Eye View"
RESTART_COMMAND = "launchctl kickstart -k gui/$(id -u)/com.fritz.gods-eye-view"


class GodsEyeUnavailable(Exception):
    """The globe app or its bridge could not be reached."""


def api_base() -> str:
    return os.environ.get("GODS_EYE_VIEW_API_BASE", DEFAULT_API_BASE)


def bridge_script() -> Path:
    root = Path(os.environ.get("GODS_EYE_VIEW_DIR", DEFAULT_BRIDGE_DIR))
    return root / "server" / "mcp" / "stdio.js"


def _node() -> str | None:
    # launchd gives a bare PATH, so also try Homebrew's location.
    return shutil.which("node") or ("/opt/homebrew/bin/node" if Path("/opt/homebrew/bin/node").exists() else None)


def health(base: str | None = None) -> tuple[bool, str]:
    """True when the globe app answers HTTP. Returns (ok, detail)."""
    url = (base or api_base()).rstrip("/") + "/"
    try:
        with urllib.request.urlopen(url, timeout=HEALTH_TIMEOUT_S) as resp:
            return resp.status == 200, f"HTTP {resp.status}"
    except (urllib.error.URLError, OSError) as e:
        return False, str(e)


def _result_payload(result: Any) -> dict[str, Any]:
    """Split an MCP CallToolResult into ``{"summary": str, "data": Any}``.

    The bridge answers with a one-line summary, then the JSON body on the
    next line (for example ``0 earthquakes ...\\n{"view": ...}``). A result
    with structuredContent uses that instead.
    """
    structured = getattr(result, "structuredContent", None)
    if structured:
        return {"summary": "", "data": structured}
    texts = [c.text for c in getattr(result, "content", []) if getattr(c, "type", "") == "text"]
    joined = "\n".join(texts).strip()
    head, sep, rest = joined.partition("\n")
    summary = head.strip()
    if sep and rest.lstrip().startswith(("{", "[")):
        try:
            return {"summary": summary, "data": json.loads(rest)}
        except ValueError:
            pass
    try:
        return {"summary": "", "data": json.loads(joined)}
    except ValueError:
        return {"summary": summary, "data": None}


async def _call_once(tool: str, arguments: dict[str, Any], base: str) -> Any:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    node = _node()
    script = bridge_script()
    if node is None:
        raise GodsEyeUnavailable("node was not found on PATH or at /opt/homebrew/bin/node")
    if not script.exists():
        raise GodsEyeUnavailable(f"God's Eye View bridge not found at {script}")

    params = StdioServerParameters(command=node, args=[str(script), "--api-base", base])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool, arguments)
            return result


def call_tool(tool: str, arguments: dict[str, Any] | None = None, base: str | None = None) -> dict[str, Any]:
    """Run one bridge tool. Always returns a dict; never raises for expected failures.

    Shape: ``{"ok": bool, "tool": str, "data": Any, "error": str | None}``.
    When the globe app is down, ``error`` says so and includes the restart command.
    """
    base = base or api_base()
    up, detail = health(base)
    if not up and "timed out" in detail:
        # Something is listening but slow (seen live 2026-12-22: 22 s to answer
        # on a Mac out of memory). A restart is the wrong advice for that.
        return {"ok": False, "tool": tool, "data": None,
                "error": "The globe is running but not answering in time. This Mac may be overloaded; try again shortly."}
    if not up:
        return {
            "ok": False,
            "tool": tool,
            "data": None,
            "error": f"Globe offline ({detail}). Restart: {RESTART_COMMAND}",
        }
    try:
        result = asyncio.run(asyncio.wait_for(_call_once(tool, arguments or {}, base), CALL_TIMEOUT_S))
    except GodsEyeUnavailable as e:
        return {"ok": False, "tool": tool, "data": None, "error": str(e)}
    except Exception as e:  # noqa: BLE001 - surfaced to the window, not swallowed
        return {"ok": False, "tool": tool, "data": None, "error": f"{type(e).__name__}: {e}"}

    payload = _result_payload(result)
    if getattr(result, "isError", False):
        return {"ok": False, "tool": tool, "data": None, "error": payload["summary"] or "tool error"}
    return {"ok": True, "tool": tool, "data": payload["data"], "summary": payload["summary"], "error": None}


def to_card(response: dict[str, Any]) -> dict[str, Any]:
    """The one generic card for every tool (decision (a)).

    Shows the tool's name, a headline count, the source, and when the data
    came back. Truncated results are flagged so the card never looks complete
    when it isn't. Offline and error responses become an error card.
    """
    tool = response.get("tool", "")
    title = tool.replace("_", " ").capitalize()

    if not response.get("ok"):
        return {
            "status": "offline" if "Globe offline" in (response.get("error") or "") else "error",
            "title": title,
            "headline": None,
            "detail": response.get("error"),
            "source": SOURCE_NAME,
            "time": None,
        }

    summary = (response.get("summary") or "").strip()
    data = response.get("data")
    if not isinstance(data, dict) or "rows" not in data:
        # No structured rows: show the bridge's own summary line, cut to fit.
        return {"status": "complete", "title": title,
                "headline": (summary[:80] or "Done"), "detail": None,
                "source": SOURCE_NAME, "time": None}

    rows = data.get("rows") or []
    total = data.get("total", len(rows))
    returned = data.get("returned", len(rows))
    truncated = bool(data.get("truncated")) or (isinstance(total, int) and returned < total)

    # Headline is the count when the tool reports one; otherwise the row count.
    headline = f"{returned} of {total}" if truncated else str(total)
    first = rows[0] if rows and isinstance(rows[0], dict) else {}
    detail = first.get("place") or first.get("name") or first.get("title")
    time = first.get("time")

    return {
        "status": "truncated" if truncated else "complete",
        "title": title,
        "headline": headline,
        "detail": detail,
        "source": SOURCE_NAME,
        "time": time,
    }
