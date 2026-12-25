"""Globe requests stay out of ToolBox (Tony's retest, 2026-12-25)."""
import pytest

from sidecar import brain, gods_eye, tool_brain

FOUND = {"rows": [{"callsign": "DAL1", "lat": 33.7, "lon": -84.3}], "total": 1}
URL = "http://127.0.0.1:9/#v=2"


@pytest.fixture
def globe(monkeypatch):
    calls = []

    def bridge(tool, arguments, base=None):
        calls.append((tool, arguments))
        data = {"url": URL, "view": {}} if tool == gods_eye.SHOW_TOOL else {**FOUND, "view": {"layers": ["flights"]}}
        return {"ok": True, "tool": tool, "data": data, "summary": "", "error": None, "image": None}
    monkeypatch.setattr(gods_eye, "_call_bridge", bridge)
    monkeypatch.setattr(gods_eye, "catalog", lambda: {"aircraft_in_area": {"description": "", "input_schema": {}}})
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (True, "up"))
    return calls


@pytest.fixture
def model(monkeypatch):
    """Records whether each model turn was given ToolBox."""
    turns = []

    def respond(text, llm, toolbox, history=None, use_toolbox=True, cards=None):
        turns.append(use_toolbox)
        return "ok", [], []
    monkeypatch.setattr(tool_brain, "respond", respond)
    monkeypatch.setattr(tool_brain, "ollama_supports_tools", lambda *a: True)
    monkeypatch.setattr(brain, "_menu_action_commands", lambda text: ([], ""))
    monkeypatch.setattr(brain, "_running_apps_reply", lambda text: None)
    return turns


def ask(text):
    return brain.respond_with_tools(text, {"provider": "ollama", "ollama_model": "m"}, {"enabled": True})


@pytest.mark.parametrize("text", [
    "I want to see the flights flying over Atlanta on the globe",
    "I'd like to see the flights flying over Atlanta on the globe.",
    "can you show me the flights that are flying over Atlanta on the globe",
    "put the flights over Atlanta on the globe",
    "show me on the globe the flights over Atlanta",
    "open the globe and show me the flights over Atlanta",
    "on the globe, show me flights over Atlanta",
    "Show me what's flying over Atlanta right now on the globe in God's eye view.",
])
def test_flights_and_globe_in_one_sentence(globe, model, text):
    answer = ask(text)
    assert model == [] and globe[0][1]["area"] == {"place": "Atlanta"}
    assert answer["commands"] == [{"action": "open_globe", "args": {"url": URL}}]


@pytest.mark.parametrize("text", [
    "You show me their positions.", "show me their locations", "can you show me where they are", "where are they?",
    "show me where those flights are", "put them on the map", "show me those", "show me those flights",
])
def test_follow_up_without_naming_the_globe(globe, model, text):
    ask("what's flying over Atlanta")
    ask("Open God's eye.")
    assert [c["action"] for c in ask(text)["commands"]] == ["open_globe"]
    assert model == []


def test_follow_up_after_another_subject_is_left_to_the_model(globe, model):
    ask("what's flying over Atlanta")
    ask("what's in my inbox")
    assert ask("show me those")["commands"] == []
    assert model == [True, True]


def test_no_place_asks_for_one(globe, model):
    assert "Where" in ask("Can you tell me which flight is in air right now?")["reply"]
    assert model == [] and globe == []


@pytest.mark.parametrize("text", [
    "Open GEV.", "open G E V", "Open G.E.V.", "Can you open GEV?", "Open God's I view.", "Open guys eye view",
    "Open God side view", "Open gods-eye-view.", "Open God eye view", "Regal, open God\u2019s Eye View.",
    "Can you open up the God's Eye View globe?", "I want you to open God's eye view", "Let's open GEV", "Start God's Eye View",
    "Open God's eye for you.",
])
def test_opens_by_the_names_tony_and_speech_to_text_use(globe, model, text):
    assert ask(text)["commands"] == [{"action": "open_globe", "args": {}}] and model == []


@pytest.mark.parametrize("text", ["Open a bird's eye view", "open gevent docs", "don't open GEV", "open the view menu"])
def test_other_names_do_not_open_it(globe, model, text):
    assert ask(text)["commands"] == [] and len(model) == 1


def test_gev_works_inside_other_requests(globe, model):
    assert ask("show me flights over Atlanta on GEV")["commands"][0]["args"] == {"url": URL} and model == []


@pytest.mark.parametrize("text, toolbox", [
    ("You should have a direct connection to God's Eye View.", False),
    ("point the globe somewhere interesting", False),
    ("email me the flights on the globe", True),
    ("what's the weather tomorrow", True),
])
def test_globe_only_requests_get_no_toolbox(globe, model, text, toolbox):
    ask(text)
    assert model == [toolbox]


class NoToolBox:
    def __getattr__(self, name):
        raise AssertionError(f"ToolBox was used: {name}")


@pytest.mark.parametrize("name, args", [
    ("toolbox_call", {"tool": "gods_eye_call", "arguments": {"tool": "aircraft_in_area", "arguments": {"area": {"place": "Atlanta"}}}}),
    ("toolbox_call", {"tool": "gods-eye-view.aircraft_in_area", "arguments": {"area": {"place": "Atlanta"}}}),
    ("toolbox_call", {"tool": "gods eye open"}),
])
def test_globe_tool_asked_for_through_toolbox_runs_directly(globe, name, args):
    runner = tool_brain._Runner("http://unused")
    runner.client = NoToolBox()
    _, is_error = runner.run(name, args)
    assert not is_error
    assert runner.open_globe or globe[0] == ("aircraft_in_area", {"area": {"place": "Atlanta"}})


def test_looking_for_the_globe_in_toolbox_is_turned_back(globe):
    runner = tool_brain._Runner("http://unused")
    runner.client = NoToolBox()
    text, is_error = runner.run("toolbox_need", {"intent": "gods_eye_call"})
    assert is_error and "directly" in text


def test_made_up_approval_is_not_repeated():
    reply = "I'm waiting for approval to open a visual HTML report in your browser."
    assert "approval" not in tool_brain._sanitize_reply(reply, [], [])
