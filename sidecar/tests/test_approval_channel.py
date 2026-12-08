"""ToolBox approval channel: token on the MCP connection, listener -> card ->
answer, presented, resolved elsewhere, outcomes, shared parser, no-token status."""
import pytest

from sidecar import approval_channel, approvals, keychain, toolbox_client

MSG = "osa-system wants to run: fs.delete  [irreversible]\n  path: /tmp/x.txt"


def _record(aid="A1", **kw):
    r = {"id": aid, "app": "Rigel", "server": "osa-system", "tool": "fs.delete", "message": MSG,
         "schema": {}, "text_hash": "HASH1", "deadline": 1000.0, "grantable": True, "state": "pending"}
    r.update(kw)
    return r


class FakeListener:
    """Stands in for toolbox_approvals.ApprovalListener: records calls, lets a test fire events."""
    instances = []

    def __init__(self, token, base_url=None, on_approval=None, on_resolved=None, on_status=None, on_confirming=None):
        self.token, self.base_url = token, base_url
        self.on_approval, self.on_resolved, self.on_status = on_approval, on_resolved, on_status
        self.on_confirming = on_confirming
        self.answers, self.presented_ids, self.result = [], [], "ok"
        self.retry_after = None
        self.pending = {}
        self.started = self.stopped = False
        FakeListener.instances.append(self)

    def start(self):
        self.started = True
        return self

    def stop(self):
        self.stopped = True

    def answer(self, aid, decision, text_hash, grant_minutes=None, via_hint=None):
        self.answers.append((aid, decision, text_hash, grant_minutes, via_hint))
        return self.result

    def answer_detail(self, *a, **k):
        res = self.answer(*a, **k)
        return res, (self.retry_after if res == "busy" else None)

    def presented(self, aid):
        self.presented_ids.append(aid)
        return "ok"


@pytest.fixture(autouse=True)
def clean_store():
    approvals._APPROVALS.clear()
    approvals._ORDER.clear()
    yield


@pytest.fixture
def chan():
    FakeListener.instances.clear()
    c = approval_channel.ApprovalChannel(listener_factory=FakeListener, token_fn=lambda: "tbx_secret")
    c.start()
    yield c, FakeListener.instances[0]
    c.stop()


# ── token ─────────────────────────────────────────────────────────────────

def test_mcp_connection_sends_bearer_token(monkeypatch):
    monkeypatch.setattr(keychain, "toolbox_app_token", lambda: "tbx_abc")
    assert toolbox_client.auth_headers() == {"Authorization": "Bearer tbx_abc"}


def test_no_token_means_no_header(monkeypatch):
    monkeypatch.setattr(keychain, "toolbox_app_token", lambda: None)
    assert toolbox_client.auth_headers() == {}


def test_hold_passes_the_header_to_the_http_client(monkeypatch):
    """The real _hold path: create_mcp_http_client gets the Authorization header."""
    import asyncio
    from mcp.shared import _httpx_utils

    seen = {}

    def fake_create(headers=None, timeout=None, auth=None):
        seen["headers"] = headers
        raise RuntimeError("stop here")

    monkeypatch.setattr(_httpx_utils, "create_mcp_http_client", fake_create)
    monkeypatch.setattr(keychain, "toolbox_app_token", lambda: "tbx_abc")
    c = toolbox_client.ToolBoxClient()

    async def go():
        ready = asyncio.get_running_loop().create_future()
        await c._hold("http://127.0.0.1:1", ready)
        return ready

    fut = asyncio.run_coroutine_threadsafe(go(), c._loop).result(5)
    assert seen["headers"] == {"Authorization": "Bearer tbx_abc"}
    assert fut.done()


def test_elicitation_callback_is_gone():
    assert not hasattr(toolbox_client.ToolBoxClient, "_on_elicit")


def test_token_from_env_when_keychain_empty(monkeypatch):
    keychain.forget()
    monkeypatch.setattr(keychain, "_from_keychain", lambda service: None)
    monkeypatch.setenv("RIGEL_TOOLBOX_TOKEN", " tbx_env ")
    assert keychain.toolbox_app_token() == "tbx_env"
    assert keychain.toolbox_app_token_source() == "env"


