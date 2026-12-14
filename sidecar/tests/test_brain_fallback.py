"""When the configured LLM brain fails, Rigel must say so instead of giving
the stub's "Nothing to act on there" reply (seen live 2026-12-14: the
Anthropic key hit its usage limit and every turn silently fell back)."""
import urllib.error

import anthropic
import httpx

from sidecar import brain, llm_providers, toolbox_client

LLM = {"provider": "claude", "claude_model": "claude-haiku-4-5"}
LIMIT_MSG = ("You have reached your specified API usage limits. "
             "You will regain access on 2027-01-01 at 00:00 UTC.")


class _FailingMessages:
    def create(self, **kwargs):
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        body = {"type": "error", "error": {"type": "invalid_request_error", "message": LIMIT_MSG}}
        raise anthropic.BadRequestError(
            f"Error code: 400 - {body}", response=httpx.Response(400, request=request), body=body)


class _FailingClient:
    messages = _FailingMessages()


class _UpToolBox:
    def ping(self, url):
        pass


def _claude_down(monkeypatch):
    monkeypatch.setattr(llm_providers, "anthropic_client", lambda: _FailingClient())
    monkeypatch.setattr(toolbox_client, "client", lambda: _UpToolBox())


def test_brain_down_reply_says_so(monkeypatch):
    _claude_down(monkeypatch)
    out = brain.respond_with_tools("Create a prompt that recreates this application.", LLM, {"enabled": True})
    assert "Nothing to act on" not in out["reply"]
    assert "usage limit" in out["reply"].lower()
    assert out["commands"] == []


def test_brain_down_still_detects_commands(monkeypatch):
    _claude_down(monkeypatch)
    out = brain.respond_with_tools("open Safari", LLM, {"enabled": True})
    assert out["commands"] == [{"action": "open_app", "args": {"target": "Safari"}}]
    assert "usage limit" in out["reply"].lower()


def test_unstructured_claude_error_is_not_double_labelled(monkeypatch):
    def unreachable():
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    monkeypatch.setattr(llm_providers, "anthropic_client", unreachable)
    reply, _ = brain.respond("hello", LLM)
    assert reply.startswith("My Claude brain is offline: Connection error.")
    assert "Claude connection error" not in reply


def test_ollama_down_reply_has_no_url(monkeypatch):
    def refused(host, path, body, timeout):
        raise urllib.error.URLError("[Errno 61] Connection refused")
    monkeypatch.setattr(llm_providers, "_ollama_request", refused)
    llm = {"provider": "ollama", "ollama_model": "llama3.2:3b", "ollama_host": "http://localhost:11434"}
    out = brain.respond_with_tools("hello", llm, {"enabled": False})
    assert out["reply"].startswith("My Ollama brain isn't responding")
    assert "http" not in out["reply"]


def test_stub_provider_reply_unchanged():
    reply, commands = brain.respond("hello there", {"provider": "stub"})
    assert reply.startswith('Received: "hello there". Nothing to act on there')
    assert commands == []
