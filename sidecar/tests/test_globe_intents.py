"""Globe requests recognized in code: what matches, what must not, and what Rigel says."""
import pytest

from sidecar import brain, globe_intents, gods_eye

URL = "http://127.0.0.1:9/#v=2"
VIEW = {"camera": {"lat": 33.75, "lon": -84.39, "altitude_m": 145455, "heading_deg": 0, "pitch_deg": -90},
        "layers": ["flights"], "style": None, "map": None, "follow": None, "annotations": [], "street_level": None}


def ok(tool, data, summary="", **more):
    return {"ok": True, "tool": tool, "data": data, "summary": summary, "error": None, "image": None, **more}


@pytest.fixture
def globe(monkeypatch):
    """Records calls and answers them; `replies` overrides one tool's answer."""
    calls, replies = [], {}

    def bridge(tool, arguments, base=None):
        calls.append((tool, arguments))
        if tool in replies:
            return replies[tool]
        if tool == gods_eye.SHOW_TOOL:
            view = {**VIEW, "layers": [], **(arguments.get("view") or {})}
            view.update({k: arguments[k] for k in ("layers", "style", "map", "camera") if k in arguments})
            return ok(tool, {"url": URL, "view": view})
        return ok(tool, {"view": VIEW, "total": 0, "returned": 0, "rows": []}, "Nothing found.")
    monkeypatch.setattr(gods_eye, "_call_bridge", bridge)
    bridge.calls, bridge.replies = calls, replies
    return bridge


def asked(globe, text):
    """The first tool call a sentence leads to, or None when it's left to the model."""
    globe.calls.clear()
    answer = brain._gods_eye_answer(text)
    assert (answer is None) == (not globe.calls), text
    return globe.calls[0] if globe.calls else None


# ── wordings that must match ───────────────────────────────────────────────

@pytest.mark.parametrize("text, place", [
    ("what's flying over Atlanta", "Atlanta"),
    ("What\u2019s flying over Atlanta right now?", "Atlanta"),
    ("Rigel, what is currently flying near the Grand Canyon?", "Grand Canyon"),
    ("hey rigel can you tell me what planes are over Denver, please", "Denver"),
    ("what flights are over St. Louis", "St. Louis"),
    ("which aircraft are flying above New York City", "New York City"),
    ("which airlines are flying over Atlanta?", "Atlanta"),
    ("show me the planes near Winston-Salem", "Winston-Salem"),
    ("show me flights over São Paulo", "São Paulo"),
    ("are there any planes over Chicago today", "Chicago"),
    ("is anything flying over Reno", "Reno"),
    ("how many planes are in the air over Texas", "Texas"),
    ("what's in the sky above Boston", "Boston"),
    ("planes near O'Hare", "O'Hare"),
    ("air traffic over London", "London"),
    ("what planes are over Trinidad and Tobago", "Trinidad and Tobago"),
])
def test_flight_wordings(globe, text, place):
    tool, arguments = asked(globe, text)
    assert tool == "aircraft_in_area" and arguments["area"] == {"place": place}