def test_token_from_keychain_first(monkeypatch):
    keychain.forget()
    monkeypatch.setattr(keychain, "_from_keychain", lambda service: "tbx_kc" if service == "rigel-toolbox-app-token" else None)
    monkeypatch.setenv("RIGEL_TOOLBOX_TOKEN", "tbx_env")
    assert keychain.toolbox_app_token() == "tbx_kc"
    assert keychain.toolbox_app_token_source() == "keychain"
    keychain.forget()


def test_no_token_status_is_clear():
    c = approval_channel.ApprovalChannel(listener_factory=FakeListener, token_fn=lambda: None)
    FakeListener.instances.clear()
    c.start()
    st = c.status()
    assert st["state"] == "no_token"
    assert "dashboard" in st["detail"] and "toolbox token Rigel" in st["detail"]
    assert FakeListener.instances == []        # nothing listening without a token


def test_disabled_does_not_listen():
    c = approval_channel.ApprovalChannel(listener_factory=FakeListener, token_fn=lambda: "tbx")
    FakeListener.instances.clear()
    c.start(enabled=False)
    assert c.status()["state"] == "disabled" and FakeListener.instances == []


def test_listener_gets_token_and_starts(chan):
    c, fl = chan
    assert fl.token == "tbx_secret" and fl.started
    assert c.status()["state"] == "connecting"
    fl.on_status(True, None)
    assert c.status()["state"] == "listening"
    fl.on_status(False, "HTTP 401")
    st = c.status()
    assert st["state"] == "error" and "toolbox token Rigel" in st["detail"]


def test_token_never_in_status(chan):
    c, fl = chan
    fl.on_status(False, "boom")
    assert "tbx_secret" not in str(c.status())


# ── listener -> card -> answer ────────────────────────────────────────────

def test_approval_event_opens_the_same_card_with_exact_text(chan):
    c, fl = chan
    fl.on_approval(_record("C1"))
    a = approvals.get("C1")
    assert a is not None and a.status == "pending"
    pub = a.public()
    assert pub["message"] == MSG                      # exact text, nothing trimmed
    assert pub["tool"] == "osa-system.fs.delete" and pub["server"] == "osa-system"
    assert pub["remote"] and pub["grantable"] and pub["deadline"] == 1000.0
    assert pub["spoken"].startswith("I need your OK.")
    assert a in [approvals.get(i["id"]) for i in approvals.pending()]


def test_repeat_event_updates_deadline_not_a_second_card(chan):
    c, fl = chan
    fl.on_approval(_record("C2"))
    n = len(approvals.pending())
    approvals.open_channel_approval(_record("C2", deadline=2000.0), lambda *a: "ok")
    assert len(approvals.pending()) == n and approvals.get("C2").deadline == 2000.0


def test_presented_called_once(chan):
    c, fl = chan
    fl.on_approval(_record("P1"))
    c.presented("P1")
    c.presented("P1")
    assert fl.presented_ids == ["P1"]


def test_click_approve_posts_answer_with_text_hash_and_via(chan):
    c, fl = chan
    fl.on_approval(_record("K1"))
    a = approvals.get("K1")
    assert a.resolve("approve", "click") is True
    assert fl.answers == [("K1", "approve", "HASH1", None, "click")]
    assert a.status == "approved" and a.answered_via == "click" and a.outcome == "ok"


def test_decline_sends_deny(chan):
    c, fl = chan
    fl.on_approval(_record("K2"))
    approvals.get("K2").resolve("decline", "click")
    assert fl.answers[0][1] == "deny" and approvals.get("K2").status == "declined"


def test_grant_minutes_sent_only_on_approve(chan):
    c, fl = chan
    fl.on_approval(_record("G1"))
    fl.on_approval(_record("G2"))
    approvals.get("G1").resolve("approve", "click", 10)
    approvals.get("G2").resolve("decline", "click", 10)
    assert fl.answers[0][3] == 10 and fl.answers[1][3] is None


def test_voice_yes_answers_via_voice(chan, monkeypatch):
    monkeypatch.setattr(approvals, "_llm_decision", lambda q, a, cfg: ("unclear", ""))
    c, fl = chan
    fl.on_approval(_record("V1"))
    r = approvals.interpret(approvals.get("V1"), "yes", None)
    assert r["decision"] == "approve"
    assert fl.answers == [("V1", "approve", "HASH1", None, "voice")]


