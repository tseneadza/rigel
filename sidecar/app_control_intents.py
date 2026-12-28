"""Typing, shortcuts, button clicks and scrolling recognized in code.

``commands_for(text)`` matches a whole request against a small grammar and
returns executor commands (``type_text``, ``press_keys``, ``click_button``,
``scroll``). Like ``globe_intents``, a wrong match is worse than none: anything
not recognized returns None and goes on to the model. Every command returned
still needs approval; nothing here runs anything.

Target app: the one named after "in"/"into" ("type hello in TextEdit"), or the
app in front when none is named.
"""
from __future__ import annotations

import re

from sidecar.handlers import menu_actions

_POLITE = re.compile(r"^(?:(?:hey|hi|ok|okay)[,\s]+|rigel[,\s]+|(?:please|now)[,\s]+|can\s+you\s+(?:please\s+)?)", re.I)
_APP = r"(?:\s+(?:in|into|inside)\s+(?P<app>[A-Za-z][\w .&+-]{0,60}?))?"
_KEY_WORDS = r"(?:command|cmd|shift|option|alt|control|ctrl|return|enter|tab|space|delete|escape|esc|up|down|left|right|[a-z0-9])"

_TYPE = re.compile(rf"^type\s+(?P<text>.+?){_APP}\s*$", re.I)
_PRESS = re.compile(rf"^press\s+(?P<keys>{_KEY_WORDS}(?:\s+{_KEY_WORDS})*){_APP}\s*$", re.I)
_CLICK = re.compile(r"^(?:click|press)\s+(?:the\s+)?(?P<name>.+?)\s+button(?:\s+(?:in|of)\s+(?P<app>[A-Za-z][\w .&+-]{0,60}?))?\s*$", re.I)
_SCROLL = re.compile(rf"^scroll\s+(?P<direction>up|down|left|right)(?:\s+(?P<amount>\d{{1,2}}))?{_APP}\s*$", re.I)


def _clean(text: str) -> str:
    text = _POLITE.sub("", text.strip())
    return text.rstrip(".!?").strip()


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


# Names that look like a file, URL or a bit of a sentence, not an app.
_NOT_AN_APP = re.compile(
    r"god|globe|gev|eye|\bgods?\b|tab|window|file|folder|document|new|this|that|\bit\b|"
    r"\b(?:a|an|the|my|some|up|down|timer|reminder|note|message)\b|[./~\\]|\d", re.I)
_APP_NAME = r"(?P<name>[A-Za-z][A-Za-z&+]*(?:\s+[A-Za-z&+]+){0,3})"
_OPEN_APP = re.compile(rf"^(?P<verb>open|launch|start|switch\s+to|go\s+to|bring\s+up|close|quit)\s+{_APP_NAME}(?:\s+(?:app|application))?\s*$", re.I)


def app_open_or_close(text: str) -> list[dict] | None:
    """"open TextEdit", "switch to Notes", "quit Notes": the existing open_app/close_app
    actions, with whatever approval they have today. Returns None when the request isn't
    that shape or names something else (the globe, a tab, a file, a URL)."""
    match = _OPEN_APP.match(text)
    if not match:
        return None
    name = match.group("name").strip()
    if _NOT_AN_APP.search(name):
        return None
    verb = match.group("verb").lower()
    if verb in ("close", "quit"):
        return [{"action": "close_app", "args": {"target": name}}]
    return [{"action": "open_app", "args": {"target": name}}]


_VOLUME = [
    (re.compile(r"^(?:turn\s+)?(?:up|increase)\s+the\s+volume$|^(?:turn\s+(?:the\s+)?)?volume\s+up$|^(?:turn\s+(?:the\s+)?)?volume\s+up\s+a\s+bit$", re.I), {"op": "up"}),
    (re.compile(r"^(?:turn\s+)?(?:down|decrease|lower)\s+the\s+volume$|^(?:turn\s+(?:the\s+)?)?volume\s+down$|^(?:turn\s+(?:the\s+)?)?volume\s+down\s+a\s+bit$", re.I), {"op": "down"}),
    (re.compile(r"^(?:set\s+(?:the\s+)?)?volume\s+(?:to\s+)?(?P<level>\d{1,3})(?:\s*%|\s+percent)?$", re.I), "set"),
    (re.compile(r"^(?:unmute)(?:\s+(?:this\s+)?(?:computer|mac))?$", re.I), {"op": "unmute"}),
    (re.compile(r"^(?:mute)(?:\s+(?:this\s+)?(?:computer|mac))?$", re.I), {"op": "mute"}),
]


