"""System volume: the action, its validation, its gate and the phrases. osascript is faked."""
import pytest

from sidecar import app_control_intents as intents
from sidecar import executor
from sidecar.handlers import menu_actions, system_volume


class FakeOsa:
    def __init__(self, level="40", code=0):
        self.level = level
        self.code = code
        self.scripts = []

    def run(self, script):
        self.scripts.append(script)
        if script.startswith("output volume of"):
            return (self.level, "", 0)
        return ("", "", self.code)


@pytest.fixture
def osa(monkeypatch):
    f = FakeOsa()
    monkeypatch.setattr(menu_actions, "_run_osascript", f.run)
    return f


def test_up_and_down_step_by_ten(osa):
    assert system_volume.run("up") == ("ok", "Volume set to 50.")
    assert "set volume output volume 50" in osa.scripts[-1]
    osa.level = "5"
    system_volume.run("down")
    assert "set volume output volume 0" in osa.scripts[-1]


def test_up_clamps_at_100(osa):
    osa.level = "95"
    system_volume.run("up")
    assert "set volume output volume 100" in osa.scripts[-1]


def test_set_level_and_mute_scripts(osa):
    system_volume.run("set", 33)
    assert osa.scripts[-1] == "set volume output volume 33"
    system_volume.run("mute")
    assert osa.scripts[-1] == "set volume with output muted"
    system_volume.run("unmute")
    assert osa.scripts[-1] == "set volume without output muted"


@pytest.mark.parametrize("op,level", [("loud", None), ("set", 101), ("set", "x"), ("set", None)])
def test_bad_values_are_refused(osa, op, level):
    status, _ = system_volume.run(op, level)
    assert status == "error"
    assert osa.scripts == []


def test_osascript_missing_is_an_error(monkeypatch):
    def boom(script):
        raise menu_actions.MenuDiscoveryError("no osascript")
    monkeypatch.setattr(menu_actions, "_run_osascript", boom)
    assert system_volume.run("mute")[0] == "error"


def test_preview_rejects_bad_levels():
    assert executor.preview("system_volume", {"op": "set", "level": 40}) == {"op": "set", "level": 40}
    with pytest.raises(executor.UnsafeCommandError):
        executor.preview("system_volume", {"op": "set", "level": 500})


@pytest.mark.parametrize("op", ["up", "down", "mute", "unmute"])
def test_volume_never_auto_approved(op):
    assert executor.is_whitelisted("system_volume", {"op": op}, {"system_volume": {"all": True}}) is False


@pytest.mark.parametrize("phrase,expected", [
    ("volume up", {"op": "up"}),
    ("turn the volume down", {"op": "down"}),
    ("turn up the volume", {"op": "up"}),
    ("set volume to 40", {"op": "set", "level": 40}),
    ("volume 25%", {"op": "set", "level": 25}),
    ("mute this computer", {"op": "mute"}),
    ("unmute", {"op": "unmute"}),
])
def test_phrases(phrase, expected):
    assert intents.commands_for(phrase)[0] == [{"action": "system_volume", "args": expected}]


@pytest.mark.parametrize("phrase", ["volume 150", "turn volume into a song", "mute the Zoom meeting"])
def test_other_phrases_are_not_volume(phrase):
    assert intents.commands_for(phrase)[0] == [] or intents.commands_for(phrase)[0][0]["action"] != "system_volume"
