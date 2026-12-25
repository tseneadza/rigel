import pytest

from sidecar import brain, llm_providers, tool_brain
from sidecar.small_talk import is_small_talk

OLLAMA = {"provider": "ollama", "ollama_model": "llama3.1:8b", "ollama_host": "http://localhost:1"}


@pytest.mark.parametrize("text", [
    "How are you doing today?", "How are you feeling today?", "Hey Rigel, how are you?", "Good morning, Rigel.",
    "Thanks.", "Hello. How are you?", "What\u2019s up?", "Tell me a joke.", "Thank you very much, Rigel!",
])
def test_small_talk(text):
    assert is_small_talk(text)


@pytest.mark.parametrize("text", [
    "", "...", "Hi, open Safari.", "Hello. What's flying over Atlanta?", "How are you getting the flight data?",
    "Thanks, now close it.", "What's up with my disk?", "How is my Mac doing today?", "Good morning, any new email?",
    "Who are you emailing?", "Tell me the weather.",
])
def test_requests_are_not_small_talk(text):
    assert not is_small_talk(text)


def test_small_talk_skips_the_tools(monkeypatch):
    sent = []

    def fake(host, path, body, timeout):
        sent.append((path, body))
        return {"message": {"content": '{"reply": "Doing well, Tony.", "commands": '
                                       '[{"action": "open_app", "args_json": "{\\"target\\": \\"Safari\\"}"}]}'}}

    monkeypatch.setattr(llm_providers, "_ollama_request", fake)
    monkeypatch.setattr(tool_brain, "respond", lambda *a, **k: pytest.fail("used the tool brain"))
    out = brain.respond_with_tools("How are you doing today?", OLLAMA, {"enabled": True})
    assert out["reply"] == "Doing well, Tony."
    assert out["commands"] == []          # a command the model made up is not run
    assert [path for path, _ in sent] == ["/api/chat"]
    assert "tools" not in sent[0][1]


def test_every_chat_call_keeps_the_model_loaded(monkeypatch):
    bodies = []

    def fake(host, path, body, timeout):
        bodies.append(body)
        return {"message": {"content": '{"reply": "ok", "commands": []}'}}

    monkeypatch.setattr(llm_providers, "_ollama_request", fake)
    monkeypatch.delenv("OLLAMA_KEEP_ALIVE", raising=False)
    llm_providers.ollama_respond("hello", "m", "http://localhost:1")
    llm_providers.ollama_json("hello", "m", "http://localhost:1")
    tool_brain._ollama_loop("hello", "m", "http://localhost:1", tool_brain._Runner(None), 1)
    assert [b["keep_alive"] for b in bodies] == [llm_providers.DEFAULT_KEEP_ALIVE] * 3
    monkeypatch.setenv("OLLAMA_KEEP_ALIVE", "2h")
    llm_providers.ollama_json("hello", "m", "http://localhost:1")
    assert bodies[-1]["keep_alive"] == "2h"


def test_chat_timing_is_logged_without_the_message(caplog):
    with caplog.at_level("INFO"):
        llm_providers._log_timing({"load_duration": 2e9, "prompt_eval_count": 4000, "prompt_eval_duration": 9e9,
                                   "eval_count": 40, "eval_duration": 1.5e9, "message": {"content": "private"}})
    assert "load 2.0s, read 4000 tokens in 9.0s, wrote 40 in 1.5s" in caplog.text
    assert "private" not in caplog.text
