"""Every phrase family goes through the real /chat route and gets a sensible reply.

The matcher tests in test_app_controls.py and test_system_volume.py only check the
command. These check the reply too, which is built from the command and once failed
with a KeyError (volume up, 2026-12-25).
"""
import pytest

from sidecar import db, executor
from sidecar.handlers import menu_actions


@pytest.fixture
def chat(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from sidecar import app as sidecar_app

    monkeypatch.setenv("RIGEL_DB", str(tmp_path / "scratch.db"))
    monkeypatch.setattr(db, "_CONN", None)
    # The default: every action asks for approval (no whitelist saved).
    db.set_setting("whitelist_config", {"open_app": {"all": False, "targets": []},
                                        "close_app": {"all": False, "targets": []}})
    monkeypatch.setattr(executor, "execute", lambda a, b: (_ for _ in ()).throw(AssertionError("ran without approval")))
    # TextEdit is the app in front, so press and scroll have an app to name.
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: "TextEdit")
    client = TestClient(sidecar_app.app)
    yield client
    if db._CONN is not None:
        db._CONN.close()
        db._CONN = None


VOLUME = [
    ("volume up", "system_volume", "Ready to turn the volume up"),
    ("turn the volume down", "system_volume", "Ready to turn the volume down"),
    ("turn up the volume", "system_volume", "Ready to turn the volume up"),
    ("set volume to 40", "system_volume", "Ready to set the volume to 40"),
    ("volume 25%", "system_volume", "Ready to set the volume to 25"),
    ("mute this computer", "system_volume", "Ready to mute this computer"),
    ("unmute", "system_volume", "Ready to unmute this computer"),
]

APP = [
    ("open TextEdit", "open_app", "Ready to open TextEdit"),
    ("switch to Notes", "open_app", "Ready to open Notes"),
    ("quit Notes", "close_app", "Ready to close Notes"),
    ("close Visual Studio Code", "close_app", "Ready to close Visual Studio Code"),
]

APP_CONTROLS = [
    ("type hello in TextEdit", "type_text", "Ready to type \"hello\" in TextEdit"),
    ("press command n", None, "Ready to press command n in TextEdit"),
    ("click the Save button in TextEdit", "click_button", "Ready to click the Save button in TextEdit"),
    ("scroll down 2", "scroll", "Ready to scroll down 2 in TextEdit"),
]


@pytest.mark.parametrize("phrase,action,reply_start", VOLUME + APP + APP_CONTROLS)
def test_phrase_replies_through_chat_and_stays_pending(chat, phrase, action, reply_start):
    body = chat.post("/api/rigel/chat", json={"text": phrase}).json()
    assert body["reply"].startswith(reply_start), body["reply"]
    assert len(body["commands"]) == 1
    command = body["commands"][0]
    if action:
        assert command["action"] == action
    assert command["status"] == "pending"


def test_press_without_a_known_app_asks_instead(monkeypatch, chat):
    from sidecar import app_control_intents
    monkeypatch.setattr(menu_actions, "frontmost_app", lambda: "Rigel")
    monkeypatch.setattr(app_control_intents, "_LAST_APP", None)
    body = chat.post("/api/rigel/chat", json={"text": "press command n"}).json()
    assert body["commands"] == []
    assert "Name it" in body["reply"]
