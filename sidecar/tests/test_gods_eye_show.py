"""The globe's full tool list, "show those on the globe", and its cards."""
import json
from types import SimpleNamespace

import pytest
from mcp import types

from sidecar import brain, gods_eye, llm_providers, tool_brain, toolbox_client

FLIGHTS = {
    "view": {"camera": {"lat": 33.75, "lon": -84.39, "altitude_m": 38048}, "layers": ["flights"]},
    "total": 3, "returned": 3, "truncated": False,
    "rows": [
        {"id": "ad479d", "callsign": "DAL1480", "lat": 33.65, "lon": -84.42, "altitude_m": 366, "on_ground": True},
        {"id": "a8f9a3", "callsign": "EDV4989", "lat": 33.65, "lon": -84.54, "altitude_m": 892, "distance_km": 18.1},
        {"id": "abc123", "callsign": "DAL507", "lat": 33.80, "lon": -84.30, "altitude_m": 3000},
    ],
    "breakdown": {"field": "airline", "groups": [{"value": "DAL", "count": 2}, {"value": "EDV", "count": 1}]},
    "source": "OpenSky Network", "observed_at": "2026-12-24T04:51:41.000Z",
}
SHOW_URL = "http://127.0.0.1:9/#v=2&lat=33.75"


def ok(tool, data, summary=""):
    return {"ok": True, "tool": tool, "data": data, "summary": summary, "error": None, "image": None}


@pytest.fixture
def globe(monkeypatch):
    """A globe whose live feed no longer has DAL507."""
    calls = []

    def call_tool(tool, arguments=None, base=None):
        calls.append((tool, arguments))
        if tool == gods_eye.SHOW_TOOL:
            return ok(tool, {"url": SHOW_URL})
        if tool == "aircraft_in_area":
            return ok(tool, {"rows": FLIGHTS["rows"][:1]})
        if tool == "find_aircraft":   # EDV4989 flew out of the area but is still up
            return ok(tool, {"rows": [{"id": "a8f9a3"}] if arguments["icao24"] == "a8f9a3" else []})
        raise AssertionError(tool)

    monkeypatch.setattr(gods_eye, "call_tool", call_tool)
    return calls


def tool(name, read_only=True, meta=None):
    return SimpleNamespace(name=name, description=f"{name} does it. More.", input_schema={"type": "object"},
                           annotations=SimpleNamespace(read_only_hint=read_only), meta=meta)


# ── results from the MCP library Rigel actually installs ───────────────────

def test_errors_from_the_installed_mcp_library_are_errors(monkeypatch):
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (True, "HTTP 200"))

    async def call(tool, args, base):
        return types.CallToolResult(content=[types.TextContent(type="text", text="bad layer")],
                                    structured_content={"error": "invalid_arguments"}, is_error=True)
    monkeypatch.setattr(gods_eye, "_call_once", call)
    response = gods_eye.call_tool("aircraft_in_area", {})
    assert response["ok"] is False and response["error"] == "bad layer"


def test_picture_answers_reach_the_card():
    result = types.CallToolResult(content=[
        types.TextContent(type="text", text="Radar over Atlanta"),
        types.ImageContent(type="image", data="AAAA", mime_type="image/png")])
    payload = gods_eye._result_payload(result)
    assert payload["image"] == "data:image/png;base64,AAAA"
    card = gods_eye.to_card({"ok": True, "tool": "get_weather_map", **payload})
    assert card["image"] and card["headline"] == "Radar over Atlanta"


# ── the bridge's own tool list ─────────────────────────────────────────────

def test_catalog_offers_every_read_only_tool_and_is_cached(monkeypatch, tmp_path):
    script = tmp_path / "server" / "mcp" / "stdio.js"
    script.parent.mkdir(parents=True)
    script.write_text("")
    (tmp_path / "package.json").write_text("{}")
    monkeypatch.setenv("GODS_EYE_VIEW_DIR", str(tmp_path))
    started = []

    async def with_bridge(base, use):
        started.append(1)
        return SimpleNamespace(tools=[
            tool("find_vessel"), tool("brand_new_tool"), tool("delete_scene", read_only=False),
            tool("panel_request", meta={"ui": {"visibility": ["app"]}}),
            tool(gods_eye.SHOW_TOOL, meta={"ui": {"resourceUri": "ui://x"}})])
    monkeypatch.setattr(gods_eye, "_with_bridge", with_bridge)
    assert set(gods_eye.catalog()) == {"find_vessel", "brand_new_tool", gods_eye.SHOW_TOOL}
    gods_eye.catalog()
    assert len(started) == 1


