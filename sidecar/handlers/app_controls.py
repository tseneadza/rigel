"""Typing, keyboard shortcuts, button clicks and scrolling in a running Mac app.

These are the primitives "control an app by voice" needs beyond opening,
closing and menu clicks (see docs/features/app-control.md). Each one is an
ordinary executor action: ``executor.preview`` validates it, it always needs
approval (``executor.is_whitelisted`` never auto-approves these), and
``executor._execute_macos`` calls the functions below.

Every function here focuses the target app first and checks it is still in
front before sending any keystroke or click, so text can't land in another
window. Returns ``(status, detail)`` and never raises, like the other
execution paths.
"""
from __future__ import annotations

from sidecar.handlers import menu_actions, window_ops

MAX_TEXT = 500
MAX_SCROLL_STEPS = 30

_MODIFIERS = {
    "command": "command down", "cmd": "command down",
    "shift": "shift down",
    "option": "option down", "alt": "option down",
    "control": "control down", "ctrl": "control down",
}

# Named keys: AppleScript key codes (macOS virtual key codes).
_NAMED_KEYS = {
    "return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51,
    "escape": 53, "esc": 53,
    "left": 123, "right": 124, "down": 125, "up": 126,
}

_SCROLL_KEYS = {"down": 125, "up": 126, "left": 123, "right": 124}


class ControlError(ValueError):
    """Raised by the parse/validate helpers. ``executor.preview`` turns it
    into ``UnsafeCommandError``."""


def _quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def parse_keys(spec: str) -> tuple[str, list[str]]:
    """``"command s"`` -> ``("s", ["command down"])``; ``"cmd shift z"`` ->
    ``("z", ["command down", "shift down"])``; ``"enter"`` -> ``("enter", [])``.

    Exactly one non-modifier key is required, and it must be a single
    character or a name in ``_NAMED_KEYS``."""
    parts = [p for p in spec.lower().replace("+", " ").split() if p]
    if not parts:
        raise ControlError("no key given.")
    mods = [p for p in parts if p in _MODIFIERS]
    keys = [p for p in parts if p not in _MODIFIERS]
    if len(keys) != 1:
        raise ControlError(f"'{spec}' needs exactly one key, with optional command/shift/option/control.")
    key = keys[0]
    if len(key) != 1 and key not in _NAMED_KEYS:
        raise ControlError(f"'{key}' isn't a key Rigel knows.")
    return key, [_MODIFIERS[m] for m in dict.fromkeys(mods)]


def validate_text(text: str) -> str:
    text = str(text)
    if not text.strip():
        raise ControlError("no text to type.")
    if len(text) > MAX_TEXT:
        raise ControlError(f"text is longer than {MAX_TEXT} characters.")
    return text


def scroll_steps(amount) -> int:
    try:
        n = int(amount)
    except (TypeError, ValueError):
        n = 3
    return max(1, min(n, MAX_SCROLL_STEPS))


def _focus_checked(app: str) -> tuple[str, str] | None:
    """Focus ``app`` and confirm it is frontmost. Returns an error tuple, or
    None when it is safe to send keys."""
    failure = window_ops.focus(app)
    if failure is not None and failure[0] == "error":
        return failure
    try:
        front = menu_actions.frontmost_app()
    except menu_actions.MenuDiscoveryError as e:
        return ("error", str(e))
    if (front or "").lower() != app.lower():
        return ("error", f"{app} isn't in front (front app is {front or 'unknown'}), so nothing was sent.")
    return None


def _system_events(script: str) -> tuple[str, str]:
    try:
        stdout, stderr, code = menu_actions._run_osascript(script)
    except menu_actions.MenuDiscoveryError as e:
        return ("error", str(e))
    if code != 0:
        if menu_actions._permission_denied(stderr):
            return ("error", "Rigel doesn't have Accessibility permission yet. Grant it in System Settings > Privacy & Security > Accessibility, then retry.")
        return ("error", stderr.strip() or "System Events command failed.")
    return ("ok", stdout.strip())


def type_text(app: str, text: str) -> tuple[str, str]:
    try:
        text = validate_text(text)
    except ControlError as e:
        return ("error", str(e))
    blocked = _focus_checked(app)
    if blocked:
        return blocked
    status, detail = _system_events(f'tell application "System Events" to keystroke {_quote(text)}')
    if status == "error":
        return (status, detail)
    return ("ok", f"Typed {len(text)} characters into {app}.")


def press_keys(app: str, spec: str) -> tuple[str, str]:
    try:
        key, mods = parse_keys(spec)
    except ControlError as e:
        return ("error", str(e))
    blocked = _focus_checked(app)
    if blocked:
        return blocked
    using = f" using {{{', '.join(mods)}}}" if mods else ""
    if key in _NAMED_KEYS:
        action = f"key code {_NAMED_KEYS[key]}{using}"
    else:
        action = f"keystroke {_quote(key)}{using}"
    status, detail = _system_events(f'tell application "System Events" to {action}')
    if status == "error":
        return (status, detail)
    return ("ok", f"Pressed {spec.strip()} in {app}.")


def click_button(app: str, name: str) -> tuple[str, str]:
    name = str(name).strip()
    if not name:
        return ("error", "no button name given.")
    blocked = _focus_checked(app)
    if blocked:
        return blocked
    script = (
        f'tell application "System Events" to tell process {_quote(app)} to '
        f'click button {_quote(name)} of front window'
    )
    status, detail = _system_events(script)
    if status == "error":
        if "Can't get" in detail or "-1728" in detail:
            return ("error", f"No button named '{name}' in the front window of {app}.")
        return (status, detail)
    return ("ok", f"Clicked the {name} button in {app}.")


def scroll(app: str, direction: str, amount=3) -> tuple[str, str]:
    direction = str(direction).lower().strip()
    if direction not in _SCROLL_KEYS:
        return ("error", "scroll direction must be up, down, left or right.")
    steps = scroll_steps(amount)
    blocked = _focus_checked(app)
    if blocked:
        return blocked
    code = _SCROLL_KEYS[direction]
    script = (
        'tell application "System Events" to repeat ' + str(steps) +
        f' times\nkey code {code}\nend repeat'
    )
    status, detail = _system_events(script)
    if status == "error":
        return (status, detail)
    return ("ok", f"Scrolled {direction} {steps} step{'s' if steps != 1 else ''} in {app}.")