@pytest.mark.parametrize("text, tool, arguments", [
    ("any military aircraft near Taiwan", "aircraft_in_area", {"area": {"place": "Taiwan"}, "military": True}),
    ("what ships are near Rotterdam", "vessels_in_area", {"area": {"place": "Rotterdam"}}),
    ("show me the ships in the Strait of Hormuz", "vessels_in_area", {"area": {"place": "Strait of Hormuz"}}),
    ("any oil tankers off the coast of Texas?", "vessels_in_area", {"area": {"place": "Texas"}, "type": "tanker"}),
    ("cruise ships near Miami", "vessels_in_area", {"area": {"place": "Miami"}, "type": "passenger"}),
    ("find the ship Ever Given", "find_vessel", {"name": "Ever Given"}),
    ("what satellites are above Atlanta", "satellites_overhead", {"location": {"place": "Atlanta"}, "group": "visual"}),
    ("are there any Starlink satellites over Denver", "satellites_overhead", {"group": "starlink"}),
    ("when is the next ISS pass over Atlanta", "next_satellite_pass", {"location": {"place": "Atlanta"}}),
    ("when will the space station pass over Tulsa?", "next_satellite_pass", {"location": {"place": "Tulsa"}}),
    ("when can I see the ISS from Atlanta", "next_satellite_pass", {"visible_only": True}),
    ("any quakes near Tokyo?", "get_earthquakes", {"area": {"place": "Tokyo"}}),
    ("what's the quake picture near Tokyo?", "get_earthquakes", {"area": {"place": "Tokyo"}}),
    ("have there been any earthquakes in Chile today", "get_earthquakes", {"area": {"place": "Chile"}}),
    ("are there any wildfires in California", "get_active_fires", {"area": {"place": "California"}}),
    ("what's the air quality like in Delhi", "get_air_quality", {"area": {"place": "Delhi"}}),
    ("are there any hurricanes right now", "get_cyclones", {}),
    ("what typhoons are active", "get_cyclones", {}),
    ("show me recent rocket launches", "get_recent_launches", {}),
    ("what rockets launched recently", "get_recent_launches", {}),
    ("how's the traffic in Atlanta", "get_traffic_flow", {"area": {"place": "Atlanta"}}),
    ("traffic cameras in Austin", "find_cctv_cameras", {"area": {"place": "Austin"}}),
    ("license plate readers near Decatur", "find_alpr_cameras", {"area": {"place": "Decatur"}}),
    ("find data centers near Ashburn", "find_infrastructure", {"kind": "datacenters"}),
    ("dams in Tennessee", "find_infrastructure", {"kind": "dams"}),
    ("military bases near San Diego", "find_military_installations", {"area": {"place": "San Diego"}}),
    ("undersea cables near Marseille", "find_submarine_cables", {"area": {"place": "Marseille"}}),
    ("military activity around Taiwan", "military_awareness", {"location": {"place": "Taiwan"}}),
    ("is there any GPS jamming near Kaliningrad", "get_gnss_integrity", {"location": {"place": "Kaliningrad"}}),
    ("show me the radar over Georgia", "get_weather_map", {"map": "radar"}),
    ("latest satellite image of Dubai", "get_recent_imagery", {"area": {"place": "Dubai"}}),
    ("give me a situation brief for Seattle", "situation_brief", {"area": {"place": "Seattle"}}),
    ("where is Delta 1480", "find_aircraft", {"callsign": "DAL1480"}),
    ("track flight UAL123", "find_aircraft", {"callsign": "UAL123"}),
    ("take me to Tokyo on the globe", gods_eye.SHOW_TOOL, {"area": {"place": "Tokyo"}}),
    ("move the globe to the Eiffel Tower", gods_eye.SHOW_TOOL, {"area": {"place": "Eiffel Tower"}}),
    ("show me Paris on the God's Eye View globe", gods_eye.SHOW_TOOL, {"area": {"place": "Paris"}}),
    ("follow the ISS", gods_eye.SHOW_TOOL, {"follow": {"kind": "satellite", "id": "25544"}}),
    ("turn on the satellites layer", gods_eye.SHOW_TOOL, {"layers": ["satellites"]}),
    ("show flights and ships on the globe", gods_eye.SHOW_TOOL, {"layers": ["flights", "ais-live-vessels"]}),
    ("switch the globe to night vision", gods_eye.SHOW_TOOL, {"style": "surveillance"}),
])
def test_other_globe_wordings(globe, text, tool, arguments):
    called, sent = asked(globe, text)
    assert called == tool
    assert arguments.items() <= sent.items()


# ── wordings that must not ─────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    # flights and places in ordinary questions
    "find me cheap flights to Atlanta", "show me flights from Atlanta to Boston", "book a flight near Christmas",
    "show me flights over Christmas", "any flights over the weekend", "planes over 30,000 feet",
    "what's the capital of Georgia", "why do planes fly over Greenland", "how do planes stay in the air over the ocean",
    "what was flying over Atlanta yesterday", "what's flying over Atlanta tomorrow", "were there planes over Hiroshima",
    "what's flying over Atlanta and what's the weather there", "what's flying over my house", "what's flying over me",
    "what's flying over there", "is it safe to fly over Ukraine", "what airlines are near Atlanta",
    "tell me about planes", "what planes are best for beginners", "I saw a plane over Atlanta",
    "remind me to check flights over Atlanta", "add planes over Atlanta to my notes", "don't show me planes over Atlanta",
    # ships, satellites, hazards
    "what ships are in the navy", "ships in a bottle", "who built the ships in the Spanish Armada",
    "how do satellites stay above Earth", "what is a satellite", "when was the ISS launched", "what is the ISS",
    "what causes earthquakes in California", "how do I put out a fire in my kitchen", "fires in history",
    "what is a typhoon", "typhoons", "tell me about hurricanes", "hurricane Katrina",
    "how's traffic on my website", "what's the weather in Atlanta", "any quakes in the last 24 hours",
    # apps and settings on this Mac
    "turn on the radio", "turn on dark mode", "turn off the lights", "hide the dock", "show me the news",
    "go to my downloads folder", "take me to settings", "zoom in", "fly to Paris", "track my package", "track 1Z999AA10123456784", "find abc123", "track order 5521",
    "show me Safari", "find budget.xlsx", "where is my phone", "reset", "switch to normal mode",
    "show me the weather on the globe", "show those Delta flights on the globe", "find abc 123", "open Safari",
    "where is Paris", "turn on the toaster layer", "close the globe",
])
def test_ordinary_requests_are_left_to_the_model(globe, text):
    assert asked(globe, text) is None