def test_catalog_is_empty_without_a_bridge():
    assert gods_eye.catalog() == {}


def test_brain_gets_schemas_and_refuses_unlisted_tools(monkeypatch, globe):
    monkeypatch.setattr(gods_eye, "catalog", lambda: {
        "find_vessel": {"description": "Find ships. By name.", "input_schema": {"type": "object"}}})
    runner = tool_brain._Runner(None)
    assert "- find_vessel: Find ships" in runner.system()
    text, is_error = runner.run("gods_eye_tools", {"names": ["find_vessel", "nope"]})
    assert not is_error and list(json.loads(text)) == ["find_vessel"]
    text, is_error = runner.run("gods_eye_call", {"tool": "panel_request", "arguments": {}})
    assert is_error and globe == []


# ── "show those" ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Can you show me those airlines on the God's Eye View globe?", "show those on the globe",
    "Rigel, put them on the globe please", "show me all of these flights on God\u2019s Eye View"])
def test_show_those_opens_the_globe_and_lists_them(globe, text):
    gods_eye.remember("aircraft_in_area", FLIGHTS)
    answer = brain._gods_eye_answer(text)
    assert globe[0] == (gods_eye.SHOW_TOOL, {"view": FLIGHTS["view"]})
    assert answer["commands"] == [{"action": "open_globe", "args": {"url": SHOW_URL}}]
    card = answer["cards"][0]
    assert [r["label"] for r in card["rows"]] == ["DAL1480", "EDV4989"]
    assert card["missing"] == ["DAL507"]
    assert card["groups"] == []   # "DAL 2" would count the one that's gone
    assert "No longer in the globe's live feed: DAL507." in answer["reply"]


@pytest.mark.parametrize("text", [
    "show those Delta flights on the globe", "show those on the map", "don't show those on the globe"])
def test_other_requests_are_left_to_the_brain(globe, text):
    gods_eye.remember("aircraft_in_area", FLIGHTS)
    assert brain._gods_eye_answer(text) is None


def no_model(*args, **kwargs):
    raise AssertionError("this must not need the model")


@pytest.mark.parametrize("setup, reply", [
    (lambda: None, "don't have any results to show"),
    (lambda: gods_eye.remember("aircraft_in_area", {"total": 0, "rows": []}, "0 aircraft in Atlanta."),
     "found nothing, so there's nothing to show on the globe. 0 aircraft in Atlanta."),
])
def test_show_those_with_nothing_to_show_says_so_without_the_model(monkeypatch, globe, setup, reply):
    monkeypatch.setattr(llm_providers, "_ollama_request", no_model)
    setup()
    out = brain.respond_with_tools("show me those on the globe", LLM, {"enabled": True})
    assert reply in out["reply"]
    assert out["commands"] == [] and out["cards"] == [] and globe == []


def test_an_empty_search_replaces_the_one_before_it(globe):
    gods_eye.remember("aircraft_in_area", FLIGHTS)
    gods_eye.remember("get_earthquakes", {"total": 0, "rows": []}, "0 earthquakes.")
    assert gods_eye.last() is None
    assert "found nothing" in brain._gods_eye_answer("show those on the globe")["reply"]
    assert globe == []


def test_model_asking_for_the_last_result_is_told_there_is_none(globe):
    runner = tool_brain._Runner(None)
    text, _ = runner.run("gods_eye_show_last", {})
    assert "don't have any results" in text
    assert runner.cards == [] and not runner.open_globe


# ── aircraft around a place, not only inside its boundary ──────────────────

@pytest.fixture
def bridge(monkeypatch):
    """Answers a place name like the real globe did for Atlanta on 2026-12-24:
    nothing inside the city limits, aircraft around it."""
    calls, state = [], {"altitude_m": 38048, "wider_ok": True}

    def call(tool, arguments, base=None):
        calls.append(arguments)
        if "place" in arguments["area"]:
            return ok(tool, {"view": {"camera": {"lat": 33.7545, "lon": -84.3898,
                                                 "altitude_m": state["altitude_m"]}},
                             "total": 0, "rows": []}, "0 aircraft in the outline of Atlanta.")
        if not state["wider_ok"]:
            return {"ok": False, "tool": tool, "data": None, "error": "Flights HTTP 502"}
        return ok(tool, FLIGHTS, "3 aircraft.")
    monkeypatch.setattr(gods_eye, "_call_bridge", call)
    return calls, state


