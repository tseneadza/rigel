"""Tests for the direct God's Eye View client (sidecar/gods_eye.py).

The offline path needs no globe app: it points at a closed port. The parsing
tests use fake MCP results, so they run without Node or the network.
"""
from types import SimpleNamespace

from sidecar import gods_eye


def _text_result(*lines, is_error=False):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=t) for t in lines],
        structuredContent=None,
        isError=is_error,
    )


def test_payload_splits_summary_from_json_body():
    result = _text_result("2 earthquakes near Tokyo", '{"rows": [{"place": "Honshu", "time": "t1"}], "total": 2, "returned": 1, "truncated": true}')
    payload = gods_eye._result_payload(result)
    assert payload["summary"] == "2 earthquakes near Tokyo"
    assert payload["data"]["total"] == 2


def test_payload_without_json_keeps_summary_only():
    payload = gods_eye._result_payload(_text_result("No data for that area."))
    assert payload == {"summary": "No data for that area.", "data": None}


def test_payload_prefers_structured_content():
    result = SimpleNamespace(content=[], structuredContent={"rows": []}, isError=False)
    assert gods_eye._result_payload(result) == {"summary": "", "data": {"rows": []}}


def test_card_complete_with_rows():
    response = {"ok": True, "tool": "get_earthquakes", "summary": "", "error": None,
                "data": {"rows": [{"place": "Tres Pinos, CA", "time": "2026-12-20T15:15Z"}], "total": 1, "returned": 1, "truncated": False}}
    card = gods_eye.to_card(response)
    assert card["status"] == "complete"
    assert card["headline"] == "1"
    assert card["detail"] == "Tres Pinos, CA"
    assert card["time"] == "2026-12-20T15:15Z"
    assert card["title"] == "Get earthquakes"


def test_card_flags_truncation_not_complete():
    response = {"ok": True, "tool": "find_aircraft", "summary": "", "error": None,
                "data": {"rows": [{}] * 12, "total": 40, "returned": 12, "truncated": True}}
    card = gods_eye.to_card(response)
    assert card["status"] == "truncated"
    assert card["headline"] == "12 of 40"


def test_card_truncated_when_returned_is_below_total_even_without_flag():
    response = {"ok": True, "tool": "x", "summary": "", "error": None,
                "data": {"rows": [{}] * 3, "total": 9, "returned": 3}}
    assert gods_eye.to_card(response)["status"] == "truncated"


def test_card_uses_summary_when_no_rows():
    response = {"ok": True, "tool": "get_air_quality", "summary": "AQI 42 near Tokyo", "error": None, "data": {"aqi": 42}}
    card = gods_eye.to_card(response)
    assert card["status"] == "complete"
    assert card["headline"] == "AQI 42 near Tokyo"


def test_offline_response_is_offline_card_with_restart_command():
    response = gods_eye.call_tool("get_earthquakes", {}, base="http://127.0.0.1:9")
    assert response["ok"] is False
    assert "Globe offline" in response["error"]
    assert "launchctl kickstart" in response["error"]
    card = gods_eye.to_card(response)
    assert card["status"] == "offline"
    assert card["headline"] is None


def test_tool_error_becomes_error_card(monkeypatch):
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (True, "HTTP 200"))

    async def fake_call(tool, args, base):
        return _text_result("bad area", is_error=True)

    monkeypatch.setattr(gods_eye, "_call_once", fake_call)
    response = gods_eye.call_tool("get_earthquakes", {"area": {}})
    assert response["ok"] is False
    assert response["error"] == "bad area"
    assert gods_eye.to_card(response)["status"] == "error"


# ── deterministic chat intents (sidecar/brain.py) ──────────────────────────

from sidecar import brain  # noqa: E402


def test_open_globe_phrases_become_open_command():
    for text in ["open God's Eye View", "show the globe", "bring up god's eye"]:
        answer = brain._gods_eye_answer(text)
        assert answer is not None, text
        assert answer["commands"] == [{"action": "open_globe", "args": {}}]


def test_unrelated_text_is_not_a_gods_eye_request():
    assert brain._gods_eye_answer("open Safari") is None
    assert brain._gods_eye_answer("what's the weather") is None


def test_quake_question_uses_direct_bridge_and_answers_in_words(monkeypatch):
    seen = {}

    def fake_call(tool, arguments, base=None):
        seen["tool"], seen["args"] = tool, arguments
        return {"ok": True, "tool": tool, "summary": "", "error": None,
                "data": {"rows": [{"place": "Honshu", "time": "t1"}], "total": 1, "returned": 1, "truncated": False}}

    monkeypatch.setattr(gods_eye, "call_tool", fake_call)
    answer = brain._gods_eye_answer("any quakes near Tokyo?")
    assert seen["tool"] == "get_earthquakes"
    assert seen["args"]["area"] == {"place": "Tokyo"}
    assert "Quakes near Tokyo" in answer["reply"]
    assert "Strongest: Honshu" in answer["reply"]