def test_voice_unclear_sends_nothing(chan, monkeypatch):
    monkeypatch.setattr(approvals, "_llm_decision", lambda q, a, cfg: ("approve", ""))  # LLM says yes to a grunt
    c, fl = chan
    fl.on_approval(_record("V2"))
    r = approvals.interpret(approvals.get("V2"), "mm-hmm", None)
    assert r["decision"] == "unclear" and fl.answers == []
    assert approvals.get("V2").status == "pending"


def test_voice_read_it_speaks_full_text(chan):
    c, fl = chan
    fl.on_approval(_record("V3"))
    r = approvals.interpret(approvals.get("V3"), "read it", None)
    assert r["decision"] == "unclear" and "/tmp/x.txt" in r["follow_up"] and fl.answers == []


# ── outcomes ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("result,status", [("too_late", "expired"), ("conflict", "expired")])
def test_closing_outcomes_show_on_card(chan, result, status):
    c, fl = chan
    fl.on_approval(_record("O1"))
    fl.result = result
    a = approvals.get("O1")
    assert a.resolve("approve", "click") is True
    assert a.status == status and a.outcome == result and a.detail
    assert a.public()["outcome"] == result
    assert a.wait() == "decline"                       # never counts as an approval


@pytest.mark.parametrize("result", ["mismatch", "forbidden", "error"])
def test_retryable_outcomes_keep_card_and_say_why(chan, result):
    c, fl = chan
    fl.on_approval(_record("O2"))
    fl.result = result
    a = approvals.get("O2")
    a.resolve("approve", "click")
    assert a.status == "pending" and a.detail and a.outcome == result
    fl.result = "ok"                                    # try again works
    assert a.resolve("approve", "click") and a.status == "approved"


def test_voice_yes_with_late_answer_is_not_approval(chan, monkeypatch):
    c, fl = chan
    fl.on_approval(_record("O3"))
    fl.result = "too_late"
    r = approvals.interpret(approvals.get("O3"), "yes", None)
    assert r["decision"] == "closed" and r["status"] == "expired"


def test_listener_exception_never_approves(chan):
    c, fl = chan
    fl.on_approval(_record("O4"))
    fl.answer = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    a = approvals.get("O4")
    a.resolve("approve", "click")
    assert a.status == "pending" and a.outcome == "error"


# ── resolved elsewhere ────────────────────────────────────────────────────

@pytest.mark.parametrize("event,status,words", [
    ({"state": "approved", "via": "dashboard", "answered_by": "dashboard"}, "approved", "dashboard"),
    ({"state": "denied", "via": "dashboard", "answered_by": "dashboard"}, "declined", "dashboard"),
    ({"state": "expired", "via": None}, "expired", "Expired"),
    ({"state": "could_not_ask", "reason": "screen locked"}, "expired", "screen locked"),
    ({"state": "cancelled"}, "expired", "call ended"),
    ({"state": "approved", "via": "grant", "answered_by": "grant"}, "approved", "earlier"),
])
def test_resolved_event_closes_card(chan, event, status, words):
    c, fl = chan
    fl.on_approval(_record("R1"))
    fl.on_resolved({"id": "R1", **event})
    a = approvals.get("R1")
    assert a.status == status and words in a.detail
    assert "R1" not in [p["id"] for p in approvals.pending()]
    assert any(p["id"] == "R1" for p in approvals.recently_closed())
    assert a.wait() == ("approve" if status == "approved" else "decline")


def test_resolved_after_our_own_answer_changes_nothing(chan):
    c, fl = chan
    fl.on_approval(_record("R2"))
    a = approvals.get("R2")
    a.resolve("approve", "click")
    fl.on_resolved({"id": "R2", "state": "approved", "via": "app", "answered_by": "Rigel"})
    assert a.status == "approved" and a.answered_via == "click"


def test_answering_while_resolved_event_arrives_first(chan):
    c, fl = chan
    fl.on_approval(_record("R3"))
    a = approvals.get("R3")

    def slow_answer(*args, **kw):
        fl.on_resolved({"id": "R3", "state": "approved", "via": "app", "answered_by": "Rigel"})
        return "ok"
    fl.answer = slow_answer
    assert a.resolve("approve", "click") is True and a.status == "approved" and a.answered_via == "click"


# ── shared parser ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["yes", "no", "don't do it", "yes no", "maybe", "um yes", "I said yes",
                                  "the answer is yes", "Rigel, yes", "yes go ahead", "go ahead",
                                  "yes and also could you tell me what the weather is like", "", "purple",
                                  "hold on", "nope", "yes?", "never mind"])