def test_aircraft_over_a_city_are_looked_for_around_it(bridge):
    calls, _ = bridge
    found = gods_eye.call_tool("aircraft_in_area", {"area": {"place": "Atlanta"}, "group_by": "airline"})
    assert calls[1] == {"area": {"lat": 33.7545, "lon": -84.3898, "radius_km": 80}, "group_by": "airline"}
    assert len(found["data"]["rows"]) == 3
    assert found["summary"] == "Searched within 80 km (50 miles) of Atlanta. 3 aircraft."


@pytest.mark.parametrize("tool, area, altitude", [
    ("aircraft_in_area", {"place": "Taiwan"}, 700_000),        # already bigger than 80 km
    ("get_earthquakes", {"place": "California"}, 1_100_000),
    ("find_infrastructure", {"place": "Atlanta"}, 38048),      # a city's own limits are fine for these
    (gods_eye.SHOW_TOOL, {"place": "Tokyo"}, 500),             # moving the globe, not a search
    ("aircraft_in_area", {"lat": 33.6, "lon": -84.4, "radius_km": 5}, 38048),   # the size was given
])
def test_other_searches_keep_their_area(bridge, tool, area, altitude):
    calls, state = bridge
    state["altitude_m"] = altitude
    gods_eye.call_tool(tool, {"area": area})
    assert calls == [{"area": area}]


@pytest.mark.parametrize("tool, altitude, radius, miles", [
    ("get_earthquakes", 500, 300, 190),      # Tokyo is a point: a 4.8 quake 40 km away was reported as none
    ("get_active_fires", 38048, 80, 50), ("get_cyclones", 38048, 1000, 620), ("find_infrastructure", 500, 15, 9)])
def test_near_a_small_place_reaches_beyond_it(bridge, tool, altitude, radius, miles):
    calls, state = bridge
    state["altitude_m"] = altitude
    found = gods_eye.call_tool(tool, {"area": {"place": "Tokyo"}})
    assert calls[1]["area"]["radius_km"] == radius
    assert f"({miles} miles) of Tokyo" in found["summary"] and found["within_miles"] == miles


def test_first_answer_stands_when_the_wider_search_fails(bridge):
    bridge[1]["wider_ok"] = False
    found = gods_eye.call_tool("aircraft_in_area", {"area": {"place": "Atlanta"}})
    assert found["ok"] and found["data"]["rows"] == []


# ── the globe is a window, not an app ──────────────────────────────────────

@pytest.mark.parametrize("target, action", [
    ("God's Eye View", "open_globe"), ("God\u2019s Eye View globe", "open_globe"), ("Gods Eye View.app", "open_globe"),
    ("Google Earth", "open_app")])
def test_opening_the_globe_as_an_app_opens_its_window(monkeypatch, target, action):
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (True, "HTTP 200"))
    script(monkeypatch, [("respond", {"reply": "Opening it.", "commands": [
        {"action": "open_app", "args": {"target": target}}]})])
    out = brain.respond_with_tools("get that planet thing up", LLM, {"enabled": False})
    assert [c["action"] for c in out["commands"]] == [action]


def test_offline_globe_keeps_the_results():
    gods_eye.remember("aircraft_in_area", FLIGHTS)
    answer = brain._gods_eye_answer("show those on the globe")
    assert "Globe offline" in answer["reply"] and "launchctl kickstart" in answer["reply"]
    assert answer["commands"] == [] and answer["cards"][0]["status"] == "offline"
    assert len(gods_eye.last()["rows"]) == 3


def test_unreadable_feed_is_said_not_counted_as_missing(monkeypatch):
    monkeypatch.setattr(gods_eye, "call_tool", lambda t, a=None, base=None: ok(t, {"url": SHOW_URL})
                        if t == gods_eye.SHOW_TOOL else {"ok": False, "tool": t, "data": None, "error": "HTTP 502"})
    gods_eye.remember("aircraft_in_area", FLIGHTS)
    shown = gods_eye.show_last()
    assert shown["card"]["missing"] == [] and len(shown["card"]["rows"]) == 3
    assert "couldn't check" in shown["text"]


