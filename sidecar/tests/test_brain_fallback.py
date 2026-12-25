"""When the configured LLM brain fails, Rigel must say so instead of giving
the stub's "Nothing to act on there" reply (seen live 2026-12-14: the
Anthropic key hit its usage limit and every turn silently fell back)."""
import urllib.error

import anthropic
import httpx
import pytest
from anthropic.lib.credentials._workload import WorkloadIdentityError

from sidecar import brain, llm_providers, toolbox_client
from sidecar.handlers import registry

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
    # Opening and closing by name is matched in code (app_control_intents), so it needs no brain.
    assert "Safari" in out["reply"]


def test_unstructured_claude_error_is_not_double_labelled(monkeypatch):
    def unreachable():
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    monkeypatch.setattr(llm_providers, "anthropic_client", unreachable)
    reply, _ = brain.respond("what is a monad", LLM)
    assert reply.startswith("My Claude brain is offline: Connection error.")
    assert "Claude connection error" not in reply


def test_ollama_down_reply_has_no_url(monkeypatch):
    def refused(host, path, body, timeout):
        raise urllib.error.URLError("[Errno 61] Connection refused")
    monkeypatch.setattr(llm_providers, "_ollama_request", refused)
    llm = {"provider": "ollama", "ollama_model": "llama3.2:3b", "ollama_host": "http://localhost:11434"}
    out = brain.respond_with_tools("what is a monad", llm, {"enabled": False})
    assert out["reply"].startswith("My Ollama brain isn't responding")
    assert "http" not in out["reply"]


class _NoCredentialsMessages:
    """No Keychain key and no env key: the SDK falls back to a credentials
    profile and raises WorkloadIdentityError (an AnthropicError that is
    neither APIError nor TypeError; observed 2026-12-14)."""
    def create(self, **kwargs):
        raise WorkloadIdentityError(
            "credentials file for profile 'default' (authentication.type 'user_oauth' "
            "with client_id) must include 'refresh_token'")


class _NoCredentialsClient:
    messages = _NoCredentialsMessages()


def test_missing_credentials_fall_back_instead_of_raising(monkeypatch):
    monkeypatch.setattr(llm_providers, "anthropic_client", lambda: _NoCredentialsClient())
    monkeypatch.setattr(toolbox_client, "client", lambda: _UpToolBox())
    out = brain.respond_with_tools("what is a monad", LLM, {"enabled": True})
    assert out["reply"].startswith("My Claude brain is offline:")
    assert "refresh_token" in out["reply"]


def test_every_claude_call_wraps_sdk_errors(monkeypatch):
    monkeypatch.setattr(llm_providers, "anthropic_client", lambda: _NoCredentialsClient())
    handler = registry.match("new tab in Chrome")
    assert handler is not None
    for call in (lambda: llm_providers.claude_app_action("new tab in Chrome", "claude-haiku-4-5", handler),
                 lambda: llm_providers.claude_json("hi", "claude-haiku-4-5", {"type": "object"})):
        with pytest.raises(llm_providers.LLMError):
            call()


def test_stub_provider_reply_unchanged():
    reply, commands = brain.respond("hello there", {"provider": "stub"})
    assert reply.startswith('Received: "hello there". Nothing to act on there')
    assert commands == []
