"""Rigel's direct line to God's Eye View, with no ToolBox in between.

God's Eye View is a local globe app (``npm run dev`` or the launchd agent
``com.fritz.gods-eye-view``, http://localhost:4173) plus a stateless stdio MCP
bridge (``server/mcp/stdio.js``) that reads from it. This module:

- checks whether the globe app answers (``health``),
- reads the bridge's own tool list (``catalog``), so Rigel offers every tool
  the installed globe has rather than a hand-picked few,
- calls one of those tools (``call_tool``) by starting the bridge over stdio,
  running one request, and shutting it down again, and
- keeps the last result that has places in it (``remember``), so "show those
  on the globe" (``show_last``) can act on it.

A fresh bridge per call is slower than a long-lived session, but it has no
state to go stale when the globe app restarts. That suits a window that is
only opened now and then.

``to_card`` turns a tool result into the one generic card shown under Rigel's
reply and in the God's Eye View view (decision (a): one card for all tools).

Only tools the bridge marks read-only are ever called: these calls bypass
ToolBox, so nothing would ask Tony first.
"""
from __future__ import annotations

import asyncio
import difflib
import json
import logging
import math
import os
import re
import shutil
import threading
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from sidecar import capitals

logger = logging.getLogger(__name__)

DEFAULT_API_BASE = "http://localhost:4173"
DEFAULT_BRIDGE_DIR = Path.home() / "fritz" / "gods-eye-view"
CALL_TIMEOUT_S = 30.0
HEALTH_TIMEOUT_S = 3.0
SOURCE_NAME = "God's Eye View"
RESTART_COMMAND = "launchctl kickstart -k gui/$(id -u)/com.fritz.gods-eye-view"
SHOW_TOOL = "show_in_gods_eye_view"
# A place name means its boundary to the globe, which is too small for "near".
# Atlanta's city limits leave out its airport, so "flying over Atlanta" found
# nothing; Tokyo comes back as a point, so a 4.8 quake 40 km away was missed
# (both seen live, 2026-12-24). These look at least this far out, in km.
MIN_RADIUS_KM = {"aircraft_in_area": 80, "vessels_in_area": 80, "get_active_fires": 80, "get_fire_perimeters": 80,
                 "get_earthquakes": 300, "get_cyclones": 1000}
POINT_RADIUS_KM, AROUND_POINT_KM = 2, 15   # any other lookup around a place that is only a point
GROUND_PER_ALTITUDE = 0.55  # the globe's camera height for an area: radius / 0.55 (its src/tools/views.js)
SURE_SPELLING = 0.8         # how alike a name and a capital must be to correct it before looking it up
MAX_CARD_ROWS = 25          # the bridge's own default row limit
MAX_REMEMBERED_ROWS = 200   # the bridge's own maximum
MAX_FEED_LOOKUPS = 10       # aircraft looked up one by one when they left the area
MAX_IMAGE_CHARS = 4_000_000  # base64; a card shows at most one image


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


def _attr(result: Any, snake: str, camel: str) -> Any:
    """The MCP library renamed its result fields from camelCase to snake_case
    in 2.x; reading only the old name made every bridge error look like a
    success."""
    value = getattr(result, snake, None)
    return value if value is not None else getattr(result, camel, None)


def _result_payload(result: Any) -> dict[str, Any]:
    """Split an MCP CallToolResult into ``{"summary": str, "data": Any}``,
    plus ``"image"`` (a data: URL) when the tool answered with a picture.

    The bridge answers with a one-line summary, then the JSON body on the
    next line (for example ``0 earthquakes ...\\n{"view": ...}``), and the same
    body as structured content, which wins when present.
    """
    content = getattr(result, "content", None) or []
    texts = [c.text for c in content if getattr(c, "type", "") == "text"]
    joined = "\n".join(texts).strip()
    head, sep, rest = joined.partition("\n")
    summary, data = head.strip(), None
    if sep and rest.lstrip().startswith(("{", "[")):
        try:
            data = json.loads(rest)
        except ValueError:
            pass
    elif summary.startswith(("{", "[")):
        try:
            summary, data = "", json.loads(joined)
        except ValueError:
            pass
    structured = _attr(result, "structured_content", "structuredContent")
    payload: dict[str, Any] = {"summary": summary, "data": structured or data}
    for c in content:
        if getattr(c, "type", "") != "image":
            continue
        mime = str(_attr(c, "mime_type", "mimeType") or "")
        body = getattr(c, "data", "") or ""
        if mime in ("image/png", "image/jpeg", "image/webp", "image/gif") and len(body) <= MAX_IMAGE_CHARS:
            payload["image"] = f"data:{mime};base64,{body}"
            break
    return payload


