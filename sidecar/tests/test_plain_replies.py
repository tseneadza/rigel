"""Raw tool text is never shown or spoken, and a failure is never reported as a result.
The examples are real replies from Tony's chats."""
import json

import pytest

from sidecar import brain, llm_providers, tool_brain

LLM = {"provider": "ollama", "ollama_model": "llama3.1:8b", "ollama_host": "http://localhost:1"}


def step(status="ok", kind="call", tool="weatherapi.get_current_weather", detail=""):
    return tool_brain.ToolStep(kind=kind, tool=tool, arguments={}, status=status, ms=1, detail=detail)


@pytest.mark.parametrize("reply", [
    "toolbox_call called 'macos.Snapshot' with arguments {'use_vision': False}.",
    '{"map": "Rain with thunderstorms, 18C/64F"}',
    '[{"tool": "x"}, {"tool": "y"}]',
    '```json\n{"map": "Rain"}\n```',
    "No JSON response. The question doesn't require a specific function call or tool execution.",
    "I couldn't find a tool that matches the request to track CAL5345.",
    "I made a mistake in passing the arguments to the tool. Here's the corrected call:",
])
def test_tool_text_alone_leaves_nothing(reply):
    assert tool_brain.without_plumbing(reply) == ""


@pytest.mark.parametrize("reply", [
    "I can't find that folder. The toolbox can only search in /Users/tonyseneadza/Brain2, and it's not there.",
    "I tried to delete scratch.txt using ToolBox, but the path is outside the allowed folders.",
    "The notices can be viewed using the `osa-system.health.permissions` tool.",
    "For local searches:\n- Gmail search\n- Mail search",
    "It's 5 {roughly} in there [sic], see [1, 2].",
])
def test_real_answers_are_untouched(reply):
    assert tool_brain.without_plumbing(reply) == reply


def test_the_answer_around_the_tool_text_is_kept():
    reply = 'I\'ll use toolbox_call for that. It\'s raining in Paris. {"temp": 18}'
    assert tool_brain.without_plumbing(reply) == "It's raining in Paris."


def test_json_is_kept_when_it_was_asked_for():
    reply = 'Here you go: {"a": 1}'
    assert tool_brain.without_plumbing(reply, "Show me an example of JSON") == reply


@pytest.mark.parametrize("reply", ["I listed 2 aircraft over Paris.", '{"map": "Rain, 18C"}', "It's 18 degrees and raining.", ""])
def test_a_result_claimed_after_every_call_failed_is_replaced(reply):
    out = tool_brain._sanitize_reply(reply, [], [step(kind="need"), step("error", detail="arguments is missing area")])
    assert out == tool_brain.FAILED_REPLY


@pytest.mark.parametrize("reply", ["I couldn't reach the weather service.", "Which Paris do you mean?"])
def test_an_honest_reply_after_a_failure_stays(reply):
    assert tool_brain._sanitize_reply(reply, [], [step("error")]) == reply


def test_a_failed_try_then_a_good_one_keeps_the_answer():
    assert tool_brain._sanitize_reply("It's raining.", [], [step("error"), step("ok")]) == "It's raining."


def test_no_tool_name_or_error_text_in_the_fallback():
    out = tool_brain._sanitize_reply("", [], [step("ok"), step("error", detail="arguments has unknown property 'q'")])
    assert "arguments" not in out and "failed" in out


def test_plain_brain_reply_is_cleaned_too(monkeypatch):
    monkeypatch.setattr(llm_providers, "_ollama_request", lambda *a, **k: {
        "message": {"content": json.dumps({"reply": '{"map": "Rain"}', "commands": []})}})
    assert brain.respond_with_tools("weather in Paris", LLM, {"enabled": False})["reply"] == brain.NO_ANSWER
