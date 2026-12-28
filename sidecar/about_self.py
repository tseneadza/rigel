"""Questions about Rigel, answered from settings and live checks.

The local model doesn't know what it is or what it's connected to. Live, it
answered "Can you hear me?" with "yes or no." and "Are you healthy?" with "I
couldn't find the right tool for that", after up to 30 seconds. Every answer here comes
from a setting or a check made for the question; what can't be checked is said.
"""
from __future__ import annotations

import os
import pwd
import re
from urllib.parse import urlparse

VERSION = "0.1.0"

_LEAD = (r"(?:(?:hey|hi|hello|ok|okay|so|and|please) )*(?:(?:rigel|regal|rigal) )?"
         r"(?:(?:can|could) you (?:please )?(?:tell me|check|say) |(?:please )?tell me |do you know |i want to know )?")
_END = r"(?: (?:right now|now|today|currently|at the moment))?(?: (?:rigel|regal|rigal|please))?"
_MODEL = r"(?:brain|llm|ai|model|language model|ai model|brain model|llm model)"
_KINDS = {
    "hear": r"can you hear me|do you hear me|did you hear me|are you hearing me",
    "here": r"are you (?:there|awake|here|listening|up|alive|online|running|on)",
    "model": rf"(?:what|which) {_MODEL} (?:are you|you are|you're) (?:using|running|running on|on)|"
             rf"(?:what|which) {_MODEL} do you (?:use|run|run on)|what(?:'s| is) your {_MODEL}|"
             r"(?:are you|you are|you're) using (?:a |the )?(?:local|cloud|claude|ollama|llama)(?: (?:brain|model|llm))?"
             r"(?: or (?:a |the )?(?:local|cloud|claude|ollama|llama)(?: (?:brain|model|llm))?)?|"
             r"are you (?:running )?(?:local|locally|on claude|on ollama)",
    "status": r"what(?:'s| is) your status|what your status is|status(?: report| check)?|how are your systems|"
              r"are you (?:healthy|working|ok|okay|all right|alright|offline)|is everything (?:working|ok|okay|all right)|"
              r"are all (?:your )?systems (?:working|go|ok|okay)|why are you offline|(?:run|do) a (?:self check|health check|status check)",
    "toolbox": r"are you connected to (?:the )?tool ?box|is (?:the )?tool ?box (?:connected|working|running|online|on|up)|"
               r"can you (?:reach|see|use) (?:the )?tool ?box|(?:what|which) tools (?:are you able to|can you|do you) (?:use|have)|"
               r"(?:what|which) tools do you have access to|how many tools (?:do you have|can you use)|what(?:'s| is) in (?:the )?tool ?box",
    "version": r"what(?:'s| is) your version(?: number)?|(?:what|which) version (?:are you|are you running|is this)",
    "user": r"what(?:'s| is) my name|who am i|do you know (?:who i am|my name)|who i am|my name",
}
_PHRASES = {kind: re.compile(rf"{_LEAD}(?:{words}){_END}", re.I) for kind, words in _KINDS.items()}


def kind_of(text: str) -> str | None:
    """What the question asks about. The whole message has to be the question."""
    text = " ".join(re.sub(r"[.,!?\u2026]+", " ", text.replace("\u2019", "'")).split())
    return next((k for k, phrase in _PHRASES.items() if phrase.fullmatch(text)), None)


def _spoken(model: str) -> str:
    """"llama3.1:8b" as it should be said: "Llama 3.1 8B"."""
    name = re.sub(r":latest$", "", model.rsplit("/", 1)[-1])
    name = re.sub(r"(?<=[a-z])(?=\d)", " ", re.sub(r"[:_-]", " ", name), count=1)
    name = re.sub(r"\b(\d+)b\b", r"\1B", name)
    return name[:1].upper() + name[1:]


def _model(llm_config: dict | None) -> tuple[bool, str]:
    """(whether anything is wrong, what to say) about the model in use."""
    from sidecar import llm_providers

    config = llm_config or {}
    provider = config.get("provider", "stub")
    if provider == "ollama":
        model = str(config.get("ollama_model") or "")
        host = config.get("ollama_host") or llm_providers.DEFAULT_OLLAMA_HOST
        if not model:
            return False, "I'm set to use Ollama, but no model is chosen in Settings."
        where = "on this Mac" if urlparse(host).hostname in ("localhost", "127.0.0.1", "::1") else "on another machine"
        found = llm_providers.probe_ollama(host)
        if not found["installed"]:
            return False, f"I'm set to use {_spoken(model)} through Ollama, but Ollama isn't answering."
        names = {m["name"] for m in found["models"]}
        if model not in names and f"{model}:latest" not in names:
            return False, f"I'm set to use {_spoken(model)}, but Ollama doesn't have that model."
        return True, f"I'm using {_spoken(model)}, running {where} through Ollama."
    if provider == "claude":
        model = _spoken(str(config.get("claude_model") or "Claude"))
        if not llm_providers.claude_api_key_configured():
            return False, f"I'm set to use {model}, but I can't find an API key for it."
        return True, f"I'm set to use {model}, over the internet. I haven't tested that connection just now."
    return False, "No model is chosen in Settings, so I can only follow simple commands."


def _toolbox(toolbox_config: dict | None) -> str:
    from sidecar import toolbox_client

    found = toolbox_client.status(toolbox_config or {})
    if found["state"] == "disabled":
        return "ToolBox is turned off in Settings."
    if found["state"] != "connected":
        return "ToolBox isn't answering."
    said = f"ToolBox is answering, with {found['tools']} tools from {found['servers']} servers."
    failing = [row["name"].replace("-", " ").replace("_", " ") for row in found["server_rows"] if row["error"]]
    if failing:
        more = f" and {len(failing) - 2} more" if len(failing) > 2 else ""
        said += f" It lists an error for {', '.join(failing[:2]) if more else ' and '.join(failing)}{more}."
    return said


def _user() -> str:
    try:
        name = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    except KeyError:
        name = ""
    if not name:
        return "I can't tell. This Mac's account has no name on it."
    return f"Going by this Mac's account, you're {name}. I can't tell voices apart."


def answer(text: str, llm_config: dict | None, toolbox_config: dict | None) -> str | None:
    """The reply to a question about Rigel, or None for anything else."""
    kind = kind_of(text)
    if kind == "hear":
        return "Yes, that came through."
    if kind == "here":
        return "Yes, I'm here."
    if kind == "model":
        return _model(llm_config)[1]
    if kind == "toolbox":
        return _toolbox(toolbox_config)
    if kind == "version":
        return f"I'm version {VERSION}."
    if kind == "user":
        return _user()
    if kind == "status":
        ok, model = _model(llm_config)
        return f"{'I am up and running.' if ok else 'I am running, but not fully.'} {model} {_toolbox(toolbox_config)}".replace("I am", "I'm", 1)
    return None
