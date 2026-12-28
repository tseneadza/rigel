"""ToolBox's macOS tools are refused from toolbox_call unless on the read-only list.

ToolBox doesn't ask Rigel's approval for them, so a model must not reach typing,
clicks, scrolling, keys or shell through ToolBox. Tests use a stub ToolBox client
and never reach a real ToolBox.
"""
import pytest

from sidecar import brain, db, tool_brain, toolbox_client


@pytest.mark.parametrize("name", [
    "macos.Type", "macos.Scroll", "macos.Click", "macos.Shell", "macos.App", "macos.Notification",
    "macos.Desktop", "macos.Scrape", "macos.Shortcut", "macos.Move", "macos-mcp.Press",
    "macos__AppleScript", "MacOS.Anything", "macos.listwindows2",
])
def test_every_macos_tool_is_refused_by_default(name):
    assert tool_brain.refused_macos_tool(name) is True


@pytest.mark.parametrize("name", [
    "osa-system.fs.delete", "gmail.search", "gods-eye-view.get_earthquakes", "weatherapi.get_current_weather",
    "", "macosx.thing",
])
def test_other_tools_are_not_touched(name):
    assert tool_brain.refused_macos_tool(name) is False


@pytest.mark.parametrize("name", ["macos.Snapshot", "macos.Wait", "MacOS.WAIT"])
def test_read_only_tools_are_allowed(name):
    assert tool_brain.refused_macos_tool(name) is False


def test_allowlist_is_only_the_read_only_pair():
    assert tool_brain.MACOS_READ_ONLY_TOOLS == {"macos.snapshot", "macos.wait"}


def test_list_is_matched_exactly(monkeypatch):
    monkeypatch.setattr(tool_brain, "MACOS_READ_ONLY_TOOLS", frozenset({"macos.listwindows"}))
    assert tool_brain.refused_macos_tool("macos.ListWindows") is False
    assert tool_brain.refused_macos_tool("macos.Type") is True


class _Stub:
    def __init__(self):
        self.calls = []

    def ping(self, base_url):
        return None

    def call(self, base_url, tool, arguments):
        self.calls.append((tool, arguments))
        return ('{"ok": true}', False, [])


@pytest.fixture
def stub(monkeypatch):
    s = _Stub()
    monkeypatch.setattr(toolbox_client, "client", lambda: s)
    monkeypatch.setattr(toolbox_client, "discover_base_url", lambda url=None: "http://toolbox.test")
    return s


def test_runner_refuses_macos_scroll_and_sends_nothing(stub):
    runner = tool_brain._Runner("http://toolbox.test")
    runner.known = {"macos.Scroll"}
    text, is_error = runner.run("toolbox_call", {"tool": "macos.Scroll", "arguments": {"amount": 5}})
    assert is_error is True
    assert "Rigel's own app commands" in text
    assert stub.calls == []
    assert runner.steps[-1].status == "error"


def test_runner_still_calls_other_toolbox_tools(stub):
    runner = tool_brain._Runner("http://toolbox.test")
    runner.known = {"osa-system.fs.search"}
    _, is_error = runner.run("toolbox_call", {"tool": "osa-system.fs.search", "arguments": {"query": "notes"}})
    assert is_error is False
    assert stub.calls == [("osa-system.fs.search", {"query": "notes"})]


@pytest.fixture
def chat_env(monkeypatch, tmp_path, stub):
    # A fresh scratch database for each test, as test_db_conversations.py does.
    monkeypatch.setenv("RIGEL_DB", str(tmp_path / "scratch.db"))
    monkeypatch.setattr(db, "_CONN", None)
    db.set_setting("llm_config", {"provider": "claude", "claude_model": "test-model"})
    yield stub
    if db._CONN is not None:
        db._CONN.close()
        db._CONN = None


@pytest.mark.parametrize("tool,expect_call", [("macos.Scroll", False), ("osa-system.fs.search", True)])
def test_chat_route_refuses_macos_tool_and_passes_others(monkeypatch, chat_env, tool, expect_call):
    from fastapi.testclient import TestClient
    from sidecar import app as sidecar_app

    def fake_loop(text, model, runner, max_steps, history):
        runner.known.add(tool)
        runner.run("toolbox_call", {"tool": tool, "arguments": {"query": "x"}})
        return ("Done.", [])

    monkeypatch.setattr(tool_brain, "_claude_loop", fake_loop)
    client = TestClient(sidecar_app.app)
    response = client.post("/api/rigel/chat", json={"text": "use the tool please"})
    assert response.status_code == 200
    assert (len(chat_env.calls) == 1) is expect_call