def test_quake_question_offline_says_so(monkeypatch):
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (False, "refused"))
    answer = brain._gods_eye_answer("quakes near Tokyo")
    assert answer["reply"].startswith("God's Eye View is offline.")
    assert "launchctl kickstart" in answer["reply"]


def test_open_phrases_accept_smart_quotes_and_politeness():
    for text in ["open God\u2019s Eye View", "Rigel, open God's Eye View.", "can you show me the globe please?"]:
        assert brain._gods_eye_answer(text) is not None, text


def test_open_phrases_reject_negation_and_other_targets():
    for text in ["don't open the globe", "open globe.txt", "open the globe theatre website"]:
        assert brain._gods_eye_answer(text) is None, text


def test_time_words_are_not_part_of_the_place(monkeypatch):
    seen = []
    monkeypatch.setattr(gods_eye, "call_tool", lambda t, a, base=None: seen.append(a["area"]["place"]) or {
        "ok": True, "tool": t, "data": {"rows": [], "total": 0, "returned": 0}, "error": None})
    brain._gods_eye_answer("earthquakes in California today?")
    brain._gods_eye_answer("quakes near Tokyo in the last 24 hours")
    assert seen == ["California", "Tokyo"]
    assert brain._gods_eye_answer("any quakes in the last 24 hours") is None


def test_slow_globe_is_not_reported_as_offline(monkeypatch):
    monkeypatch.setattr(gods_eye, "health", lambda base=None: (False, "timed out"))
    response = gods_eye.call_tool("get_earthquakes")
    assert "not answering in time" in response["error"]
    assert "Restart" not in response["error"]


# ── the AI brain's own tools (sidecar/tool_brain.py) ───────────────────────

from sidecar import tool_brain  # noqa: E402


def test_runner_calls_the_bridge_and_records_the_step(monkeypatch):
    monkeypatch.setattr(gods_eye, "call_tool", lambda t, a, base=None: {
        "ok": True, "tool": t, "summary": "1 quake", "data": {"rows": [{"place": "Honshu"}]}, "error": None})
    monkeypatch.setattr(gods_eye, "catalog", lambda: {"get_earthquakes": {"description": "", "input_schema": {}}})
    runner = tool_brain._Runner("http://unused")
    text, is_error = runner.run("gods_eye_call", {"tool": "get_earthquakes", "arguments": {"area": {"place": "Tokyo"}}})
    assert not is_error and "Honshu" in text
    assert runner.steps[0].tool == "gods-eye-view.get_earthquakes"
    assert runner.steps[0].arguments == {"area": {"place": "Tokyo"}}


def test_runner_refuses_tools_outside_the_list(monkeypatch):
    monkeypatch.setattr(gods_eye, "call_tool", lambda *a, **k: (_ for _ in ()).throw(AssertionError("called")))
    monkeypatch.setattr(gods_eye, "catalog", lambda: {"get_earthquakes": {"description": "", "input_schema": {}}})
    text, is_error = tool_brain._Runner("http://unused").run("gods_eye_call", {"tool": "panel_request", "arguments": {}})
    assert is_error and "not available" in text


def test_brain_can_open_the_globe_itself(monkeypatch):
    """Whole Ollama loop: the model picks gods_eye_open, the reply carries open_globe."""
    offered = []

    class Client:
        def ping(self, url): pass

    def fake_request(host, path, body, timeout=0):
        offered.append([t["function"]["name"] for t in body["tools"]])
        name, args = (("gods_eye_open", {}) if len(offered) == 1
                      else ("respond", {"reply": "Here's the globe.", "commands": []}))
        return {"message": {"content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}}

    monkeypatch.setattr(tool_brain.toolbox_client, "client", lambda: Client())
    monkeypatch.setattr(tool_brain.toolbox_client, "discover_base_url", lambda url: "http://unused")
    monkeypatch.setattr(tool_brain.llm_providers, "_ollama_request", fake_request)
    reply, commands, steps = tool_brain.respond("let me see the world", {"provider": "ollama", "ollama_model": "m"}, {})
    assert "gods_eye_call" in offered[0]
    assert commands == [{"action": "open_globe", "args": {}}]
    assert "globe" in reply
