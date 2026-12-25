"""Globe requests stay out of ToolBox (Tony's retest, 2026-12-25)."""
import pytest

from sidecar import brain, globe_intents, gods_eye, street_level, tool_brain

FOUND = {"rows": [{"id": "ad479d", "callsign": "DAL1", "lat": 33.7, "lon": -84.3}], "total": 1}
URL = "http://127.0.0.1:9/#v=2"


CAMERA = {"lat": 33.75, "lon": -84.39, "altitude_m": 38000, "heading_deg": 0, "pitch_deg": -90}


def shown(arguments):
    """What the show tool returns: the view it was given, with the changes applied."""
    view = {"camera": CAMERA, "layers": [], "follow": None, "street_level": None, **(arguments.get("view") or {})}
    view.update({k: v for k, v in arguments.items() if k in ("layers", "follow", "street_level")})
    view["camera"] = {**view["camera"], **(arguments.get("camera") or {})}
    return {"url": URL, "view": view}


@pytest.fixture
def globe(monkeypatch):
    calls = []

    def bridge(tool, arguments, base=None):
        calls.append((tool, arguments))
        data = shown(arguments) if tool == gods_eye.SHOW_TOOL else {**FOUND, "view": {"layers": ["flights"]}}
        return {"ok": True, "tool": tool, "data": data, "summary": "", "error": None, "image": None}
    monkeypatch.setattr(gods_eye, "_call_bridge", bridge)
    monkeypatch.setattr(gods_eye, "catalog", lambda: {"aircraft_in_area": {"description": "", "input_schema": {}}})
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (True, "up"))
    return calls


@pytest.fixture
def model(monkeypatch):
    """Records whether each model turn was given ToolBox, or "plain" for one
    without tools. Neither ever reaches a real model."""
    turns = []

    def respond(text, llm, toolbox, history=None, use_toolbox=True, cards=None):
        turns.append(use_toolbox)
        steps = [tool_brain.ToolStep(kind="call", tool="mail.search", arguments={}, status="ok", ms=1)] if "inbox" in text else []
        return "ok", [], steps
    monkeypatch.setattr(tool_brain, "respond", respond)

    def plain(text, llm, extra="", history=None):
        turns.append("plain")
        return "plain", []
    monkeypatch.setattr(brain, "_respond_via_provider", plain)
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
    assert [c["args"]["url"] for c in answer["commands"]] == [URL]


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
    assert ask("show me flights over Atlanta on GEV")["commands"][0]["args"]["url"] == URL and model == []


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


# ── what Tony's voice test missed (2026-12-25, as Rigel heard it) ─────────

def view_of(answer):
    return answer["commands"][0]["args"]["view"]


@pytest.fixture
def photo(monkeypatch):
    asked = []

    def nearest(lat, lon):
        asked.append((lat, lon))
        return {"provider": "panoramax", "lat": 33.751, "lon": -84.391, "metres": 120.0}
    monkeypatch.setattr(street_level, "nearest_photo", nearest)
    return asked


@pytest.mark.parametrize("text", [
    "Take me to street level view.", "In God's Eye View, zoom in to street level.", "take me to street level",
    "show me the street view", "go down to street level there", "Can you take me to a street level view on the globe?",
])
def test_street_level_where_the_globe_is(globe, model, photo, text):
    ask("take me to Atlanta on the globe")
    answer = ask(text)
    assert view_of(answer)["street_level"] == {"provider": "panoramax", "lat": 33.751, "lon": -84.391}
    assert "390 feet" in answer["reply"] and "Panoramax" in answer["reply"]
    assert photo == [(33.75, -84.39)] and model == []


@pytest.mark.parametrize("text, place", [
    ("take me to street level in Paris", "Paris"), ("street view of the Eiffel Tower", "Eiffel Tower"),
    ("show me Paris at street level", "Paris"), ("take me to Times Square in street view", "Times Square"),
    ("show me street level photos of 350 Fifth Avenue, New York", "350 Fifth Avenue, New York"),
])
def test_street_level_at_a_place(globe, model, photo, text, place):
    assert view_of(ask(text))["street_level"]["provider"] == "panoramax"
    assert globe[0] == (gods_eye.SHOW_TOOL, {"area": {"place": place}}) and model == []