def test_any_located_result_works_not_only_flights(globe):
    gods_eye.remember("maps.search", {"results": {"items": [
        {"name": "Cafe A", "latitude": 33.70, "longitude": -84.40},
        {"name": "Cafe B", "latitude": 33.80, "longitude": -84.30}, {"name": "No place"}]}})
    shown = gods_eye.show_last()
    [(name, args)] = globe   # no aircraft lookups for cafes
    assert name == gods_eye.SHOW_TOOL and "layers" not in args
    assert args["area"]["lat"] == pytest.approx(33.75) and args["area"]["radius_km"] >= 10
    assert [r["label"] for r in shown["card"]["rows"]] == ["Cafe A", "Cafe B"]


def test_results_either_side_of_the_date_line_stay_together():
    area = gods_eye._area_around([{"lat": -17, "lon": 179}, {"lat": -17, "lon": -179}])
    assert abs(area["lon"]) == pytest.approx(180, abs=0.1) and area["radius_km"] < 200


def test_ships_are_not_aircraft():
    assert not gods_eye._is_aircraft({"rows": [{"callsign": "WDC1", "mmsi": "366"}]})


def test_only_results_with_places_are_kept():
    gods_eye.remember("aircraft_in_area", FLIGHTS)
    gods_eye.remember("osa-system.health.battery", {"summary": "100%"})
    assert gods_eye.last()["source"] == "aircraft_in_area"


def test_window_never_opens_on_another_site():
    for url in ("http://evil.com/", "http://127.0.0.1:9@evil.com/", None):
        assert gods_eye.open_command(url)["args"] == {}


# ── the AI brain ───────────────────────────────────────────────────────────

LLM = {"provider": "ollama", "ollama_model": "m", "ollama_host": "http://x"}


def script(monkeypatch, replies):
    seen = []

    def fake(host, path, body, timeout=0):
        if path == "/api/show":
            return {"capabilities": ["tools"]}
        seen.append(json.loads(json.dumps(body)))
        name, args = replies.pop(0)
        return {"message": {"content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}}
    monkeypatch.setattr(llm_providers, "_ollama_request", fake)
    return seen


def toolbox_down(url):
    raise toolbox_client.ToolBoxUnavailable("down")


@pytest.mark.parametrize("enabled, state", [(True, "offline"), (False, "disabled")])
def test_globe_works_without_toolbox(monkeypatch, globe, enabled, state):
    monkeypatch.setattr(toolbox_client, "client", lambda: SimpleNamespace(ping=toolbox_down))
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (True, "HTTP 200"))
    gods_eye.remember("aircraft_in_area", FLIGHTS)
    seen = script(monkeypatch, [("gods_eye_show_last", {}), ("respond", {"reply": "There they are.", "commands": []})])
    out = brain.respond_with_tools("let me see the Delta ones over there", LLM, {"enabled": enabled})
    assert out["toolbox"]["state"] == state
    assert out["commands"] == [{"action": "open_globe", "args": {"url": SHOW_URL}}]
    assert out["cards"][0]["missing"] == ["DAL507"]
    names = [t["function"]["name"] for t in seen[0]["tools"]]
    assert "gods_eye_call" in names and "toolbox_call" not in names
    assert "DAL1480" in seen[0]["messages"][-1]["content"]   # what "those" refers to


def test_lookup_through_the_brain_is_remembered_and_carded(monkeypatch):
    monkeypatch.setattr(gods_eye, "catalog", lambda: {"aircraft_in_area": {"description": "", "input_schema": {}}})
    monkeypatch.setattr(gods_eye, "call_tool", lambda t, a=None, base=None: ok(t, FLIGHTS))
    runner = tool_brain._Runner(None)
    runner.run("gods_eye_call", {"tool": "aircraft_in_area", "arguments": {}})
    assert gods_eye.last()["source"] == "aircraft_in_area"
    assert runner.cards[0]["source"] == "OpenSky Network, God's Eye View"


def test_toolbox_results_with_places_are_remembered(monkeypatch):
    text = json.dumps({"rows": [{"name": "Atlanta", "lat": 33.7, "lon": -84.4}]})
    monkeypatch.setattr(toolbox_client, "client", lambda: SimpleNamespace(call=lambda u, t, a: (text, False, [])))
    runner = tool_brain._Runner("http://unused")
    runner.known.add("places.search")
    runner.run("toolbox_call", {"tool": "places.search", "arguments": {}})
    assert gods_eye.last()["source"] == "places.search"
