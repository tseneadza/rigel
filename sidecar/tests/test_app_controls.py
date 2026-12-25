"""App-control primitives: key parsing, AppleScript built and checked, gate, phrases.

Nothing here sends a keystroke. osascript and the front-app lookup are faked.
"""
import pytest

from sidecar import app_control_intents as intents
from sidecar import executor
from sidecar.handlers import app_controls, menu_actions, window_ops


def _no_focus(monkeypatch):
    # window_ops.focus runs its own subprocess; the tests don't focus anything.
    monkeypatch.setattr(window_ops, "focus", lambda app: None)


class Fake:
    """Stands in for menu_actions._run_osascript and records each script."""

    def __init__(self, front="TextEdit", code=0, stderr=""):
        self.scripts = []
        self.front = front
        self.code = code
        self.stderr = stderr

    def run(self, script):
        self.scripts.append(script)
        if "frontmost" in script or "set frontmost" in script:
            return ("", "", 0)
        return ("", self.stderr, self.code)


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(menu_actions, "_run_osascript", f.run)
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: f.front)
    _no_focus(monkeypatch)
    return f


# ── keys ──────────────────────────────────────────────────────────────

def test_parse_keys_letter_with_command():
    assert app_controls.parse_keys("command s") == ("s", ["command down"])
    assert app_controls.parse_keys("cmd shift z") == ("z", ["command down", "shift down"])


def test_parse_keys_named_and_bare():
    assert app_controls.parse_keys("enter") == ("enter", [])
    assert app_controls.parse_keys("escape") == ("escape", [])


@pytest.mark.parametrize("spec", ["", "command", "command s x", "banana", "cmd"])
def test_parse_keys_rejects_bad_specs(spec):
    with pytest.raises(app_controls.ControlError):
        app_controls.parse_keys(spec)


# ── scripts ───────────────────────────────────────────────────────────

def test_type_text_focuses_checks_then_keystrokes(fake):
    status, _ = app_controls.type_text("TextEdit", 'say "hi"')
    assert status == "ok"
    assert any('keystroke "say \\"hi\\""' in s for s in fake.scripts)


def test_type_text_refuses_when_app_not_in_front(monkeypatch):
    f = Fake(front="Safari")
    monkeypatch.setattr(menu_actions, "_run_osascript", f.run)
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: f.front)
    _no_focus(monkeypatch)
    status, detail = app_controls.type_text("TextEdit", "hello")
    assert status == "error"
    assert "nothing was sent" in detail
    assert not any("keystroke" in s for s in f.scripts)


def test_press_keys_uses_keycode_for_named_key(fake):
    app_controls.press_keys("TextEdit", "enter")
    assert any("key code 36" in s for s in fake.scripts)


def test_press_keys_with_modifiers(fake):
    app_controls.press_keys("TextEdit", "command shift s")
    assert any('keystroke "s" using {command down, shift down}' in s for s in fake.scripts)


def test_scroll_capped_and_arrow_steps(fake):
    assert app_controls.scroll_steps(999) == app_controls.MAX_SCROLL_STEPS
    assert app_controls.scroll_steps("nope") == 3
    app_controls.scroll("TextEdit", "down", 2)
    assert any("repeat 2 times" in s and "key code 125" in s for s in fake.scripts)


def test_click_button_error_when_missing(monkeypatch):
    f = Fake(code=1, stderr="execution error: Can't get button \"Save\". (-1728)")
    monkeypatch.setattr(menu_actions, "_run_osascript", f.run)
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: "TextEdit")
    _no_focus(monkeypatch)
    status, detail = app_controls.click_button("TextEdit", "Save")
    assert status == "error" and "No button named 'Save'" in detail


def test_osascript_missing_is_an_error_not_a_raise(monkeypatch):
    def boom(script):
        raise menu_actions.MenuDiscoveryError("no osascript")
    monkeypatch.setattr(menu_actions, "_run_osascript", boom)
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: "TextEdit")
    _no_focus(monkeypatch)
    assert app_controls.press_keys("TextEdit", "enter")[0] == "error"


# ── executor gate ─────────────────────────────────────────────────────

def test_preview_validates_new_actions():
    assert executor.preview("press_keys", {"app": "TextEdit", "keys": "cmd s"})["keys"] == "cmd s"
    with pytest.raises(executor.UnsafeCommandError):
        executor.preview("press_keys", {"app": "TextEdit", "keys": "banana"})
    with pytest.raises(executor.UnsafeCommandError):
        executor.preview("scroll", {"app": "TextEdit", "direction": "sideways"})
    with pytest.raises(executor.UnsafeCommandError):
        executor.preview("type_text", {"app": "TextEdit", "text": "   "})