async def _with_bridge(base: str, use) -> Any:
    """Start the bridge, run ``await use(session)``, and shut it down."""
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
            return await use(session)


async def _call_once(tool: str, arguments: dict[str, Any], base: str) -> Any:
    return await _with_bridge(base, lambda session: session.call_tool(tool, arguments))


# ── the bridge's own tool list ─────────────────────────────────────────────

_CATALOG: tuple[Any, dict[str, dict]] | None = None   # (version key, {name: tool})
_CATALOG_LOCK = threading.Lock()


def _catalog_key() -> Any:
    """Changes when the globe is updated, so a new version's tools show up
    without restarting Rigel."""
    script = bridge_script()
    try:
        return tuple(p.stat().st_mtime_ns for p in (script, script.parents[2] / "package.json"))
    except OSError:
        return None


def catalog() -> dict[str, dict]:
    """``{name: {description, input_schema}}`` for every tool the installed
    bridge offers to a model. The bridge lists its tools even while the globe
    app is down. Empty when the bridge can't be started.

    Left out: tools only the globe's own panel may call, and any tool not
    marked read-only (there is no approval step on this path)."""
    global _CATALOG
    key = _catalog_key()
    if key is None:
        return {}
    with _CATALOG_LOCK:
        if _CATALOG is not None and _CATALOG[0] == key:
            return _CATALOG[1]
        try:
            listed = asyncio.run(asyncio.wait_for(
                _with_bridge(api_base(), lambda session: session.list_tools()), CALL_TIMEOUT_S))
        except Exception as e:  # noqa: BLE001 - no list means no tools this turn; tried again next time
            logger.warning("Couldn't list God's Eye View's tools: %r", e)
            return {}
        tools = {t.name: {"description": t.description or "",
                          "input_schema": _attr(t, "input_schema", "inputSchema") or {}}
                 for t in listed.tools if _offered(t)}
        _CATALOG = (key, tools)
        return tools


def _offered(tool: Any) -> bool:
    read_only = _attr(getattr(tool, "annotations", None), "read_only_hint", "readOnlyHint")
    visibility = ((getattr(tool, "meta", None) or {}).get("ui") or {}).get("visibility")
    return read_only is True and (visibility is None or "model" in visibility)


def warm() -> None:
    """Read the tool list in the background, so the first chat doesn't wait."""
    threading.Thread(target=catalog, name="rigel-gods-eye", daemon=True).start()


def _miles(km: float) -> int:
    miles = km / 1.609
    return int(round(miles, -1)) if miles >= 20 else round(miles)


def _wider_area(tool: str, arguments: dict[str, Any], data: Any) -> dict[str, Any] | None:
    """The area to search again when a lookup by place name covered too little
    (see ``MIN_RADIUS_KM``). None when the first answer already covers enough."""
    area = arguments.get("area")
    if tool == SHOW_TOOL or not isinstance(area, dict) or not area.get("place"):
        return None
    view = data.get("view") if isinstance(data, dict) else None
    camera = view.get("camera") if isinstance(view, dict) else None
    center = _point(camera)
    altitude = _number(camera, ("altitude_m",), math.inf) if center else None
    if altitude is None:
        return None
    covered = altitude * GROUND_PER_ALTITUDE / 1000
    wanted = MIN_RADIUS_KM.get(tool, AROUND_POINT_KM if covered < POINT_RADIUS_KM else 0)
    return {"lat": center[0], "lon": center[1], "radius_km": wanted} if covered < wanted else None


def _named_place(arguments: dict[str, Any]) -> tuple[str, str] | None:
    """``(argument, place name)`` when a lookup goes by a place's name."""
    for key in ("area", "location"):
        where = arguments.get(key)
        if isinstance(where, dict) and isinstance(where.get("place"), str):
            return key, where["place"]
    return None


def _spelled(arguments: dict[str, Any]) -> dict[str, Any]:
    """"Accra Gana" as "Accra, Ghana". The globe's place search always finds
    something: for that it answered with a street in Italy (live, 2026-12-25)."""
    named = _named_place(arguments)
    capital = capitals.sounds_like(named[1], SURE_SPELLING) if named else None
    return {**arguments, named[0]: {**arguments[named[0]], "place": capital}} if capital else arguments


