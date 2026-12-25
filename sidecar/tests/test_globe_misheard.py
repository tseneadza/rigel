"""Requests as speech-to-text wrote them in Tony's test on 2026-12-25, and what must not match."""
import pytest

from sidecar import brain, capitals, globe_intents, gods_eye, tool_brain
from sidecar.tests.test_globe_intents import VIEW, globe, ok  # noqa: F401 - globe is a fixture

ATLANTA = [{"id": "a1", "callsign": "N728AM", "lat": 33.6, "lon": -84.4}, {"id": "a2", "callsign": "FFT2899", "lat": 33.7, "lon": -84.3}]


@pytest.fixture(autouse=True)
def fresh():
    gods_eye.forget()
    yield
    gods_eye.forget()


@pytest.fixture
def places(globe, monkeypatch):  # noqa: F811
    """A globe that knows only real spellings, with one flight over Accra."""
    real = gods_eye._call_bridge

    def bridge(tool, arguments, base=None):
        place = (arguments.get("area") or {}).get("place")
        if place and place not in ("Accra, Ghana", "Atlanta", "Lagos"):
            globe.calls.append((tool, arguments))
            return {"ok": False, "tool": tool, "data": None,
                    "error": f'No place matched "{place}"; try a more specific name or a bbox'}
        return real(tool, arguments, base)
    monkeypatch.setattr(gods_eye, "_call_bridge", bridge)
    globe.replies["aircraft_in_area"] = ok("aircraft_in_area", {
        "view": VIEW, "total": 1, "returned": 1, "rows": [{"id": "b1", "callsign": "GHA101", "lat": 5.6, "lon": -0.2}]})
    return globe


def looked_for(globe):  # noqa: F811
    return [a["area"]["place"] for t, a in globe.calls if t == "aircraft_in_area" and "place" in a.get("area", {})]


# ── places ────────────────────────────────────────────────────────────────

def test_a_misheard_capital_is_found(places):
    answer = brain._gods_eye_answer("Tell me flight's over a craw ganna.")
    assert looked_for(places) == ["Accra, Ghana"]
    assert "Accra, Ghana" in answer["reply"] and "GHA101" in answer["reply"]


def test_try_again_with_the_place_repeats_the_request(places):
    gods_eye.remember("find_aircraft", {"rows": ATLANTA[1:]})
    brain._gods_eye_answer("Tell me flights over blurbville")
    places.calls.clear()
    answer = brain._gods_eye_answer("Use God's Eye View and try again, Accra Gana.")
    assert looked_for(places) == ["Accra, Ghana"]
    assert "GHA101" in answer["reply"] and "FFT2899" not in answer["reply"] and answer["commands"]


def test_try_again_during_the_conversation(places):
    assert brain._gods_eye_answer("try again, Lagos") is None   # nothing to repeat
    brain._gods_eye_answer("what's flying over Atlanta")
    assert brain._gods_eye_answer("try again, Lagos") is None   # the subject was something else
    gods_eye.set_topic(True)
    places.calls.clear()
    brain._gods_eye_answer("Try again with Lagos")
    brain._gods_eye_answer("try again")
    assert looked_for(places) == ["Lagos", "Lagos"]
    assert brain._gods_eye_answer("try again tomorrow") is None


def test_an_unknown_place_never_leaves_an_old_flight_behind(places):
    gods_eye.remember("find_aircraft", {"rows": ATLANTA[1:]})
    answer = brain._gods_eye_answer("flights over blurbville")
    assert answer["reply"].startswith("I couldn't find a place called blurbville.")
    assert answer["cards"] == [] and "unknown_place" not in answer
    assert "found nothing" in brain._gods_eye_answer("show those on the globe")["reply"]


@pytest.mark.parametrize("heard, meant", [
    ("a craw ganna", "Accra, Ghana"), ("Accra Gana", "Accra, Ghana"), ("nairobi kenia", "Nairobi, Kenya"),
    ("the weekend", None), ("two weekend", None), ("Atlanta", None), ("a car", None), ("New York", None)])
def test_capitals_by_sound(heard, meant):
    assert capitals.sounds_like(heard) == meant


@pytest.mark.parametrize("text", ["any flights over the weekend", "tell me flights over a weekend", "flights over a budget"])
def test_other_words_are_not_places(places, text):
    assert brain._gods_eye_answer(text) is None and places.calls == []


def test_every_capital_sounds_like_itself():
    names = [p for line in capitals._CAPITALS.strip().split("\n") for p in line.split("|")]
    assert [n for n in names if len(capitals._consonants(n)) >= 4 and capitals.sounds_like(n) != n] == []


