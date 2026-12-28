"""Short follow-ups after a globe answer (from the Mac test of 2026-12-25), which used to go to the model."""
import pytest

from sidecar import brain, gods_eye, globe_intents
from sidecar.tests.test_globe_intents import VIEW, globe, ok  # noqa: F401 - globe is a fixture
from sidecar.tests.test_globe_routing import ask, model  # noqa: F401 - model is a fixture

ROWS = [{"id": "a1", "callsign": "FFT2899", "lat": 33.7, "lon": -84.3, "distance_km": 2},
        {"id": "a2", "callsign": "DAL60", "lat": 33.6, "lon": -84.4, "distance_km": 5},
        {"id": "a3", "callsign": "N728AM", "lat": 33.5, "lon": -84.5, "distance_km": 9},
        {"id": "a4", "callsign": "DAL1480", "lat": 33.4, "lon": -84.6, "distance_km": 12}]
QUAKES = [{"id": "q1", "place": "Honshu", "magnitude": 5.1, "lat": 36, "lon": 140}, {"id": "q2", "place": "Izu", "magnitude": 4.2, "lat": 34, "lon": 139}]


@pytest.fixture(autouse=True)
def live(globe, model, monkeypatch):  # noqa: F811
    gods_eye.forget()
    globe_intents.new_subject()
    monkeypatch.setattr(gods_eye, "_ACCEPTED", set())
    monkeypatch.setattr(gods_eye, "_VIEW", None)
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (True, "up"))
    globe.replies["aircraft_in_area"] = ok("aircraft_in_area", {"view": VIEW, "total": 4, "returned": 4, "rows": ROWS})
    globe.replies["get_earthquakes"] = ok("get_earthquakes", {"view": {**VIEW, "layers": ["earthquakes"]}, "total": 2, "rows": QUAKES})
    real = gods_eye._call_bridge

    def bridge(tool, arguments, base=None):
        answer = real(tool, arguments, base)
        if tool == "find_aircraft":
            rows = [r for r in ROWS if r["callsign"] == arguments.get("callsign")]
            return ok(tool, {"total": len(rows), "returned": len(rows), "rows": rows})
        place = (arguments.get("area") or {}).get("place")
        if place in ("lunch", "Zorbatown Qwerty"):
            return {"ok": False, "tool": tool, "data": None, "error": f'No place matched "{place}"; try a more specific name or a bbox'}
        return answer
    monkeypatch.setattr(gods_eye, "_call_bridge", bridge)
    yield
    gods_eye.forget()


def followed(globe):  # noqa: F811
    return next((a["follow"]["id"] for t, a in reversed(globe.calls) if t == gods_eye.SHOW_TOOL and a.get("follow")), None)


# ── another place ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("first, tool, where", [
    ("What's flying over Atlanta?", "aircraft_in_area", "area"), ("quakes near Tokyo", "get_earthquakes", "area"),
    ("what satellites are above Atlanta", "satellites_overhead", "location"), ("ships near Miami", "vessels_in_area", "area"),
    ("take me to Tokyo on the globe", gods_eye.SHOW_TOOL, "area")])
@pytest.mark.parametrize("text", ["What about Paris?", "How about over Paris?", "And Paris?", "Okay, what about Paris?", "what about paris"])
def test_what_about_repeats_the_last_search(globe, model, first, tool, where, text):  # noqa: F811
    ask(first)
    globe.calls.clear()
    ask(text)
    assert globe.calls[0][0] == tool and globe.calls[0][1][where]["place"].lower() == "paris"
    assert model == []


def test_it_follows_on_from_the_place_before(globe, model):  # noqa: F811
    for text in ("what's flying over Atlanta", "what about Paris?", "what about Rome?"):
        out = ask(text)
    assert "Rome" in out["reply"] and "Paris" not in out["reply"] and model == []


@pytest.mark.parametrize("text", ["what about lunch?", "what about the weather?", "how about tomorrow", "and then?", "what about my email", "And DAL60"])
def test_what_about_something_else_is_left_alone(globe, model, text):  # noqa: F811
    ask("what's flying over Atlanta")
    assert ask(text)["reply"] == "ok" and len(model) == 1


def test_what_about_without_a_globe_request_before_it(globe, model):  # noqa: F811
    ask("what about Paris?")
    assert len(model) == 1 and globe.calls == []