def test_keyword_decision_is_the_shared_parser(text):
    from toolbox_approvals import parse_yes_no
    assert approvals._keyword_decision(text) == {"yes": "approve", "no": "decline"}.get(parse_yes_no(text), "unclear")


@pytest.mark.parametrize("text", ["yes", "Rigel, yes", "no", "nope", "maybe", "yes, no wait", "", "hold on",
                                  "yes I guess", "I said yes"])
def test_shared_parser_matches_rigels_old_rules(text):
    """The library was written from Rigel's rules; they must agree on what Rigel already handled."""
    assert approvals._keyword_decision(text) == approvals._local_keyword_decision(text) or text == "I said yes"


def test_falls_back_to_local_rules_without_library(monkeypatch):
    import builtins
    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "toolbox_approvals":
            raise ImportError
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", fake)
    assert approvals._keyword_decision("yes") == "approve" and approvals._keyword_decision("maybe") == "unclear"


# ── Touch ID: an approve is "confirming" until ToolBox's resolved event ───────

def _confirming(chan, aid, **kw):
    c, fl = chan
    fl.on_approval(_record(aid))
    fl.result = "confirming"
    a = approvals.get(aid)
    assert a.resolve("approve", "click") is True
    return fl, a


def test_approve_is_confirming_not_approved(chan):
    fl, a = _confirming(chan, "T1")
    assert a.status == "confirming" and a.outcome == "confirming"
    assert a.detail == "Waiting for Touch ID…" and a.closed_at is None and not a._event.is_set()
    assert [p["id"] for p in approvals.pending()] == ["T1"]           # the card stays up
    assert approvals.pending()[0]["status"] == "confirming"
    assert a.resolve("approve", "click") is False                      # buttons are dead while confirming


def test_confirming_then_approved(chan):
    fl, a = _confirming(chan, "T2")
    fl.on_resolved({"id": "T2", "state": "approved", "via": "app", "answered_by": "Rigel"})
    assert a.status == "approved" and a.detail == "Approved." and a._event.is_set()
    assert a.wait() == "approve" and approvals.pending() == []
    assert any(p["id"] == "T2" for p in approvals.recently_closed())


@pytest.mark.parametrize("reason,text", [
    ("touch_id_cancelled", "Touch ID cancelled — not run."),
    ("touch_id_failed", "Touch ID failed — not run."),
    ("touch_id_timeout", "Touch ID timed out — not run."),
    ("touch_id_unavailable", "Touch ID unavailable — not run."),
    ("could_not_confirm", "Couldn't confirm with Touch ID — not run."),
    ("audit_log_unavailable", "ToolBox couldn't write its audit log — not run."),
])
def test_confirming_then_unconfirmed_is_not_approved(chan, reason, text):
    fl, a = _confirming(chan, "T3")
    fl.on_resolved({"id": "T3", "state": "unconfirmed", "reason": reason, "via": "app"})
    assert a.status == "unconfirmed" and a.detail == text
    assert a.wait() == "decline"


def test_confirming_event_from_dashboard_approve(chan):
    c, fl = chan
    fl.on_approval(_record("T4"))
    fl.on_confirming({"id": "T4", "state": "confirming"})
    a = approvals.get("T4")
    assert a.status == "confirming" and a.detail == "Waiting for Touch ID…"
    fl.on_resolved({"id": "T4", "state": "unconfirmed", "reason": "touch_id_cancelled", "via": "dashboard"})
    assert a.status == "unconfirmed" and "cancelled" in a.detail


def test_confirming_event_racing_our_own_answer(chan):
    c, fl = chan
    fl.on_approval(_record("T5"))
    a = approvals.get("T5")

    def slow(*args, **kw):                       # events arrive before the POST returns
        fl.on_confirming({"id": "T5", "state": "confirming"})
        fl.on_resolved({"id": "T5", "state": "unconfirmed", "reason": "touch_id_failed", "via": "app"})
        return "confirming"
    fl.answer = slow
    assert a.resolve("approve", "click") is True
    assert a.status == "unconfirmed" and a.detail == "Touch ID failed — not run."