# ── what Rigel says and does ───────────────────────────────────────────────

FOUND = {"view": VIEW, "total": 7, "returned": 2, "truncated": True, "source": "OpenSky Network",
         "rows": [{"id": "ac06f5", "callsign": "UAL2081", "lat": 33.64, "lon": -84.44},
                  {"id": "a8bc34", "callsign": "FFT1450", "lat": 33.65, "lon": -84.28}],
         "breakdown": {"field": "airline", "groups": [{"value": "FFT", "count": 3}, {"value": "UAL", "count": 1}]}}


def test_flights_are_answered_then_shown_without_a_model(globe, monkeypatch):
    monkeypatch.setattr(gods_eye, "split_by_feed", lambda result: (result["rows"], [], []))
    globe.replies["aircraft_in_area"] = ok("aircraft_in_area", FOUND)
    llm = {"provider": "ollama", "ollama_model": "m", "ollama_host": "http://127.0.0.1:9"}
    out = brain.respond_with_tools("which airlines are flying over Atlanta?", llm, {"enabled": True})
    assert out["reply"] == ("7 aircraft over Atlanta right now. Nearest: UAL2081 and FFT1450. "
                            "By airline: Frontier 3, United 1.")
    assert out["commands"] == [] and out["cards"][0]["headline"] == "2 of 7"
    out = brain.respond_with_tools("show me those on the globe", llm, {"enabled": True})
    assert out["commands"] == [{"action": "open_globe", "args": {"url": URL}}]


def test_small_city_says_how_far_out_it_looked(globe, monkeypatch):
    def bridge(tool, arguments, base=None):
        near = "place" in arguments["area"]
        return ok(tool, {**FOUND, "view": {"camera": {**VIEW["camera"], "altitude_m": 38048}}} if near else FOUND)
    monkeypatch.setattr(gods_eye, "_call_bridge", bridge)
    assert globe_intents.answer("what's flying over Atlanta")["reply"].startswith("7 aircraft within 50 miles of Atlanta")


def test_naming_the_globe_opens_the_results_on_it(globe):
    globe.replies["aircraft_in_area"] = ok("aircraft_in_area", FOUND)
    answer = globe_intents.answer("show me planes near Atlanta on the globe")
    assert answer["reply"].endswith("It's on the globe.") and answer["commands"][0]["args"] == {"url": URL}


def test_results_without_coordinates_can_still_be_shown(globe):
    gods_eye.remember("aircraft_in_area", FOUND)
    globe.replies["satellites_overhead"] = ok("satellites_overhead", {
        "view": {**VIEW, "layers": ["satellites"]}, "total": 1, "returned": 1, "rows": [{"name": "HST", "norad": 20580}]})
    assert globe_intents.answer("what satellites are above Atlanta")["reply"] == \
        "1 bright satellite is above Atlanta right now. Highest: HST."
    shown = gods_eye.show_last()   # the satellites, not the flights before them
    assert globe.calls[-1][1]["view"]["layers"] == ["satellites"] and shown["ok"]


def test_layers_add_up_and_come_off_where_the_globe_is(globe):
    globe_intents.answer("take me to Tokyo on the globe")
    globe_intents.answer("turn on the flights layer")
    globe_intents.answer("show ships on the globe")
    assert gods_eye.current_view()["layers"] == ["flights", "ais-live-vessels"]
    globe_intents.answer("turn off the flights layer")
    assert gods_eye.current_view()["layers"] == ["ais-live-vessels"]
    assert "haven't turned on" in globe_intents.answer("hide the wind layer")["reply"]
    globe_intents.answer("turn off all the layers on the globe")
    assert gods_eye.current_view()["layers"] == []


def test_turning_layers_off_stops_following(globe):
    globe.replies["find_aircraft"] = ok("find_aircraft", {"total": 1, "returned": 1, "rows": [FOUND["rows"][0]]})
    globe_intents.answer("track United 2081")
    gods_eye._VIEW = {**gods_eye.current_view(), "follow": {"kind": "aircraft", "id": "ac06f5"}}
    globe_intents.answer("turn off all the layers on the globe")
    assert globe.calls[-1][1] == {"view": {**gods_eye.current_view(), "layers": ["flights"], "follow": None}, "layers": []}