# ── that one ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["Show me that one.", "show me that flight", "track it", "show me that plane on the globe", "Follow that one."])
def test_that_one_after_a_list_asks_which(globe, model, text):  # noqa: F811
    ask("what's flying over Atlanta")
    globe.calls.clear()
    out = ask(text)
    assert out["reply"].startswith("Which one? The first ones are FFT2899, DAL60 and N728AM.")
    assert out["cards"] == out["commands"] == globe.calls == model == []


@pytest.mark.parametrize("text, flight", [
    ("DAL60", "a2"), ("Delta 1480", "a4"), ("in 728 AM", "a3"), ("the first one", "a1"), ("the second one.", "a2"), ("track DAL60", "a2")])
def test_the_answer_to_which_one(globe, model, text, flight):  # noqa: F811
    ask("what's flying over Atlanta")
    ask("show me that one")
    out = ask(text)
    assert followed(globe) == flight and out["commands"] and model == []


def test_a_bare_name_is_only_an_answer_right_after_the_question(globe, model):  # noqa: F811
    ask("what's flying over Atlanta")
    ask("DAL60")
    assert followed(globe) is None and len(model) == 1


@pytest.mark.parametrize("text, flight", [("show me the nearest one", "a1"), ("follow the third flight", "a3")])
def test_one_by_its_place_in_the_list(globe, model, text, flight):  # noqa: F811
    ask("what's flying over Atlanta")
    ask(text)
    assert followed(globe) == flight and model == []


@pytest.mark.parametrize("text", ["Show me that one.", "show me that flight", "show me that one on the globe", "follow it"])
def test_that_one_after_tracking_is_the_tracked_flight(globe, model, text):  # noqa: F811
    ask("Track N728AM")
    globe.calls.clear()
    out = ask(text)
    assert followed(globe) == "a3" and "N728AM" in out["reply"] and out["commands"] and model == []


def test_one_quake(globe, model):  # noqa: F811
    ask("quakes near Tokyo")
    out = ask("show me the second one")
    assert globe.calls[-1][1]["area"]["lat"] == 34 and globe.calls[-1][1]["layers"] == ["earthquakes"] and "Izu" in out["reply"]


def test_those_still_means_all_of_them(globe, model):  # noqa: F811
    ask("what's flying over Atlanta")
    for text in ("show me those", "show me those on the globe", "show me that aircraft"):
        out = ask(text)
        assert "I listed 4 aircraft" in out["reply"], text


# ── yes ───────────────────────────────────────────────────────────────────

def test_yes_to_nothing_repeats_nothing(globe, model):  # noqa: F811
    for before in ("flights over Zorbatown Qwerty", "what's flying over Atlanta", "show me that one", "open God's Eye View"):
        ask(before)
        globe.calls.clear()
        assert ask("Yes.")["reply"] == globe_intents.NOTHING_ASKED
        assert globe.calls == [] and model == []


def after(said, text="yes"):
    return brain.respond_with_tools(text, {"provider": "ollama", "ollama_model": "m"}, {"enabled": True},
                                    history=[{"role": "user", "content": "x"}, {"role": "assistant", "content": said}])


@pytest.mark.parametrize("said", [
    "Do you want the weather there?", "I can open Safari if you'd like.", "Say yes and I'll open it.", "Let me know and I'll set it up."])
@pytest.mark.parametrize("text", ["yes", "Yes, please.", "no"])
@pytest.mark.parametrize("before", ["why is the sky blue", "tell me a joke"])   # answered with tools, and as small talk
def test_an_answer_to_the_model_reaches_the_brain_with_tools(globe, model, before, text, said):  # noqa: F811
    ask("what's flying over Atlanta")
    ask(before)
    model.clear()
    after(said, text)
    assert model in ([True], [False])   # not "plain"


@pytest.mark.parametrize("before", ["why is the sky blue", "tell me a joke"])
def test_yes_after_a_plain_statement_does_nothing(globe, model, before):  # noqa: F811
    ask("what's flying over Atlanta")
    ask(before)
    model.clear()
    assert after("Paris is lovely.")["reply"] == globe_intents.NOTHING_ASKED and model == []


def test_no_to_the_place_that_was_found(globe, model, monkeypatch):  # noqa: F811
    globe.replies["aircraft_in_area"] = ok("aircraft_in_area", {"view": VIEW, "rows": ROWS}, "4 aircraft in Via Acciaioli, Comacchio, Italia.")
    ask("flights over Akrapong")
    globe.calls.clear()
    assert "try again" in ask("No.")["reply"] and globe.calls == model == []


def test_yes_away_from_the_globe_goes_to_the_model(globe, model):  # noqa: F811
    ask("yes")
    assert len(model) == 1
