"""Where the nearest street-level photo is, from the globe's two free sources.

The globe opens a photo only within 50 m of the point it is given, and a
city's center rarely has one that close. So Rigel looks further out first and
hands the globe the photo's own position. Both services are public and need no
key; they get coordinates only.
"""
from __future__ import annotations

import base64
import json
import logging
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

RADIUS_M = 1000             # the most Panoramax searches
KARTAVIEW_RADIUS_M = 500    # KartaView answers 400 above this
TIMEOUT_S = 8.0
MAX_BYTES = 16_000_000
CHECKED = 6                 # KartaView photos tried before giving up on archived ones
GONE = (403, 404, 409, 410, 500)
SOURCES = {"panoramax": "Panoramax", "kartaview": "KartaView"}
_HEADERS = {"User-Agent": "street-level-lookup/1.0", "Accept": "application/json"}


class Unreachable(Exception):
    """No source answered, so whether there are photos isn't known."""


def _json(url: str, params: dict) -> dict:
    request = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}", headers=_HEADERS)
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.loads(response.read(MAX_BYTES))


def _metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    north = (a[0] - b[0]) * 111_320
    east = (a[1] - b[1]) * 111_320 * math.cos(math.radians(a[0]))
    return math.hypot(north, east)


def _panoramax(at: tuple[float, float]) -> list[tuple[float, float]]:
    """The nearest-first search, which leaves out photos looking away from the
    point, then a box search if that finds none."""
    north = RADIUS_M / 111_320
    east = north / max(0.01, math.cos(math.radians(at[0])))
    box = (max(-180, at[1] - east), max(-90, at[0] - north), min(180, at[1] + east), min(90, at[0] + north))
    points: list[tuple[float, float]] = []
    error = None
    for params in ({"place_position": f"{at[1]:.6f},{at[0]:.6f}", "place_distance": f"0-{RADIUS_M}",
                    "place_fov_tolerance": 180, "limit": 10},
                   {"bbox": ",".join(f"{edge:.6f}" for edge in box), "limit": 50}):
        try:
            found = _json("https://api.panoramax.xyz/api/search", params)
        except (OSError, ValueError) as e:
            error = e
            continue
        for feature in found.get("features") or []:
            place = (feature.get("geometry") or {}).get("coordinates")
            if isinstance(place, list) and len(place) >= 2:
                points.append((float(place[1]), float(place[0])))
        if points:
            break
    if error and not points:
        raise error
    return points


def _kartaview_position(record: dict) -> tuple[float, float] | None:
    """The road-matched position when there is one, as the globe uses."""
    for lat, lon in (("matchLat", "matchLng"), ("lat", "lng")):
        try:
            point = (float(record[lat]), float(record[lon]))
        except (KeyError, TypeError, ValueError):
            continue
        if point != (0.0, 0.0):
            return point
    return None


def _showable(record: dict) -> bool | None:
    """Whether the photo's file is still there; None if KartaView didn't say.

    Many photos are archived: listed, but gone. The storage hosts can't be
    reached from outside, only KartaView's own image proxy can, so this asks
    the proxy for a 16-pixel copy.
    """
    storage = str(record.get("storage") or "")
    path = record.get("filepathProc") or str(record.get("filepath") or "").replace("{{sizeprefix}}", "proc")
    if not re.fullmatch(r"storage\d+", storage) or not path:
        return False
    photo = f"https://{storage}.openstreetcam.org/files/photo/{path}"
    name = base64.urlsafe_b64encode(photo.encode()).decode().rstrip("=")
    request = urllib.request.Request(f"https://cdn.kartaview.org/pr:sharp/rs:fit:16:16/{name}",
                                     headers={**_HEADERS, "Accept": "image/*"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S):
            return True
    except urllib.error.HTTPError as e:
        return False if e.code in GONE else None
    except OSError:
        return None


def _kartaview(at: tuple[float, float]) -> list[tuple[float, float]]:
    answer = _json("https://api.kartaview.org/2.0/photo/", {
        "lat": f"{at[0]:.6f}", "lng": f"{at[1]:.6f}", "zoomLevel": 18, "itemsPerPage": 10,
        "radius": KARTAVIEW_RADIUS_M})
    records = (answer.get("result") or {}).get("data")
    located = [(point, record) for record in (records if isinstance(records, list) else [])
               if (point := _kartaview_position(record))]
    located.sort(key=lambda item: _metres(at, item[0]))
    located = located[:CHECKED]
    with ThreadPoolExecutor(max_workers=CHECKED) as pool:
        there = list(pool.map(lambda item: _showable(item[1]), located))
    if None in there and True not in there:
        raise OSError("KartaView didn't say whether its photos are still there")
    return [point for (point, _), ok in zip(located, there) if ok]


def nearest_photo(lat: float, lon: float) -> dict | None:
    """``{provider, lat, lon, metres}`` for the closest photo within a
    kilometre, or None. Raises ``Unreachable`` when nothing was found and a
    source didn't answer."""
    at = (lat, lon)
    looks = {"panoramax": _panoramax, "kartaview": _kartaview}
    best, failed = None, False
    with ThreadPoolExecutor(max_workers=2) as pool:
        waiting = {name: pool.submit(look, at) for name, look in looks.items()}
        for name, answer in waiting.items():
            try:
                points = answer.result()
            except (urllib.error.URLError, OSError, ValueError, AttributeError, TypeError) as e:
                logger.warning("%s didn't answer a photo search: %r", SOURCES[name], e)
                failed = True
                continue
            for point in points:
                metres = _metres(at, point)
                if metres <= RADIUS_M and (best is None or metres < best["metres"]):
                    best = {"provider": name, "lat": point[0], "lon": point[1], "metres": metres}
    if best is None and failed:
        raise Unreachable
    return best