def test_a_city_found_as_a_point_is_not_shown_from_rooftop_height(globe):
    low = {**VIEW, "camera": {**VIEW["camera"], "altitude_m": 500}}
    globe.replies[gods_eye.SHOW_TOOL] = ok(gods_eye.SHOW_TOOL, {"url": URL, "view": low})
    globe_intents.answer("take me to Tokyo on the globe")
    assert globe.calls[-1][1]["camera"]["altitude_m"] == globe_intents.MIN_PLACE_ALTITUDE_M


def test_zoom_uses_the_last_view(globe):
    assert "where to look" in globe_intents.answer("zoom in on the globe")["reply"]
    globe_intents.answer("take me to Tokyo on the globe")
    globe_intents.answer("zoom the globe out")
    assert globe.calls[-1][1]["camera"]["altitude_m"] == round(145455 * 2.5)


def test_tracking_a_flight_follows_it(globe):
    globe.replies["find_aircraft"] = ok("find_aircraft", {"total": 1, "returned": 1, "rows": [FOUND["rows"][0]]})
    answer = globe_intents.answer("track United 2081")
    assert globe.calls[-1][1]["follow"] == {"kind": "aircraft", "id": "ac06f5"}
    assert answer["commands"] and answer["cards"][0]["rows"][0]["label"] == "UAL2081"
    globe.replies["find_aircraft"] = ok("find_aircraft", {"total": 0, "rows": []})
    assert "isn't in the live flight feed" in globe_intents.answer("track United 9")["reply"]


@pytest.mark.parametrize("text, callsign", [
    ("Track CAL5345", "CAL5345"), ("follow cal5345", "CAL5345"), ("track BAW27K", "BAW27K"), ("track N883AE", "N883AE"),
    ("track flight CAL5345 on the globe", "CAL5345")])
def test_any_callsign_can_be_tracked(globe, text, callsign):
    globe.replies["find_aircraft"] = ok("find_aircraft", {"total": 1, "returned": 1, "rows": [
        {"id": "899123", "callsign": callsign, "lat": 33.6, "lon": -84.4}]})
    answer = globe_intents.answer(text)
    assert globe.calls[0] == ("find_aircraft", {"callsign": callsign})
    assert answer["reply"] == f"Following {callsign} on the globe."


def test_a_listed_callsign_is_known_however_it_is_said(globe):
    rows = [{"id": "899123", "callsign": "CAL5345 ", "lat": 33.6, "lon": -84.4}, {"id": "a1", "callsign": "GOLD7", "lat": 33, "lon": -84}]
    assert globe_intents.answer("where is gold 7") is None   # nothing listed yet, so it could be anything
    for text, callsign in (("track CAL 5345", "CAL5345"), ("where is gold 7", "GOLD7")):
        gods_eye.remember("aircraft_in_area", {"rows": rows})
        globe.calls.clear()
        globe_intents.answer(text)
        assert globe.calls[0] == ("find_aircraft", {"callsign": callsign})


def test_missing_keys_are_explained(globe):
    def fails(tool, error):
        globe.replies[tool] = {"ok": False, "tool": tool, "data": None, "error": error}
    fails("vessels_in_area", "The tool failed; try again later")
    assert "AISStream key" in globe_intents.answer("ships near Miami")["reply"]
    fails("get_active_fires", "Fire detections need a NASA FIRMS key configured for this server")
    globe_intents.answer("wildfires in California")
    assert globe.calls[-1][0] == "get_fire_perimeters"   # needs no key


def test_questions_other_tools_can_answer_go_on_to_the_model(globe):
    globe.replies["get_air_quality"] = {"ok": False, "tool": "get_air_quality", "data": None, "error": "needs its API key"}
    assert globe_intents.answer("air quality in Delhi") is None
    assert "needs its API key" in globe_intents.answer("show me the air quality in Delhi on the globe")["reply"]


def test_times_are_local(monkeypatch):
    import time
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        # The pass the Mac's globe gave for Atlanta on 2026-12-24: 13:30 UTC is 8:30 AM Eastern.
        assert "8:30 AM" in globe_intents._local_times("ISS (ZARYA) next rises over Atlanta at 2026-12-24T13:30:16.114Z")
        assert globe_intents._local_times("rises at 2020-12-24T13:30:16.114Z in the NNW") == \
            "rises at 8:30 AM on December 24 in the NNW"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_every_tool_and_layer_named_here_exists_on_the_globe():
    """Against the catalog read from the globe on 2026-12-24."""
    layers = set("""air-quality ais-live-vessels alpr-cameras bikeshare cctv drone-airspace earthquakes fire-perimeters flights
        gnss-integrity local-dams local-datacenters local-firms military military-installations radio rail rocket-launches satellites
        sea-marks shipwrecks ski-pistes telegeography-submarine-cables traffic transit weather-cyclones weather-lightning
        weather-radar weather-satellite wildlife-sightings wind""".split())
    assert set(globe_intents._LAYER_WORDS) == layers