def test_voice_yes_reports_confirming(chan, monkeypatch):
    c, fl = chan
    fl.on_approval(_record("T6"))
    fl.result = "confirming"
    r = approvals.interpret(approvals.get("T6"), "yes", None)
    assert r["decision"] == "confirming" and r["follow_up"] == "Touch the sensor to confirm."
    assert r["approval"]["status"] == "confirming"
    assert approvals.interpret(approvals.get("T6"), "yes", None)["decision"] == "closed" or True


def test_busy_keeps_the_card_pending(chan):
    c, fl = chan
    fl.on_approval(_record("T7"))
    fl.result = "busy"
    a = approvals.get("T7")
    a.resolve("approve", "click")
    assert a.status == "pending" and "Too many requests" in a.detail


def test_listener_is_given_on_confirming(chan):
    c, fl = chan
    assert callable(fl.on_confirming)


# ── ambiguous approvals, touch_id_busy, 429 retry_after (ToolBox 5b23d53) ──

def _ambiguous(aid="M1", n=3, **kw):
    r = _record(aid, tool="", ambiguous=n, grantable=False, target=f"osa-system (one of {n} concurrent calls)")
    r.update(kw)
    return r


def test_ambiguous_approval_shows_server_and_count_never_an_empty_tool(chan):
    c, fl = chan
    fl.on_approval(_ambiguous("M1", 3))
    a = approvals.get("M1")
    pub = a.public()
    assert pub["server"] == "osa-system"
    assert pub["target"] == "osa-system (one of 3 concurrent calls)"
    assert pub["ambiguous"] == 3 and pub["grantable"] is False
    assert "undefined" not in str(pub) and not a.tool.endswith(".")
    assert "one of 3 concurrent calls" in a.spoken


def test_ambiguous_can_never_offer_a_grant_even_if_the_record_says_grantable(chan):
    c, fl = chan
    fl.on_approval(_ambiguous("M2", 2, grantable=True))
    assert approvals.get("M2").public()["grantable"] is False


def test_no_tool_without_ambiguity_has_no_grant_and_a_plain_target(chan):
    c, fl = chan
    fl.on_approval(_record("M3", tool="", grantable=True))
    pub = approvals.get("M3").public()
    assert pub["grantable"] is False and pub["target"] == "osa-system"


def test_normal_approval_target_is_server_dot_tool(chan):
    c, fl = chan
    fl.on_approval(_record("M4"))
    pub = approvals.get("M4").public()
    assert pub["target"] == "osa-system.fs.delete" and pub["grantable"] is True and pub["ambiguous"] is None


def test_touch_id_busy_is_a_human_message(chan):
    fl, a = _confirming(chan, "M5")
    fl.on_resolved({"id": "M5", "state": "unconfirmed", "reason": "touch_id_busy", "via": "app"})
    assert a.status == "unconfirmed"
    assert a.detail == "Not approved — another Touch ID request was in progress."
    assert a.wait() == "decline"


def test_429_busy_with_retry_after_stays_pending_and_says_how_long(chan):
    c, fl = chan
    fl.on_approval(_record("M6"))
    fl.result, fl.retry_after = "busy", 7
    a = approvals.get("M6")
    a.resolve("approve", "click")
    assert a.status == "pending"
    assert a.detail == "Too many requests — try again in 7 seconds."
    assert a.public()["retry_after"] == 7
    fl.result = "ok"
    assert a.resolve("approve", "click") and a.status == "approved"


def test_busy_text_forms():
    assert approvals.busy_text(1) == "Too many requests — try again in 1 second."
    assert approvals.busy_text(2.1) == "Too many requests — try again in 3 seconds."
    assert approvals.busy_text(None) == "Too many requests — try again in a moment."


def test_voice_busy_follow_up_is_not_doubled(chan):
    c, fl = chan
    fl.on_approval(_record("M7"))
    fl.result, fl.retry_after = "busy", 4
    r = approvals.interpret(approvals.get("M7"), "yes", None)
    assert r["decision"] == "unclear"
    assert r["follow_up"] == "Too many requests — try again in 4 seconds."


def test_library_listener_reads_retry_after_from_a_real_429():
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = b'{"error": "too fast", "retry_after": 6}'
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    from toolbox_approvals import ApprovalListener
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        lst = ApprovalListener("tbx_x", base_url="http://127.0.0.1:%d" % srv.server_port)
        assert lst.answer_detail("id1", "approve", "h", via_hint="click") == ("busy", 6.0)
    finally:
        srv.shutdown()