# ── flights ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Track in 728 AM.", "track in 7:28 a.m.", "follow and 728 AM", "track 728 AM", "track flight in 728 AM",
    "Take me to the cockpit view of flight in 728 AM."])
def test_tail_number_heard_as_a_time(globe, text):  # noqa: F811
    gods_eye.remember("aircraft_in_area", {"rows": ATLANTA})
    globe.replies["find_aircraft"] = ok("find_aircraft", {"total": 1, "returned": 1, "rows": ATLANTA[:1]})
    answer = brain._gods_eye_answer(text)
    assert globe.calls[0] == ("find_aircraft", {"callsign": "N728AM"})
    assert "N728AM" in answer["reply"] and globe.calls[-1][1]["follow"]["id"] == "a1"


def test_asks_which_flight_unless_exactly_one_matches(globe):  # noqa: F811
    assert "none of the flights I last listed" in brain._gods_eye_answer("track in 728 AM")["reply"]
    gods_eye.remember("aircraft_in_area", {"rows": [*ATLANTA, {"id": "a3", "callsign": "C728AM", "lat": 33, "lon": -84}]})
    assert "N728AM or C728AM" in brain._gods_eye_answer("track in 728 AM")["reply"]
    assert "Which flight?" in brain._gods_eye_answer("take me to the cockpit view of flight in 728 AM")["reply"]
    assert globe.calls == []


@pytest.mark.parametrize("text", [
    "track 5", "find in 10 AM", "show me 728", "track in 5 minutes", "where is 1480", "track DAL 14 packages", "track in 10 am"])
def test_other_numbers_are_not_flights(globe, text):  # noqa: F811
    gods_eye.remember("aircraft_in_area", {"rows": ATLANTA})
    answer = brain._gods_eye_answer(text)
    assert globe.calls == [] and (answer is None or "Which flight?" in answer["reply"])


def test_tell_me_the_aircraft_on_the_globe(globe):  # noqa: F811
    answer = brain._gods_eye_answer("Tell me, the aircraft and God's Eye View. On the globe.")
    assert globe.calls[-1][1]["layers"] == ["flights"] and answer["commands"]


# ── the model may not answer with an earlier flight ───────────────────────

@pytest.mark.parametrize("asked, allowed", [
    ("Use God's Eye View and try again, Accra Gana.", False), ("tell me about flights in Ghana", False),
    ("where is Frontier 2899 going", True), ("how high is FFT 2899", True), ("where is that one going", True)])
def test_model_cannot_look_up_a_flight_nobody_named(globe, monkeypatch, asked, allowed):  # noqa: F811
    monkeypatch.setattr(gods_eye, "catalog", lambda: {n: {"description": "", "input_schema": {}} for n in ("find_aircraft", "aircraft_in_area")})
    for arguments in ({"callsign": "FFT2899"}, {"icao24": "a2"}):
        gods_eye.remember("aircraft_in_area", {"rows": ATLANTA})
        globe.calls.clear()
        runner = tool_brain._Runner(None, asked)
        text, is_error = runner.run("gods_eye_call", {"tool": "find_aircraft", "arguments": arguments})
        assert is_error != allowed and bool(globe.calls) == allowed
        assert allowed or ("earlier answer" in text and runner.cards == [])


def test_model_may_look_up_a_flight_it_just_found(globe, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gods_eye, "catalog", lambda: {n: {"description": "", "input_schema": {}} for n in ("find_aircraft", "aircraft_in_area")})
    runner = tool_brain._Runner(None, "what is flying in Ghana")
    runner.run("gods_eye_call", {"tool": "aircraft_in_area", "arguments": {"area": {"place": "Ghana"}}})
    assert not runner.run("gods_eye_call", {"tool": "find_aircraft", "arguments": {"callsign": "GHA101"}})[1]


# ── the globe's place search finds something for any name ─────────────────

ITALY = "Via Acciaioli, Villaggio Galattico, Comacchio, Emilia-Romagna, Italia"   # what it found for "Accra Gana"


@pytest.fixture
def wrong_place(globe, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gods_eye, "_ACCEPTED", set())
    for tool in ("aircraft_in_area", "get_earthquakes", "vessels_in_area"):
        globe.replies[tool] = ok(tool, {"view": VIEW, "total": 1, "rows": [{"id": "i1", "callsign": "ITY1", "lat": 44.7, "lon": 12.2}]},
                                 f"1 aircraft in {ITALY}; most by airline: ITY 1.")
    globe.replies[gods_eye.SHOW_TOOL] = ok(gods_eye.SHOW_TOOL, {"url": "http://127.0.0.1:9/", "view": VIEW},
                                           f"Open {ITALY} in God's Eye View: http://127.0.0.1:9/")
    monkeypatch.setattr(gods_eye, "_VIEW", None)
    return globe


