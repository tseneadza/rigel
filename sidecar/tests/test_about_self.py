"""Questions about Rigel are answered from settings and checks, never by the model."""
import pytest

from sidecar import about_self, brain, claude_usage, llm_providers, toolbox_client

LLM = {"provider": "ollama", "ollama_model": "llama3.1:8b", "ollama_host": "http://localhost:12434"}
MODELS = {"installed": True, "models": [{"name": "llama3.1:8b"}]}
UP = {"state": "connected", "tools": 240, "servers": 21, "server_rows": [{"name": "time", "error": None}]}


@pytest.fixture(autouse=True)
def checks(monkeypatch):
    found = {"ollama": MODELS, "toolbox": UP}
    monkeypatch.setattr(llm_providers, "_ollama_request", lambda *a, **k: pytest.fail("asked the model"))
    monkeypatch.setattr(llm_providers, "probe_ollama", lambda host: found["ollama"])
    monkeypatch.setattr(toolbox_client, "status", lambda config: found["toolbox"])
    return found


def ask(text, llm=LLM):
    return brain.respond_with_tools(text, llm, {"enabled": True})["reply"]


@pytest.mark.parametrize("text, kind", [      # most are from Tony's own log
    ("Can you hear me?", "hear"), ("Are you awake?", "here"), ("Are you there?", "here"), ("Are you healthy?", "status"),
    ("What is your status?", "status"), ("Why are you offline?", "status"), ("Which LLM are you using?", "model"),
    ("Can you tell me what brain you are using now?", "model"), ("Are you using a local brain or Claude?", "model"),
    ("What tools are you able to use?", "toolbox"), ("Rigel, are you connected to the toolbox?", "toolbox"),
    ("What is your version number?", "version"), ("What's my name?", "user"), ("Who am I?", "user"),
])
def test_questions_about_rigel(text, kind):
    assert about_self.kind_of(text) == kind


@pytest.mark.parametrize("text", [
    "", "Can you hear me? Open Safari.", "What is your local path?", "What's the status of my pull request?",
    "Are you using Safari?", "Which model of car should I buy?", "Is everything in my rigel folder?", "Use the toolbox to list the files.",
    "Name three planets.", "What version of macOS is this?",
])
def test_other_requests_are_left_alone(text):
    assert about_self.kind_of(text) is None


def test_the_model_in_use(checks):
    assert ask("Which LLM are you using?") == "I'm using Llama 3.1 8B, running on this Mac through Ollama."
    checks["ollama"] = {"installed": True, "models": [{"name": "qwen3:4b"}]}
    assert ask("Which LLM are you using?") == "I'm set to use Llama 3.1 8B, but Ollama doesn't have that model."
    checks["ollama"] = {"installed": False, "models": []}
    assert ask("Which LLM are you using?") == "I'm set to use Llama 3.1 8B through Ollama, but Ollama isn't answering."


def test_claude_is_not_said_to_work_without_a_check(monkeypatch):
    config = {"provider": "claude", "claude_model": "claude-sonnet-5"}
    monkeypatch.setattr(llm_providers, "claude_api_key_configured", lambda: True)
    assert "haven't tested that connection" in ask("Which LLM are you using?", config)
    monkeypatch.setattr(llm_providers, "claude_api_key_configured", lambda: False)
    assert "can't find an API key" in ask("Which LLM are you using?", config)


def test_status(checks):
    assert ask("What is your status?") == (
        "I'm up and running. I'm using Llama 3.1 8B, running on this Mac through Ollama. "
        "ToolBox is answering, with 240 tools from 21 servers.")
    checks["ollama"] = {"installed": False, "models": []}
    checks["toolbox"] = {"state": "offline"}
    assert ask("What is your status?") == (
        "I'm running, but not fully. I'm set to use Llama 3.1 8B through Ollama, but Ollama isn't answering. ToolBox isn't answering.")


