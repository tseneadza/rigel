"""System output volume and mute, through AppleScript.

One executor action, ``system_volume``, with ``op`` one of ``up``, ``down``,
``set`` (with ``level`` 0 to 100), ``mute`` or ``unmute``. Up and down move by
10 points and stay within 0 to 100. Like the app-control primitives, every call
needs an approval card: ``executor.is_whitelisted`` never auto-approves it.
Returns ``(status, detail)`` and never raises.
"""
from __future__ import annotations

from sidecar.handlers import menu_actions

OPS = ("up", "down", "set", "mute", "unmute")
STEP = 10


class VolumeError(ValueError):
    pass


def validate(op: str, level=None) -> tuple[str, int | None]:
    op = str(op or "").strip().lower()
    if op not in OPS:
        raise VolumeError(f"volume op must be one of {', '.join(OPS)}.")
    if op == "set":
        try:
            n = int(level)
        except (TypeError, ValueError):
            raise VolumeError("volume level must be a number from 0 to 100.")
        if not 0 <= n <= 100:
            raise VolumeError("volume level must be from 0 to 100.")
        return op, n
    return op, None


def _run(script: str) -> tuple[str, str]:
    try:
        stdout, stderr, code = menu_actions._run_osascript(script)
    except menu_actions.MenuDiscoveryError as e:
        return ("error", str(e))
    if code != 0:
        return ("error", stderr.strip() or "volume command failed.")
    return ("ok", stdout.strip())


def _current_level() -> int | None:
    status, out = _run("output volume of (get volume settings)")
    if status != "ok":
        return None
    try:
        return int(out)
    except ValueError:
        return None


def run(op: str, level=None) -> tuple[str, str]:
    try:
        op, n = validate(op, level)
    except VolumeError as e:
        return ("error", str(e))
    if op == "mute":
        status, detail = _run("set volume with output muted")
        return (status, "Muted this computer." if status == "ok" else detail)
    if op == "unmute":
        status, detail = _run("set volume without output muted")
        return (status, "Unmuted this computer." if status == "ok" else detail)
    if op == "set":
        target = n
    else:
        current = _current_level()
        if current is None:
            return ("error", "couldn't read the current volume.")
        target = min(100, current + STEP) if op == "up" else max(0, current - STEP)
    status, detail = _run(f"set volume output volume {target}")
    if status != "ok":
        return (status, detail)
    return ("ok", f"Volume set to {target}.")