@pytest.mark.parametrize("text", [
    "flights over Accra Gana", "what ships are near Accra Gana", "quakes near Acra Ghana", "take me to Accra Gana on the globe",
    "what satellites are above Accra, Gana", "take me to street level in Accra Gana", "air quality in Accra Gana"])
def test_every_route_spells_a_capital_right(globe, text):  # noqa: F811
    brain._gods_eye_answer(text)
    arguments = globe.calls[0][1]
    assert (arguments.get("area") or arguments["location"]) == {"place": "Accra, Ghana"}


def test_the_model_gets_the_right_spelling_too(globe, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gods_eye, "catalog", lambda: {"aircraft_in_area": {"description": "", "input_schema": {}}})
    tool_brain._Runner(None, "x").run("gods_eye_call", {"tool": "aircraft_in_area", "arguments": {"area": {"place": "Accra Gana"}}})
    assert globe.calls[0][1]["area"]["place"] == "Accra, Ghana"


@pytest.mark.parametrize("text", [
    "flights over Akrapong", "quakes near Akrapong", "take me to Akrapong on the globe", "take me to street level in Akrapong"])
def test_a_place_that_does_not_fit_is_not_answered(wrong_place, text):
    gods_eye.remember("find_aircraft", {"rows": ATLANTA[1:]})
    answer = brain._gods_eye_answer(text)
    assert answer["reply"].startswith("I'm not sure I have the right place. For Akrapong, the globe found Via Acciaioli, Villaggio Galattico, Comacchio.")
    assert answer["cards"] == answer["commands"] == [] and set(answer) == {"reply", "cards", "commands"}
    assert gods_eye.last() is None and gods_eye.current_view() is None and len(wrong_place.calls) == 1


def test_yes_takes_the_place_that_was_found(wrong_place):
    brain._gods_eye_answer("flights over Akrapong")
    gods_eye.set_topic(True)
    assert "ITY1" in brain._gods_eye_answer("Yes, that's it.")["reply"]
    assert "ITY1" in brain._gods_eye_answer("flights over Akrapong")["reply"]   # not asked twice
    assert brain._gods_eye_answer("yes")["reply"] == globe_intents.NOTHING_ASKED


def test_yes_later_is_not_about_the_place(wrong_place):
    brain._gods_eye_answer("flights over Akrapong")
    gods_eye.set_topic(True)
    assert brain._gods_eye_answer("tell me a joke") is None
    assert brain._gods_eye_answer("yes") is None


def test_the_model_is_not_given_the_wrong_place(wrong_place, monkeypatch):
    monkeypatch.setattr(gods_eye, "catalog", lambda: {"aircraft_in_area": {"description": "", "input_schema": {}}})
    runner = tool_brain._Runner(None, "x")
    text, is_error = runner.run("gods_eye_call", {"tool": "aircraft_in_area", "arguments": {"area": {"place": "Akrapong"}}})
    assert is_error and "Comacchio" in text and "ITY1" not in text and runner.cards == []


@pytest.mark.parametrize("name, found, fits", [
    ("Accra Gana", ITALY, False), ("Akrapong", ITALY, False), ("Atlanta", "Atlanta, Georgia, United States", True),
    ("Rome", "Roma, Lazio, Italia", True), ("Munich", "M\u00fcnchen, Bayern, Deutschland", True),
    ("O'Hare", "O'Hare International Airport, Chicago, Illinois", True), ("St. Louis", "Saint Louis, Missouri, United States", True),
    ("Kyoto", "\u4eac\u90fd\u5e02, \u4eac\u90fd\u5e9c, \u65e5\u672c", True), ("NYC", "New York, United States", True),
    ("Las Vegas", "Paradise, Nevada, United States", False)])
def test_whether_a_place_fits_its_name(name, found, fits):
    assert gods_eye._fits(name, found) == fits


@pytest.mark.parametrize("name", ["Vienna", "Germany", "Vienna, Austria"])
def test_english_names_of_capitals_and_countries_are_trusted(name):
    assert gods_eye._another_place({"area": {"place": name}}, "3 aircraft in Wien, \u00d6sterreich.") is None


@pytest.mark.parametrize("summary", [   # as the globe on the Mac writes them
    f"0 aircraft in {ITALY}.", f"0 earthquakes of M2.5+ in the last 24 hours in {ITALY}.", f"Open {ITALY} in God's Eye View: http://x/"])
def test_the_place_is_read_out_of_the_globes_sentence(summary):
    assert gods_eye._another_place({"area": {"place": "Akrapong"}}, summary) == "Via Acciaioli, Villaggio Galattico, Comacchio"
    assert gods_eye._another_place({"area": {"place": "Akrapong"}}, "Nothing found.") is None
