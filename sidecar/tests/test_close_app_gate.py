"""close_app always asks; open_app keeps the whitelist rule. Through the real /chat route."""
import pytest

from sidecar import db, executor


@pytest.fixture
def chat(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from sidecar import app as sidecar_app

    monkeypatch.setenv("RIGEL_DB", str(tmp_path / "scratch.db"))
    monkeypatch.setattr(db, "_CONN", None)
    db.set_setting("whitelist_config", {
        "open_app": {"all": True, "targets": []},
        "close_app": {"all": True, "targets": []},
        "create_file": {"all": False, "targets": []},
        "delete_file": {"all": False, "targets": []},
    })
    ran = []
    monkeypatch.setattr(executor, "execute", lambda action, args: (ran.append((action, args)) or ("ok", "done")))
    client = TestClient(sidecar_app.app)
    yield client, ran
    if db._CONN is not None:
        db._CONN.close()
        db._CONN = None


def test_whitelist_all_does_not_let_close_run(chat):
    client, ran = chat
    body = client.post("/api/rigel/chat", json={"text": "quit Notes"}).json()
    assert body["commands"][0]["action"] == "close_app"
    assert body["commands"][0]["status"] == "pending"
    assert ran == []


def test_whitelisted_open_still_runs(chat):
    client, ran = chat
    body = client.post("/api/rigel/chat", json={"text": "open TextEdit"}).json()
    assert body["commands"][0]["status"] == "ok"   # the executor's own status for a run command
    assert ran == [("open_app", {"target": "TextEdit"})]


def test_is_whitelisted_never_lets_close_through():
    assert executor.is_whitelisted("close_app", {"target": "Notes"}, {"close_app": {"all": True}}) is False
    assert executor.is_whitelisted("close_app", {"target": "Notes"}, {"close_app": {"targets": ["Notes"]}}) is False
    assert executor.is_whitelisted("open_app", {"target": "Notes"}, {"open_app": {"all": True}}) is True


class _Run:
    def __init__(self, running_answers, quit_code=0):
        self.running = list(running_answers)
        self.quit_code = quit_code
        self.scripts = []

    def __call__(self, cmd, capture_output=True, text=True):
        script = cmd[-1]
        self.scripts.append(script)
        if script.startswith("quit app"):
            return type("R", (), {"returncode": self.quit_code, "stdout": "", "stderr": "" if not self.quit_code else "boom"})()
        answer = self.running.pop(0) if len(self.running) > 1 else self.running[0]
        return type("R", (), {"returncode": 0, "stdout": answer, "stderr": ""})()


def test_close_is_a_normal_quit_and_confirms(monkeypatch):
    run = _Run(["true", "false"])
    monkeypatch.setattr(executor.subprocess, "run", run)
    monkeypatch.setattr(executor.time, "sleep", lambda s: None)
    assert executor._close_app_politely("Notes") == ("ok", "Closed Notes.")
    assert run.scripts[0] == 'quit app "Notes"'
    assert not any("force" in s.lower() or "kill" in s.lower() for s in run.scripts)


def test_close_reports_when_app_stays_open(monkeypatch):
    monkeypatch.setattr(executor.subprocess, "run", _Run(["true"]))
    monkeypatch.setattr(executor.time, "sleep", lambda s: None)
    status, detail = executor._close_app_politely("Notes")
    assert status == "error" and "still open" in detail and "unsaved" in detail


def test_close_reports_when_quit_fails(monkeypatch):
    monkeypatch.setattr(executor.subprocess, "run", _Run(["true"], quit_code=1))
    status, detail = executor._close_app_politely("Notes")
    assert status == "error" and "boom" in detail