def volume_commands(text: str) -> list[dict] | None:
    """"volume up", "turn volume down", "set volume to 40", "mute this computer", "unmute".
    Returns the ``system_volume`` command, or None when the text isn't a volume request."""
    for pattern, spec in _VOLUME:
        m = pattern.match(text)
        if not m:
            continue
        if spec == "set":
            level = int(m.group("level"))
            if level > 100:
                return None
            return [{"action": "system_volume", "args": {"op": "set", "level": level}}]
        return [{"action": "system_volume", "args": dict(spec)}]
    return None


def commands_for(text: str) -> tuple[list[dict], str | None]:
    """Returns ``(commands, reply_note)``. ``commands`` is empty when nothing
    matched or no target app could be resolved; ``reply_note`` then says why
    when that is useful to the user, and is None otherwise."""
    text = _clean(text)
    if _NOT_AN_APP.search(text) and re.search(r"god|globe|gev", text, re.I):
        return [], None           # the globe owns these, in globe_intents
    volume = volume_commands(text)
    if volume is not None:
        return volume, None
    named_app = app_open_or_close(text)
    if named_app is not None:
        return named_app, None
    kind, match = None, None
    for name, pattern in (("type", _TYPE), ("press", _PRESS), ("click", _CLICK), ("scroll", _SCROLL)):
        match = pattern.match(text)
        if match:
            kind = name
            break
    if match is None:
        return [], None

    named = (match.groupdict().get("app") or "").strip() or None
    app = named or _front_app()
    if app is None:
        return [], "I don't know which app to use. Name it, like \"press command n in TextEdit\"."

    if kind == "type":
        return [{"action": "type_text", "args": {"app": app, "text": _unquote(match.group("text"))}}], None
    if kind == "press":
        return [{"action": "press_keys", "args": {"app": app, "keys": " ".join(match.group("keys").split())}}], None
    if kind == "click":
        return [{"action": "click_button", "args": {"app": app, "name": _unquote(match.group("name"))}}], None
    amount = int(match.group("amount") or 3)
    return [{"action": "scroll", "args": {"app": app, "direction": match.group("direction").lower(), "amount": amount}}], None


# Processes that are Rigel itself. When one of them is in front, the app the user
# meant is the last one that wasn't.
_SELF_PROCESSES = frozenset({"rigel", "app", "python", "python3", "tauri", "electron"})
_LAST_APP: str | None = None


def _front_app() -> str | None:
    global _LAST_APP
    try:
        front = menu_actions.frontmost_app()
    except menu_actions.MenuDiscoveryError:
        front = None
    if front and front.strip().lower() not in _SELF_PROCESSES:
        _LAST_APP = front.strip()
        return _LAST_APP
    return _LAST_APP


def reset_last_app() -> None:
    """For tests, and for a new conversation."""
    global _LAST_APP
    _LAST_APP = None


def reply_for(commands: list[dict]) -> str:
    """One sentence that names the app each command acts on. The approval card names it too."""
    if not commands:
        return "Ready when you approve."
    c = commands[0]
    a = c["args"]
    if c["action"] == "type_text":
        return f'Ready to type "{a["text"]}" in {a["app"]}. Approve it on the card.'
    if c["action"] == "press_keys":
        return f'Ready to press {a["keys"]} in {a["app"]}. Approve it on the card.'
    if c["action"] == "click_button":
        return f'Ready to click the {a["name"]} button in {a["app"]}. Approve it on the card.'
    if c["action"] == "scroll":
        return f'Ready to scroll {a["direction"]} {a["amount"]} in {a["app"]}. Approve it on the card.'
    if c["action"] == "system_volume":
        a = c["args"]
        if a["op"] == "set":
            what = f"set the volume to {a['level']}"
        else:
            what = {"up": "turn the volume up", "down": "turn the volume down", "mute": "mute this computer",
                    "unmute": "unmute this computer"}[a["op"]]
        return f"Ready to {what}. Approve it on the card."
    if c["action"] == "open_app":
        return f'Ready to open {a["target"]}. Approve it on the card.'
    if c["action"] == "close_app":
        return f'Ready to close {a["target"]}. Approve it on the card.'
    return "Ready when you approve."