def test_street_level_says_why_when_it_cannot(globe, model, photo, monkeypatch):
    assert "Where" in ask("take me to street level")["reply"]
    monkeypatch.setattr(street_level, "nearest_photo", lambda lat, lon: None)
    answer = ask("take me to street level in Atlanta")
    assert "no free street-level photos" in answer["reply"] and answer["commands"] == []

    def down(lat, lon):
        raise street_level.Unreachable
    monkeypatch.setattr(street_level, "nearest_photo", down)
    assert "couldn't reach" in ask("take me to street level in Atlanta")["reply"]
    assert model == []


def test_leaving_street_level(globe, model, photo):
    ask("take me to street level in Atlanta")
    view = view_of(ask("exit street view"))
    assert view["street_level"] is None and "street-level" not in view["layers"]


@pytest.mark.parametrize("text", [
    "Give me a cockpit view of that plane.", "Take me to the cockpit view of that plane.", "Go to Cop Pit View of this plane.",
    "Tony Cockpit View of Flight DAL1.", "Which to cockpit view.", "Show me Cock-Tick view of Flight DAL 1.", "cockpit view",
])
def test_cockpit_of_the_flight_in_hand(globe, model, text):
    ask("Track DAL1")
    answer = ask(text)
    assert view_of(answer)["follow"] == {"kind": "aircraft", "id": "ad479d", "cockpit": True}
    assert "DAL1" in answer["reply"] and model == []


def test_cockpit_asks_which_flight(globe, model):
    assert "Which flight" in ask("give me a cockpit view of that plane")["reply"]
    gods_eye.remember("aircraft_in_area", {"rows": [{**FOUND["rows"][0], "id": i, "callsign": f"DAL{i}"} for i in "123"]})
    answer = ask("give me a cockpit view of that plane")
    assert "DAL1" in answer["reply"] and answer["commands"] == [] and model == []


def test_leaving_the_cockpit_keeps_following(globe, model):
    ask("Track DAL1")
    ask("cockpit view")
    assert view_of(ask("get me out of the cockpit"))["follow"] == {"kind": "aircraft", "id": "ad479d"}
    assert view_of(ask("stop following it"))["follow"] is None


@pytest.mark.parametrize("text", ["What is a cockpit view?", "how does street view work", "don't show me the cockpit",
                                  "I live at street level", "my dad was in the cockpit of a 747", "street level retail in Atlanta"])
def test_questions_about_them_go_to_the_model(globe, model, text):
    ask(text)
    assert len(model) == 1


@pytest.mark.parametrize("text", [
    "Zoom in as far as you can go.", "In God's Eye View, zoom in as far as you can go.", "zoom all the way in", "zoom in all the way"])
def test_zoom_all_the_way(globe, model, text):
    ask("take me to Atlanta on the globe")
    assert view_of(ask(text))["camera"]["altitude_m"] == 300
    assert "as close as I go" in ask(text)["reply"] and model == []


def test_zoom_stays_above_high_ground(globe, model, monkeypatch):
    ask("take me to Denver on the globe")
    monkeypatch.setattr(globe_intents, "_ground_m", lambda lat, lon: 1600.0)
    assert view_of(ask("zoom in all the way"))["camera"]["altitude_m"] == 1900


def test_zoom_while_following_says_why_not(globe, model):
    ask("Track DAL1")
    assert "stop following" in ask("zoom in")["reply"]


@pytest.mark.parametrize("text", ["Show me Quake's near Tokyo.", "Show me Quakesnier Tokyo. Take me to them on the globe."])
def test_misheard_quakes(globe, model, text):
    ask(text)
    assert globe[0] == ("get_earthquakes", {"area": {"place": "Tokyo"}, "limit": 25}) and model == []