def test_toolbox_errors_are_named(checks):
    checks["toolbox"] = {**UP, "server_rows": [{"name": n, "error": "x"} for n in ("osa-system", "time")]}
    assert ask("Are you connected to the toolbox?").endswith("It lists an error for osa system and time.")
    checks["toolbox"] = {"state": "disabled"}
    assert ask("Are you connected to the toolbox?") == "ToolBox is turned off in Settings."


def test_who_is_asking(monkeypatch):
    class Entry:
        pw_gecos = "Sam Example,,,"
    monkeypatch.setattr(about_self.pwd, "getpwuid", lambda uid: Entry)
    assert ask("What's my name?") == "Going by this Mac's account, you're Sam Example. I can't tell voices apart."


# ── Claude usage. The layout is as described from the Mac; the figures are made up. ──

USAGE = """## Claude Code usage

**Plan limits**: unavailable (no live API access and no cache file)
**Burn rate** (last 15m): 1.5M tok/min · $0.61/min
**Current context**: 24% · 241,399 / 1,000,000 tokens (claude-haiku-5-5)

**Today**
- Cost: $59.73
- Tokens: 151.6M (input 1.5k · output 451.4k)
- Messages: 412
"""


class ToolBox:
    def __init__(self, text="", is_error=False, error=None):
        self.result, self.error, self.calls = (text, is_error, []), error, []

    def call(self, url, tool, arguments, timeout=None):
        self.calls.append((tool, arguments))
        if self.error:
            raise self.error
        return self.result


@pytest.mark.parametrize("text", [
    "Can you check my Claude usage?", "Display my anthropic usage", "what my cloud code usage looks like.",
    "Connect to the toolbox and let me know what my usage us.", "What's my Claude usage?", "How much Claude have I used today?",
])
def test_usage_questions(monkeypatch, text):
    box = ToolBox(USAGE)
    monkeypatch.setattr(toolbox_client, "client", lambda: box)
    assert ask(text) == "Claude Code has cost $59.73 today. Your plan limits aren't available right now."
    assert box.calls == [(claude_usage.TOOL, {})]


@pytest.mark.parametrize("text", ["Check my CPU usage", "What's my disk usage?", "Is there a Toolbox tool for Anthropic Usage?",
                                  "Can you tell me if there were any usage changes on my Anthropic account?"])
def test_other_usage_is_left_alone(text):
    assert not claude_usage.is_question(text)


@pytest.mark.parametrize("limits, reply", [
    ("**Plan limits**\n- 5-hour: 24% (resets 3:00 PM)\n- Weekly: 61% (resets Mon)\n- Weekly (Opus): 12%",
     "On your Claude plan, the 5-hour limit is at 24%, the weekly limit is at 61% and the weekly Opus limit is at 12%."),
    ("**Plan limits**: 5h 24.4% · week 61%", "On your Claude plan, the 5-hour limit is at 24% and the weekly limit is at 61%."),
    ("| 5-hour | 40% left |", "On your Claude plan, the 5-hour limit has 40% left."),
])
def test_plan_limits_come_first(limits, reply):
    assert claude_usage.reply_from(USAGE.replace("**Plan limits**: unavailable (no live API access and no cache file)", limits)) == reply


@pytest.mark.parametrize("box, reply", [
    (ToolBox("something new"), claude_usage.UNREADABLE), (ToolBox("boom", True), claude_usage.FAILED),
    (ToolBox(error=toolbox_client.ToolBoxTimeout("didn't answer in time")), claude_usage.FAILED),
    (ToolBox(error=toolbox_client.ToolBoxUnavailable("ToolBox unreachable at x")), claude_usage.NO_TOOLBOX),
])
def test_a_usage_lookup_that_fails_gives_no_figures(monkeypatch, box, reply):
    monkeypatch.setattr(toolbox_client, "client", lambda: box)
    assert ask("Check my Claude usage") == reply