# "0 aircraft in Accra, Greater Accra Region, Ghana; most by ..." names what the place search found.
_FOUND_PLACE = re.compile(r"(?:^Open|\b(?:in|at|of|over|near|around))\s+(?P<place>(?:(?!\sin\s)[^;:(),])+,[^;:()]*)")
_ACCEPTED: set[str] = set()   # places Tony said yes to when Rigel wasn't sure


def accept_place(name: str) -> None:
    _ACCEPTED.add(name.strip().lower())


def _name_words(name: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", name.lower().replace("'", "").replace("\u2019", ""))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return [w for w in re.findall(r"[a-z]+", plain) if len(w) > 2 and w not in ("the", "and", "city")]


def _fits(name: str, found: str) -> bool:
    """Whether the place found could be the one named. Any one word in common is
    enough. Names come back in the local language ("Roma, Lazio, Italia"), so
    close spellings count, and a name in another script can't be judged."""
    words, found_words = _name_words(name), _name_words(found)
    foreign = sum(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in found)
    if len(name.strip()) <= 3 or not words or not found_words or foreign * 2 > sum(map(str.isalpha, found)):
        return True
    return any(difflib.SequenceMatcher(None, w, f).ratio() >= 0.65 or (min(len(w), len(f)) >= 4 and (w.startswith(f) or f.startswith(w)))
               for w in words for f in found_words)


def _another_place(arguments: dict[str, Any], summary: str) -> str | None:
    """The place the globe looked at, when it doesn't fit the one asked for.
    None when it fits, or when the answer doesn't say."""
    named = _named_place(arguments)
    if not named or named[1].strip().lower() in _ACCEPTED or capitals.known(named[1]):
        return None
    m = _FOUND_PLACE.search(summary.split(" in God's Eye View")[0])
    if not m or _fits(named[1], m.group("place")):
        return None
    return ", ".join(part.strip() for part in m.group("place").split(",")[:3]).rstrip(". ")


def call_tool(tool: str, arguments: dict[str, Any] | None = None, base: str | None = None) -> dict[str, Any]:
    """Run one bridge tool (see ``_call_bridge``). Things asked for by
    the name of a small place are looked for around it, not only inside its
    boundary; the summary then says how far out. ``unsure_place`` is set, to
    what the globe found, when that doesn't fit the name."""
    global _VIEW
    arguments = _spelled(arguments or {})
    response = _call_bridge(tool, arguments, base)
    if response["ok"] and (found := _another_place(arguments, response.get("summary") or "")):
        return {**response, "unsure_place": found}
    if tool == SHOW_TOOL and response["ok"] and isinstance(response["data"], dict):
        _VIEW = response["data"].get("view") or _VIEW
    area = _wider_area(tool, arguments, response["data"]) if response["ok"] else None
    if area is None:
        return response
    wider = _call_bridge(tool, {**arguments, "area": area}, base)
    if not wider["ok"]:
        return response
    miles = _miles(area["radius_km"])
    around = f"Searched within {area['radius_km']} km ({miles} miles) of {arguments['area']['place']}."
    return {**wider, "within_miles": miles, "summary": f"{around} {wider.get('summary') or ''}".strip()}


def _call_bridge(tool: str, arguments: dict[str, Any], base: str | None = None) -> dict[str, Any]:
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
        result = asyncio.run(asyncio.wait_for(_call_once(tool, arguments, base), CALL_TIMEOUT_S))
    except GodsEyeUnavailable as e:
        return {"ok": False, "tool": tool, "data": None, "error": str(e)}
    except Exception as e:  # noqa: BLE001 - surfaced to the window, not swallowed
        return {"ok": False, "tool": tool, "data": None, "error": f"{type(e).__name__}: {e}"}

    payload = _result_payload(result)
    if _attr(result, "is_error", "isError"):
        return {"ok": False, "tool": tool, "data": None, "error": payload["summary"] or "tool error"}
    return {"ok": True, "tool": tool, "data": payload["data"], "summary": payload["summary"], "error": None,
            "image": payload.get("image")}


# ── the last result with places in it ("show those") ──────────────────────

_LAST: dict[str, Any] | None = None
_REQUEST: tuple[str, str, bool] | None = None   # the last request about a place: its words, the place, globe named
_VIEW: dict[str, Any] | None = None   # the view last put on the globe
_TOPIC = 0                            # turns for which "those" can still mean the globe


def current_view() -> dict[str, Any] | None:
    """Where Rigel last put the globe, with its layers. It doesn't know about
    changes made by hand in the globe's window."""
    return _VIEW


_LAT_KEYS, _LON_KEYS = ("lat", "latitude"), ("lon", "lng", "longitude")


def _number(row: dict, keys: tuple[str, ...], limit: float) -> float | None:
    for key in keys:
        value = row.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= limit:
            return float(value)
    return None


def _point(row: Any) -> tuple[float, float] | None:
    if not isinstance(row, dict):
        return None
    lat, lon = _number(row, _LAT_KEYS, 90), _number(row, _LON_KEYS, 180)
    return None if lat is None or lon is None else (lat, lon)


def located_rows(data: Any) -> list[dict]:
    """The longest list of things with coordinates anywhere in a tool's JSON,
    whichever tool or server it came from."""
    best: list[dict] = []
    if isinstance(data, list):
        best = [row for row in data if _point(row)]
    children = data.values() if isinstance(data, dict) else data if isinstance(data, list) else ()
    for child in children:
        if isinstance(child, (dict, list)):
            found = located_rows(child)
            if len(found) > len(best):
                best = found
    return best


def remember(source: str, data: Any, summary: str = "") -> None:
    """Keep a result for a follow-up, if it has places in it. A globe search
    that found nothing is kept too: "those" must not mean the search before it."""
    global _LAST
    rows = located_rows({k: v for k, v in data.items() if k != "view"} if isinstance(data, dict) else data)
    rows = rows[:MAX_REMEMBERED_ROWS]
    view = data.get("view") if isinstance(data, dict) and isinstance(data.get("view"), dict) else None
    found_nothing = isinstance(data, dict) and any(data.get(k) == [] for k in ("rows", "storms"))
    if view and not rows and not found_nothing:
        # Satellites overhead, traffic: no coordinates per row, but a view to open.
        listed = data.get("rows")
        rows = [r for r in listed if isinstance(r, dict)] if isinstance(listed, list) else []
    if rows or (view and not found_nothing):
        info = {k: data[k] for k in ("total", "returned", "truncated", "breakdown", "source", "observed_at")
                if isinstance(data, dict) and k in data}
        _LAST = {"source": source, "summary": summary, "rows": rows, "view": view, "info": info}
    elif found_nothing:
        _LAST = {"source": source, "summary": summary, "rows": [], "view": None, "info": {}}


def last() -> dict[str, Any] | None:
    """The last result with places in it, unless a later search found nothing."""
    return _LAST if _LAST and _LAST["rows"] else None


def last_is_empty() -> bool:
    """Whether the last search found nothing."""
    return _LAST is not None and not _LAST["rows"]


def has_position(row: dict[str, Any]) -> bool:
    return _point(row) is not None


def last_request() -> tuple[str, str, bool] | None:
    """The last request that named a place, for "try again, <another place>"."""
    return _REQUEST


def remember_request(text: str, place: str, globe: bool) -> None:
    global _REQUEST
    _REQUEST = (text, place, globe)


def in_conversation() -> bool:
    """Whether the globe is what Rigel and Tony were just talking about."""
    return _TOPIC > 0


def set_topic(globe: bool | None) -> None:
    """True after a globe turn, False after one about something else, None
    after one that did nothing: a request Rigel missed doesn't end the subject."""
    global _TOPIC
    _TOPIC = 2 if globe else 0 if globe is False else max(0, _TOPIC - 1)


def forget() -> None:
    """A new chat starts with nothing for "those" to mean."""
    global _LAST, _REQUEST
    _LAST = _REQUEST = None
    set_topic(False)


def _is_aircraft(result: dict[str, Any]) -> bool:
    # Ships have call signs too; an MMSI says it's a ship.
    return any((r.get("callsign") or r.get("icao24")) and not r.get("mmsi") for r in result["rows"])


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (la1, lo1), (la2, lo2) = [(math.radians(x), math.radians(y)) for x, y in (a, b)]
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(min(1.0, math.sqrt(h)))


def _area_around(rows: list[dict]) -> dict[str, float] | None:
    """A circle holding every row, or None when they're too far apart for one."""
    points = [p for p in map(_point, rows) if p]
    lat = sum(p[0] for p in points) / len(points)
    lon = math.degrees(math.atan2(sum(math.sin(math.radians(p[1])) for p in points),
                                  sum(math.cos(math.radians(p[1])) for p in points)))
    radius = max(_km((lat, lon), p) for p in points) * 1.1
    if radius > 2000:   # the bridge's own limit
        return None
    return {"lat": round(lat, 4), "lon": round(lon, 4), "radius_km": round(max(radius, 10), 1)}


def view_for(result: dict[str, Any]) -> dict[str, Any]:
    """Arguments for ``show_in_gods_eye_view`` that frame a remembered result.
    Markers would be added here, as ``annotations`` (at most 24), if Tony
    picks them: one per row, from ``_point(row)``."""
    if result["view"]:
        return {"view": result["view"]}
    area = _area_around(result["rows"])
    args: dict[str, Any] = {"area": area} if area else {
        "camera": {"lat": 20, "lon": 0, "altitude_m": 15_000_000}}
    if _is_aircraft(result):
        args["layers"] = ["flights"]
    return args


def _names(row: dict) -> set[str]:
    """Every way a feed may identify one aircraft."""
    return {str(row[k]).strip().lower() for k in ("id", "icao24", "callsign") if row.get(k)}


def split_by_feed(result: dict[str, Any]) -> tuple[list[dict], list[dict], list[dict]] | None:
    """Which of these aircraft the globe's live feed has now: ``(present,
    missing, unchecked)``. None when the feed couldn't be read."""
    rows = result["rows"]
    area = _area_around(rows)
    seen: set[str] = set()
    if area:
        # Wider than the result, since aircraft keep moving.
        area["radius_km"] = min(area["radius_km"] + 50, 2000)
        now = call_tool("aircraft_in_area", {"area": area, "limit": 200})
        if not now["ok"]:
            return None
        for row in (now["data"] or {}).get("rows") or []:
            seen |= _names(row)
    present = [r for r in rows if _names(r) & seen]
    rest = [r for r in rows if not _names(r) & seen]
    missing, unchecked = [], rest[MAX_FEED_LOOKUPS:]
    for row in rest[:MAX_FEED_LOOKUPS]:
        address = row.get("icao24") or row.get("id")
        key = {"icao24": str(address)} if address else {"callsign": str(row.get("callsign") or "")}
        found = call_tool("find_aircraft", key)
        if not found["ok"]:
            unchecked.append(row)
        elif (found["data"] or {}).get("rows"):
            present.append(row)
        else:
            missing.append(row)
    return present, missing, unchecked


def show_last() -> dict[str, Any]:
    """Put the last located result on the globe and list it on a card.

    Returns ``{ok, text, url, card}``. With nothing to show, ``ok`` is False,
    ``card`` is None and ``text`` says why.
    The globe is framed on the result with its layer on; nothing is marked."""
    result = _LAST
    if result is None:
        return {"ok": False, "url": None, "card": None,
                "text": "I don't have any results to show on the globe yet. Ask me to look something up "
                        "first, like what's flying over Atlanta."}
    if not result["rows"] and not result["view"]:
        return {"ok": False, "url": None, "card": None,
                "text": "My last search found nothing, so there's nothing to show on the globe. "
                        f"{result['summary']}".strip()}
    shown = call_tool(SHOW_TOOL, view_for(result))
    if not shown["ok"]:
        card = to_card(shown)
        return {"ok": False, "url": None, "card": card,
                "text": f"I couldn't show that on the globe, but I still have the results. {shown['error']}"}
    if not result["rows"]:
        return {"ok": True, "url": (shown["data"] or {}).get("url"), "card": None, "text": "It's on the globe."}
    rows, missing, note = result["rows"], [], ""
    if _is_aircraft(result):
        split = split_by_feed(result)
        if split is None:
            note = " I couldn't check which of them are still in the live feed."
        else:
            present, missing, unchecked = split
            rows = present + unchecked
            if missing:
                names = ", ".join(row_label(r) for r in missing[:5])
                more = f" and {len(missing) - 5} more" if len(missing) > 5 else ""
                note = f" No longer in the globe's live feed: {names}{more}."
            if unchecked:
                note += f" I didn't get to check {len(unchecked)} of them."
    count = len(result["rows"])
    total = result["info"].get("total")
    of = f" of {total}" if isinstance(total, int) and total > count else ""
    noun = "aircraft" if _is_aircraft(result) else "result" if count == 1 else "results"
    card = to_card({"ok": True, "tool": result["source"], "summary": result["summary"],
                    "data": {**result["info"], "rows": rows, "total": total if of else len(rows),
                             "returned": len(rows)}})
    card["title"] = "On the globe"
    card["missing"] = [row_label(r) for r in missing]
    if missing:
        card["groups"] = []   # the search's counts include aircraft that have gone
    listed = min(len(rows), MAX_CARD_ROWS)
    listing = f"I listed {listed}{of or (f' of {count}' if listed < count else '')} {noun} beside it."
    return {"ok": True, "url": (shown["data"] or {}).get("url"), "card": card,
            "text": f"The globe is open on that area. {listing}{note}"}


_GLOBE_NAME = re.compile(r"^(?:the\s+)?god['\u2019]?s[\s-]*eye(?:[\s-]*view)?(?:\s+(?:globe|app|window))?(?:\.app)?$", re.I)


def as_globe_command(command: dict[str, Any]) -> dict[str, Any]:
    """A model may ask to open God's Eye View as if it were a Mac app. It isn't
    one: it's the globe window, which needs no approval."""
    target = str((command.get("args") or {}).get("target") or "").strip()
    if command.get("action") == "open_app" and _GLOBE_NAME.match(target):
        return open_command()
    return command


def open_command(url: str | None = None) -> dict[str, Any]:
    """The command that makes the desktop open the globe window, on ``url``
    when it is the globe's own address (never anywhere else)."""
    own = isinstance(url, str) and url.startswith(api_base().rstrip("/") + "/")
    if not own:
        return {"action": "open_globe", "args": {}}
    # An open window is given the view itself: a link can't enter the cockpit,
    # and following one while in it doesn't move the globe.
    view = current_view()
    return {"action": "open_globe", "args": {"url": url, **({"view": view} if view else {})}}


# ── cards ──────────────────────────────────────────────────────────────────

def row_label(row: dict) -> str:
    name = next((str(row[k]).strip() for k in
                 ("callsign", "name", "title", "place", "label", "mission", "city", "id") if row.get(k)), "Unnamed")
    magnitude = row.get("magnitude")
    return f"M{magnitude} {name}" if isinstance(magnitude, (int, float)) else name


def _row_note(row: dict) -> str:
    parts = []
    if row.get("on_ground") is True:
        parts.append("on the ground")
    elif isinstance(row.get("altitude_m"), (int, float)):
        parts.append(f"{round(row['altitude_m'] * 3.28084):,} ft")
    if isinstance(row.get("distance_km"), (int, float)):
        parts.append(f"{row['distance_km'] * 0.621371:.0f} mi away")
    return " · ".join(parts)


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
            "rows": [], "groups": [], "missing": [], "image": None,
        }

    image = response.get("image")
    summary = (response.get("summary") or "").strip()
    data = response.get("data")
    if not isinstance(data, dict) or "rows" not in data:
        # No structured rows: show the bridge's own summary line, cut to fit.
        return {"status": "complete", "title": title,
                "headline": (summary[:80] or "Done"), "detail": None,
                "source": SOURCE_NAME, "time": None,
                "rows": [], "groups": [], "missing": [], "image": image}

    rows = data.get("rows") or []
    total = data.get("total", len(rows))
    returned = data.get("returned", len(rows))
    truncated = bool(data.get("truncated")) or (isinstance(total, int) and returned < total)

    # Headline is the count when the tool reports one; otherwise the row count.
    headline = f"{returned} of {total}" if truncated else str(total)
    first = rows[0] if rows and isinstance(rows[0], dict) else {}
    detail = first.get("place") or first.get("name") or first.get("title")
    time = data.get("observed_at") or first.get("time")
    feed = data.get("source")
    groups = (data.get("breakdown") or {}).get("groups") or []

    return {
        "status": "truncated" if truncated else "complete",
        "title": title,
        "headline": headline,
        "detail": detail,
        "source": f"{feed}, {SOURCE_NAME}" if isinstance(feed, str) and feed else SOURCE_NAME,
        "time": time,
        "rows": [{"label": row_label(x), "note": _row_note(x)} for x in rows[:MAX_CARD_ROWS] if isinstance(x, dict)],
        "groups": [f"{g.get('value')} {g.get('count')}" for g in groups if isinstance(g, dict)],
        "missing": [],
        "image": image,
    }