@pytest.mark.parametrize("action,args", [
    ("type_text", {"app": "TextEdit", "text": "x"}),
    ("press_keys", {"app": "TextEdit", "keys": "enter"}),
    ("click_button", {"app": "TextEdit", "name": "Save"}),
    ("scroll", {"app": "TextEdit", "direction": "down", "amount": 3}),
])
def test_new_actions_never_auto_approved(action, args):
    everything = {action: {"all": True}, "click_button": {"all": True}}
    assert executor.is_whitelisted(action, args, everything) is False


# ── phrases ───────────────────────────────────────────────────────────

def test_type_phrase_uses_named_app():
    cmds, note = intents.commands_for("Rigel, type milk, eggs in TextEdit")
    assert note is None
    assert cmds == [{"action": "type_text", "args": {"app": "TextEdit", "text": "milk, eggs"}}]


def test_type_phrase_uses_front_app(monkeypatch):
    monkeypatch.setattr(intents, "_front_app", lambda: "Notes")
    cmds, _ = intents.commands_for("type 'hello there'")
    assert cmds[0]["args"] == {"app": "Notes", "text": "hello there"}


def test_press_and_click_and_scroll_phrases(monkeypatch):
    monkeypatch.setattr(intents, "_front_app", lambda: "TextEdit")
    assert intents.commands_for("press command s")[0][0]["args"]["keys"] == "command s"
    assert intents.commands_for("click the Save button")[0][0]["args"]["name"] == "Save"
    assert intents.commands_for("scroll down 5")[0][0]["args"] == {"app": "TextEdit", "direction": "down", "amount": 5}


def test_unrelated_text_matches_nothing():
    assert intents.commands_for("what's the weather today") == ([], None)


# ── chat entry point and ToolBox screen tools ─────────────────────────

from sidecar import brain  # noqa: E402


@pytest.mark.parametrize("phrase,action", [
    ("type hello in TextEdit", "type_text"),
    ("press command n", "press_keys"),
    ("click the Save button in TextEdit", "click_button"),
    ("scroll down 2", "scroll"),
])
def test_chat_entry_point_matches_before_tools(monkeypatch, phrase, action):
    monkeypatch.setattr(intents, "_front_app", lambda: "TextEdit")
    out = brain.respond_with_tools(phrase, {"provider": "claude"}, {"enabled": True})
    assert [c["action"] for c in out["commands"]] == [action]
    assert out["toolbox"] == {"state": "disabled"} or out["toolbox"]["state"] != "used"


# ── open / close / switch by name, last app, replies ──────────────────

@pytest.fixture
def fresh_last_app():
    intents.reset_last_app()
    yield
    intents.reset_last_app()


@pytest.mark.parametrize("phrase,expected", [
    ("open TextEdit", ("open_app", "TextEdit")),
    ("launch Notes", ("open_app", "Notes")),
    ("switch to Notes", ("open_app", "Notes")),
    ("quit Notes", ("close_app", "Notes")),
    ("close Visual Studio Code", ("close_app", "Visual Studio Code")),
])
def test_open_and_close_by_name_use_existing_actions(phrase, expected):
    cmds, _ = intents.commands_for(phrase)
    assert (cmds[0]["action"], cmds[0]["args"]["target"]) == expected


@pytest.mark.parametrize("phrase", [
    "open God's Eye View", "open the globe", "close the globe", "close God's Eye View",
    "open a new Chrome tab", "open github.com", "open ~/notes.txt", "start a timer", "close this window",
])
def test_open_and_close_leave_other_routes_alone(phrase):
    assert intents.commands_for(phrase) == ([], None)


def test_press_names_last_app_when_rigel_is_in_front(monkeypatch, fresh_last_app):
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: "TextEdit")
    intents.commands_for("press command x")        # TextEdit is in front, so it is remembered
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: "Rigel")
    cmds, note = intents.commands_for("press command n")
    assert cmds[0]["args"]["app"] == "TextEdit" and note is None
    assert "in TextEdit" in intents.reply_for(cmds)


def test_press_asks_when_no_app_is_known(monkeypatch, fresh_last_app):
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: "Rigel")
    cmds, note = intents.commands_for("scroll down 2")
    assert cmds == [] and "Name it" in note


def test_reply_names_the_app_for_each_action():
    assert "in TextEdit" in intents.reply_for([{"action": "press_keys", "args": {"app": "TextEdit", "keys": "command n"}}])
    assert "in TextEdit" in intents.reply_for([{"action": "scroll", "args": {"app": "TextEdit", "direction": "down", "amount": 2}}])
    assert "in TextEdit" in intents.reply_for([{"action": "click_button", "args": {"app": "TextEdit", "name": "Save"}}])
    assert "in TextEdit" in intents.reply_for([{"action": "type_text", "args": {"app": "TextEdit", "text": "hi"}}])