def test_second_sentence_puts_them_on_the_globe(globe, model):
    assert ask("Show me Quakesnier Tokyo. Take me to them on the globe.")["commands"][0]["args"]["url"] == URL


def test_show_me_on_the_globe_after_an_answer(globe, model):
    ask("quakes near Tokyo")
    assert ask("Show me on the globe in God's eye.")["commands"] and model == []


def test_flights_in_the_air_turns_the_layer_on(globe, model):
    assert view_of(ask("Show me the flights in the air on the globe."))["layers"] == ["flights"] and model == []


@pytest.mark.parametrize("text, checked", [
    ("wobble the globe about", False), ("enlarge that a bit", False), ("click the zoom in menu item", True)])
def test_a_missed_globe_request_never_becomes_a_menu_click(globe, model, monkeypatch, text, checked):
    looked = []
    monkeypatch.setattr(brain, "_menu_action_commands", lambda t: looked.append(t) or ([], ""))
    ask("Open God's eye.")
    ask(text)
    assert bool(looked) == checked


# ── finding the photo ─────────────────────────────────────────────────────

def test_nearest_photo_skips_archived_ones_and_takes_the_closest(monkeypatch):
    def answers(url, params):
        if "panoramax" in url:
            return {"features": [{"geometry": {"coordinates": [-84.39, 33.756]}}, {"geometry": None}]}
        return {"result": {"data": [{"lat": "33.7501", "lng": "-84.39", "gone": True},
                                    {"lat": "1", "lng": "1", "matchLat": "33.752", "matchLng": "-84.39"}, {"lat": None, "lng": "x"}]}}
    monkeypatch.setattr(street_level, "_json", answers)
    monkeypatch.setattr(street_level, "_showable", lambda r: not r.get("gone"))
    found = street_level.nearest_photo(33.75, -84.39)
    assert found["provider"] == "kartaview" and found["lat"] == 33.752 and 200 < found["metres"] < 240


def test_nearest_photo_tells_none_from_no_answer(monkeypatch):
    monkeypatch.setattr(street_level, "_json", lambda url, params: {})
    assert street_level.nearest_photo(0, 0) is None

    def one_down(url, params):
        if "kartaview" in url:
            raise OSError("down")
        return {}
    monkeypatch.setattr(street_level, "_json", one_down)
    with pytest.raises(street_level.Unreachable):
        street_level.nearest_photo(0, 0)


def test_kartaview_checks_photos_through_its_image_proxy(monkeypatch):
    asked = []

    def urlopen(request, timeout):
        asked.append(request.full_url)
        raise street_level.urllib.error.HTTPError(request.full_url, code[0], "", {}, None)
    monkeypatch.setattr(street_level.urllib.request, "urlopen", urlopen)
    record = {"storage": "storage6", "filepath": "2020/{{sizeprefix}}/a.jpg"}
    code = [500]
    assert street_level._showable(record) is False      # archived
    code[0] = 429
    assert street_level._showable(record) is None       # busy, so not known
    assert asked[0].startswith("https://cdn.kartaview.org/pr:sharp/rs:fit:16:16/aHR0cHM6Ly9zdG9yYWdlNi5vcGVu")
    assert street_level._showable({"storage": "evil.example", "filepath": "x"}) is False and len(asked) == 2


def test_stop_following(globe, model):
    ask("Track DAL1")
    assert view_of(ask("stop tracking that flight"))["follow"] is None
    assert "isn't following" in ask("stop following it")["reply"]
    ask("stop following up on the Smith account")
    assert len(model) == 1


def test_a_plane_that_left_the_feed_is_said_plainly():
    failed = {"tool": gods_eye.SHOW_TOOL, "ok": False, "data": None, "summary": "",
              "error": "ad479d is not reported now; give an area or a camera with lat and lon too"}
    assert globe_intents._failed(failed)["reply"] == "It isn't in the live feed right now."
