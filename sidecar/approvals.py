"""ToolBox approvals — the human-in-the-loop half of a gated tool call.

When a server behind ToolBox wants permission (osa-system's gated tools),
ToolBox brokers the approval and pushes it to Rigel over its authenticated
approval channel (``approval_channel.py``, protocol: ToolBox
``docs/APPROVALS.md``), which opens an ``Approval`` here. The desktop polls
``pending()``, shows the card with the exact text ToolBox sent, speaks
``spoken``, and answers through ``resolve()`` (click) or ``interpret()``
(voice / free text). A channel approval's ``responder`` posts the answer back
to ToolBox, and ToolBox's reply (ok, too late, already answered...) decides
the final status. (The older MCP-elicitation path is retired.)

Safety rules (approval-gate-validation):
  * The only way to approve is an explicit answer: a click on Approve, or an
    utterance that ``interpret()`` classifies as a clear yes. No default
    action, no auto-approve, no whitelist for ToolBox tools.
  * Anything ambiguous is ``unclear``, never ``approve`` — Rigel asks a
    follow-up question instead (Tony, 2026-11-15: "be flexible, and ask
    follow-up questions if you're not sure of the intent").
  * A mixed answer ("yes— no wait") is unclear, and negation wins over any
    keyword match for approval only if it's unambiguous.
  * Time limits belong to ToolBox now (default 45 s, +45 s once Rigel says
    the question is in front of the person). A late answer comes back
    ``too_late`` and the approval shows as expired. Rigel adds no timeout.
"""
from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

_LOCK = threading.Lock()
_APPROVALS: dict[str, "Approval"] = {}
_ORDER: list[str] = []
_KEEP = 50  # resolved approvals kept around for the desktop to read back

# Audit trail: every approval's open, answer and expiry is logged, so a
# decision can always be traced to how it was given (click, voice or typed).
logger = logging.getLogger("rigel.approvals")

WAITING_TOUCH_ID = "Waiting for Touch ID…"
CONFIRM_SPOKEN = "Touch the sensor to confirm."
# Why a yes that Touch ID didn't confirm did not run (ToolBox reason codes).
UNCONFIRMED_DETAIL = {
    "touch_id_cancelled": "Touch ID cancelled — not run.",
    "touch_id_failed": "Touch ID failed — not run.",
    "touch_id_timeout": "Touch ID timed out — not run.",
    "touch_id_unavailable": "Touch ID unavailable — not run.",
    "touch_id_busy": "Not approved — another Touch ID request was in progress.",
    "could_not_confirm": "Couldn't confirm with Touch ID — not run.",
    "audit_log_unavailable": "ToolBox couldn't write its audit log — not run.",
}


def busy_text(retry_after: object = None) -> str:
    """A 429 from ToolBox (approves of unverified approvals are rate-limited)."""
    try:
        n = max(1, math.ceil(float(retry_after)))   # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "Too many requests — try again in a moment."
    return f"Too many requests — try again in {n} second{'' if n == 1 else 's'}."


def display_target(server: str, tool: str, ambiguous: int | None) -> str:
    """What the card and the voice call the thing asking. An ambiguous
    approval (one of N concurrent calls) has no tool: never 'server.'."""
    if ambiguous:
        return f"{server or 'ToolBox'} (one of {ambiguous} concurrent calls)"
    return f"{server}.{tool}" if server and tool else (server or tool or "ToolBox")


@dataclass
class Approval:
    id: str
    tool: str
    message: str
    schema: dict
    spoken: str
    created_at: str
    status: str = "pending"        # pending | confirming | approved | declined | expired | unconfirmed
    answered_via: str | None = None  # click | voice | typed
    detail: str | None = None
    follow_ups: int = 0
    # Channel approvals (from ToolBox's approval stream). A plain Approval has
    # none of these and resolves locally.
    text_hash: str | None = None
    deadline: float | None = None      # Unix seconds, ToolBox's clock
    grantable: bool = False
    outcome: str | None = None         # ok | confirming | busy | too_late | conflict | mismatch | forbidden | error
    closed_at: float | None = None     # time.time() when it left "pending"
    full_text: str = ""                # what "read it" speaks
    presented: bool = False
    server: str = ""                   # the server that asked (empty tool means ambiguous or unknown)
    ambiguous: int | None = None       # N when one of N concurrent calls asked and ToolBox can't tell which
    retry_after: float | None = None   # seconds, from a 429 (busy)
    responder: Callable[[str, str, int | None], str] | None = field(default=None, repr=False)
    _answering: bool = field(default=False, repr=False)
    _held: dict | None = field(default=None, repr=False)   # a resolved event that raced our own answer
    _event: threading.Event = field(default_factory=threading.Event, repr=False)

    def wait(self) -> str:
        """Block until answered or expired. Returns 'approve' only on approval."""
        self._event.wait()
        return "approve" if self.status == "approved" else "decline"

    def resolve(self, decision: str, via: str, grant_minutes: int | None = None) -> bool:
        """Apply an answer. False only if it was already closed. For a channel
        approval the answer goes to ToolBox first and ToolBox's reply decides
        the status; on a retryable failure the approval stays pending with
        ``outcome`` and ``detail`` saying why."""
        with _LOCK:
            if self.status != "pending":
                return False
            responder = self.responder
            if responder is not None:
                self._answering = True
        if responder is None:
            with _LOCK:
                self.status = "approved" if decision == "approve" else "declined"
                self.answered_via = via
                self.closed_at = time.time()
            logger.info("approval %s %s via=%s tool=%s", self.id, self.status, via, self.tool)
            self._event.set()
            return True
        try:
            result = responder(decision, via, grant_minutes if decision == "approve" else None)
        except Exception as e:  # noqa: BLE001 — never leave the card stuck on a bug
            logger.warning("approval %s answer failed: %r", self.id, e)
            result = "error"
        finally:
            self._answering = False
        with _LOCK:
            if self.status != "pending":      # ToolBox's confirming/resolved event got here first
                if self.status == "confirming" and result == "confirming":
                    self.answered_via = via
                    held, self._held = self._held, None
                    if held is not None:
                        self._apply_resolved(held)
                        self._event.set()
                return result in ("ok", "confirming")
            self.outcome = result
            if result == "ok":
                self.status = "approved" if decision == "approve" else "declined"
                self.answered_via = via
            elif result == "confirming":
                # An approve was taken: ToolBox is showing Touch ID. Not final;
                # the ``resolved`` event decides (approved, or unconfirmed).
                self.status = "confirming"
                self.answered_via = via
                self.detail = WAITING_TOUCH_ID
            elif result == "too_late":
                self.status = "expired"
                self.detail = "Too late: the time ran out, so ToolBox declined it."
            elif result == "conflict":
                self.status = "expired"
                self.detail = "Already answered somewhere else."
            elif result == "mismatch":
                self.detail = "The request changed before your answer arrived. Nothing was answered; read the card again."
            elif result == "forbidden":
                self.detail = "ToolBox refused Rigel's answer (check the app token). You can still answer on the ToolBox dashboard."
            elif result == "busy":
                self.detail = busy_text(self.retry_after)
            else:
                self.detail = "Couldn't reach ToolBox to send your answer. Try again, or use the ToolBox dashboard."
            held, self._held = self._held, None
            if self.status == "confirming" and held is not None:
                self._apply_resolved(held)         # Touch ID finished before ToolBox's reply reached us
            if self.status not in ("pending", "confirming"):
                self.closed_at = time.time()
        logger.info("approval %s answer=%s via=%s result=%s status=%s tool=%s",
                    self.id, decision, via, result, self.status, self.tool)
        if self.status not in ("pending", "confirming"):
            self._event.set()
        return True

    def mark_confirming(self) -> None:
        """ToolBox's ``confirming`` event: someone approved (here, or on the
        dashboard) and Touch ID is up on the Mac. Buttons stay disabled until
        ``resolved`` says how it ended."""
        with _LOCK:
            if self.status != "pending":
                return
            self.status = "confirming"
            self.detail = WAITING_TOUCH_ID
        logger.info("approval %s confirming (Touch ID) tool=%s", self.id, self.tool)

    def _apply_resolved(self, event: dict) -> None:
        """Final state from a ``resolved`` event. Caller holds _LOCK."""
        state = str(event.get("state") or "")
        by = str(event.get("answered_by") or "")
        via = str(event.get("via") or "")
        reason = event.get("reason")
        was_confirming = self.status == "confirming"
        if state == "approved":
            self.status = "approved"
        elif state == "denied":
            self.status = "declined"
        elif state == "unconfirmed":
            self.status = "unconfirmed"
        else:
            self.status = "expired"
        self.answered_via = via or self.answered_via
        if state == "unconfirmed":
            self.detail = UNCONFIRMED_DETAIL.get(str(reason), "Touch ID didn't confirm it — not run.")
        elif state == "approved" and was_confirming:
            self.detail = "Approved."
        elif via == "dashboard":
            self.detail = "Answered on the ToolBox dashboard."
        elif via == "grant":
            self.detail = "Allowed by an earlier \"allow for a few minutes\" choice."
        elif state == "expired":
            self.detail = "Expired: no answer in time, so it was declined."
        elif state == "could_not_ask":
            self.detail = "ToolBox couldn't ask" + (f": {reason}" if reason else ".")
        elif state == "cancelled":
            self.detail = "The call ended" + (f": {reason}" if reason else ".")
        elif by:
            self.detail = f"Answered by {by}."
        self.closed_at = time.time()

    def close_from_toolbox(self, event: dict) -> None:
        """ToolBox says this approval is resolved (``resolved`` event): close
        the card, whoever answered. Ignored while our own answer is in flight
        (``resolve`` then finalises it with the same facts)."""
        with _LOCK:
            if self.status not in ("pending", "confirming"):
                return
            if self._answering and str(event.get("via") or "") == "app":
                self._held = event      # our own answer is in flight: resolve() applies this after it
                return
            self._apply_resolved(event)
        state, via = event.get("state"), event.get("via")
        logger.info("approval %s closed by ToolBox state=%s via=%s tool=%s", self.id, state, via, self.tool)
        self._event.set()

    def expire_if_pending(self, detail: str) -> None:
        with _LOCK:
            if self.status != "pending":
                return
            self.status = "expired"
            self.detail = detail
            self.closed_at = time.time()
        logger.info("approval %s expired tool=%s: %s", self.id, self.tool, detail)
        self._event.set()

    def public(self) -> dict:
        return {
            "id": self.id,
            "tool": self.tool,
            "server": self.server or self.tool.split(".", 1)[0],
            "target": display_target(self.server or self.tool.split(".", 1)[0],
                                     self.tool.split(".", 1)[1] if "." in self.tool else "", self.ambiguous),
            "ambiguous": self.ambiguous,
            "retry_after": self.retry_after,
            "message": self.message,
            "spoken": self.spoken,
            "created_at": self.created_at,
            "status": self.status,
            "answered_via": self.answered_via,
            "detail": self.detail,
            "outcome": self.outcome,
            "deadline": self.deadline,
            "grantable": self.grantable,
            "remote": self.responder is not None,
        }


# ── creation / lookup ──────────────────────────────────────────────────────

def _spoken_summary(tool: str, message: str) -> str:
    """One sentence Rigel says out loud. osa-system's message is
    'osa-system wants to run: fs.delete [irreversible]' then '  key: value'
    lines; we keep the action and the first argument."""
    lines = [ln.strip() for ln in message.splitlines() if ln.strip()]
    short_tool = tool.split(".", 1)[-1].replace("_", " ").replace(".", " ")
    risk = ""
    m = re.search(r"\[(\w[\w-]*)\]", lines[0]) if lines else None
    if m:
        risk = f" It's {m.group(1)}."
    target = ""
    for ln in lines[1:]:
        if ":" in ln and not ln.lower().startswith("details"):
            target = ln.split(":", 1)[1].strip()
            break
    if len(target) > 80:
        target = target[:77] + "…"
    what = f"{short_tool} on {target}" if target else short_tool
    return f"I need your OK to run {what}.{risk} Should I go ahead?"


def open_approval(tool: str, message: str, schema: dict) -> Approval:
    a = Approval(
        id=uuid.uuid4().hex[:10],
        tool=tool,
        message=message,
        schema=schema or {},
        spoken=_spoken_summary(tool, message),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    logger.info("approval %s opened tool=%s", a.id, a.tool)
    _register(a)
    return a


def _register(a: Approval) -> None:
    with _LOCK:
        _APPROVALS[a.id] = a
        _ORDER.append(a.id)
        while len(_ORDER) > _KEEP:
            old = _APPROVALS.get(_ORDER[0])
            if old is not None and old.status == "pending":
                break
            _APPROVALS.pop(_ORDER.pop(0), None)


def open_channel_approval(record: dict, responder: Callable[[str, str, int | None], str]) -> Approval:
    """Open (or update) the approval for a ToolBox ``approval`` event. The same
    id again only moves the deadline (ToolBox does that on ``presented``), so a
    second card is never made. The text shown and spoken is ToolBox's own."""
    from toolbox_approvals import summarize_for_voice  # the shared library

    aid = str(record["id"])
    with _LOCK:
        existing = _APPROVALS.get(aid)
        if existing is not None:
            if record.get("deadline") is not None:
                existing.deadline = record.get("deadline")
            return existing
    message = str(record.get("message") or "")
    server, tool = str(record.get("server") or ""), str(record.get("tool") or "")
    spoken_core, is_full = summarize_for_voice(message)
    try:
        ambiguous = int(record.get("ambiguous") or 0) or None
    except (TypeError, ValueError):
        ambiguous = None
    if ambiguous:
        tool = ""     # ToolBox can't tell which call asked: never name one
    who = f" This is from {display_target(server, tool, ambiguous)}." if ambiguous else ""
    spoken = f"I need your OK.{who} {spoken_core}" + (" Should I go ahead?" if is_full else "")
    a = Approval(
        id=aid,
        tool=f"{server}.{tool}" if server and tool else (server or tool),
        message=message,
        schema=record.get("schema") or {},
        spoken=spoken,
        created_at=datetime.now(timezone.utc).isoformat(),
        text_hash=record.get("text_hash"),
        deadline=record.get("deadline"),
        grantable=bool(record.get("grantable")) and not ambiguous and bool(tool),
        server=server,
        ambiguous=ambiguous,
        full_text=" ".join(message.split()),
        responder=responder,
    )
    logger.info("approval %s opened tool=%s source=toolbox-channel app=%s", a.id, a.tool, record.get("app"))
    _register(a)
    return a


def confirming_from_event(record: dict) -> Approval | None:
    a = get(str(record.get("id") or ""))
    if a is not None:
        a.mark_confirming()
    return a


def close_from_event(event: dict) -> Approval | None:
    a = get(str(event.get("id") or ""))
    if a is not None:
        a.close_from_toolbox(event)
    return a


def recently_closed(seconds: float = 20.0) -> list[dict]:
    """Approvals that left 'pending' in the last few seconds, so the desktop can
    say why a card went away (answered on the dashboard, expired...)."""
    cutoff = time.time() - seconds
    with _LOCK:
        return [_APPROVALS[i].public() for i in _ORDER
                if _APPROVALS[i].closed_at and _APPROVALS[i].closed_at >= cutoff]


def get(approval_id: str) -> Approval | None:
    with _LOCK:
        return _APPROVALS.get(approval_id)


def pending() -> list[dict]:
    with _LOCK:
        return [_APPROVALS[i].public() for i in _ORDER if _APPROVALS[i].status in ("pending", "confirming")]


def snapshot_ids() -> set[str]:
    with _LOCK:
        return set(_ORDER)


def opened_since(before: set[str]) -> list[Approval]:
    with _LOCK:
        return [_APPROVALS[i] for i in _ORDER if i not in before]


def accept_content(schema: dict) -> dict:
    """Fill the server's requested form for an approval. Every boolean field
    becomes True (osa-system asks for {approve: boolean}); other fields take
    their schema default if one exists. Only ever called after an explicit yes."""
    content: dict = {}
    for name, prop in ((schema or {}).get("properties") or {}).items():
        if not isinstance(prop, dict):
            continue
        if prop.get("type") == "boolean":
            content[name] = True
        elif "default" in prop:
            content[name] = prop["default"]
    return content


# ── interpreting a spoken / typed answer ───────────────────────────────────

_YES = re.compile(
    r"^(?:yes|yeah|yep|yup|ya|sure|ok|okay|alright|all right|affirmative|correct|"
    r"approve|approved|confirm|confirmed|go ahead|go for it|do it|proceed|please do|"
    r"absolutely|definitely|of course|sounds good|that's fine|that is fine|fine|"
    r"yes please|yes do it|yes go ahead)\b",
    re.I,
)
_NO = re.compile(
    r"\b(?:no|nope|nah|don't|do not|stop|cancel|decline|deny|denied|never mind|nevermind|"
    r"abort|negative|not now|leave it|forget it|skip it|reject)\b",
    re.I,
)
# "hold on" / "wait" usually mean "let me think", not "no": ask again.
_HEDGE = re.compile(
    r"\b(?:maybe|i guess|i think|not sure|perhaps|probably|hmm+|um+|uh+|hold on|wait|let me think)\b|\?$", re.I)


def _normalize(text: str) -> str:
    t = re.sub(r"[.!,]+", " ", text.strip()).strip()
    return re.sub(r"^(?:rigel|um+|uh+|so|well)\s+", "", t, flags=re.I).strip()


# Grunts, hums and fillers. Speech-to-text turns room noise and TV sound into
# these ("Mm-hmm", "Ugh"), so they must never reach the language model.
_FILLER_WORD = re.compile(
    r"^(?:m+|h+m+|m+h+m+|mm-?hmm+|uh-?huh|u+h+|u+m+|a+h+|o+h+|e+h+|e+r+|u+g+h+|huh|hm+)$", re.I)


def _is_filler(text: str) -> bool:
    words = [w for w in re.split(r"[\s.,!?;:…\-]+", text.strip()) if w and not re.fullmatch(r"[\W_]+", w)]
    return not words or all(_FILLER_WORD.fullmatch(w) for w in words)


def _clear_yes_start(text: str) -> bool:
    """True only for an answer that starts with a yes word and has no
    negation and no hedge. The only shape the language model may approve."""
    return bool(_YES.search(_normalize(text))) and not _NO.search(text) and not _HEDGE.search(text.strip())


def _local_keyword_decision(text: str) -> str:
    """Rigel's original rules, kept only as a fallback if the shared library
    isn't installed. ``toolbox_approvals.parse_yes_no`` was written from these."""
    t = _normalize(text)
    if not t:
        return "unclear"
    yes = bool(_YES.search(t))
    no = bool(_NO.search(t))
    if _HEDGE.search(text.strip()):
        return "unclear"
    if yes and not no:
        return "approve" if len(text.split()) <= 6 else "unclear"
    if no and not yes:
        return "decline"
    return "unclear"


def _keyword_decision(text: str) -> str:
    """approve | decline | unclear, by the shared rules (ToolBox's
    ``toolbox_approvals.parse_yes_no``, the same ones Fritz uses). Falls back
    to the local copy if the library is missing; unclear is always safe."""
    try:
        from toolbox_approvals import parse_yes_no
    except ImportError:
        logger.warning("toolbox_approvals not installed; using Rigel's local yes/no rules")
        return _local_keyword_decision(text)
    return {"yes": "approve", "no": "decline"}.get(parse_yes_no(text), "unclear")


_CLASSIFY_PROMPT = (
    "You decide whether a user approved an action. Rigel asked: {question!r}. "
    "The user answered (speech-to-text, may have errors): {answer!r}. "
    "Return JSON {{\"decision\": \"approve\"|\"decline\"|\"unclear\", \"follow_up\": \"<short question or empty>\"}}. "
    "Only 'approve' if the answer clearly and unambiguously agrees. Any doubt, hedging, a question back, "
    "or an unrelated reply is 'unclear', and then follow_up is one short spoken question that helps them answer "
    "(e.g. restate what will happen and ask yes or no). 'decline' if they refuse or want to stop."
)


def _llm_decision(question: str, answer: str, llm_config: dict | None) -> tuple[str, str]:
    from sidecar import llm_providers  # local import: keep this module light for tests

    provider = (llm_config or {}).get("provider", "stub")
    prompt = _CLASSIFY_PROMPT.format(question=question, answer=answer)
    try:
        if provider == "claude":
            raw = llm_providers.claude_json(prompt, llm_config["claude_model"], _DECISION_SCHEMA)
        elif provider == "ollama":
            raw = llm_providers.ollama_json(
                prompt, llm_config["ollama_model"],
                llm_config.get("ollama_host", llm_providers.DEFAULT_OLLAMA_HOST),
            )
        else:
            return "unclear", ""
        data = json.loads(raw)
    except Exception:  # noqa: BLE001 — a classifier failure must never approve
        return "unclear", ""
    decision = data.get("decision") if isinstance(data, dict) else None
    if decision not in ("approve", "decline", "unclear"):
        decision = "unclear"
    follow_up = str(data.get("follow_up") or "") if isinstance(data, dict) else ""
    return decision, follow_up


_DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["approve", "decline", "unclear"]},
        "follow_up": {"type": "string"},
    },
    "required": ["decision", "follow_up"],
    "additionalProperties": False,
}


_READ_IT = re.compile(r"\bread (?:it|that|all|the (?:whole|full)\b)", re.I)


def interpret(approval: Approval, text: str, llm_config: dict | None, via: str = "voice") -> dict:
    """Classify a free-form answer. Applies it if clear; otherwise returns a
    follow-up question. Keyword match first (fast, deterministic); the LLM
    is consulted only when keywords can't decide. A keyword 'approve' is
    trusted only for short answers — a long sentence goes to the LLM."""
    decision = _keyword_decision(text)
    logger.info("approval %s heard via=%s text=%r keyword=%s", approval.id, via, text, decision)
    follow_up = ""
    if decision == "unclear" and approval.full_text and _READ_IT.search(text):
        # "Say 'read it' to hear all": the full text, then the question again.
        return {"decision": "unclear", "follow_up": f"{approval.full_text} Should I go ahead?",
                "approval": approval.public()}
    if decision == "unclear" and not _is_filler(text):
        decision, follow_up = _llm_decision(approval.spoken, text, llm_config)
        # Approval is for a clear yes only. A model that says "approve" about
        # a grunt, noise or a hedged or mixed answer is downgraded to unclear.
        if decision == "approve" and not _clear_yes_start(text):
            decision = "unclear"
    if decision in ("approve", "decline"):
        applied = approval.resolve(decision, via)
        if applied and approval.status == "confirming":
            # An approve is not final: Touch ID is up on the Mac.
            return {"decision": "confirming", "status": "confirming", "follow_up": CONFIRM_SPOKEN,
                    "approval": approval.public()}
        if not applied or approval.status not in ("approved", "declined"):
            if approval.status == "pending":   # ToolBox couldn't take the answer; say so, ask again
                return {"decision": "unclear", "approval": approval.public(),
                        "follow_up": (approval.detail or "I couldn't send that answer.")
                                     + ("" if approval.outcome == "busy" else " Please try again.")}
            return {"decision": "closed", "status": approval.status, "approval": approval.public()}
        return {"decision": decision, "status": approval.status, "approval": approval.public()}
    approval.follow_ups += 1
    # Rigel's own wording, not the model's: a small model's follow-up was
    # garbled live ("That means you'll delete a file permanently"). The
    # model only classifies; the question always restates exactly what
    # will run, which is the one thing the user needs to decide.
    follow_up = (
        "Sorry, I didn't catch that. " + approval.spoken
        if approval.follow_ups == 1
        else "I still need a clear yes or no. " + approval.spoken
    )
    return {"decision": "unclear", "follow_up": follow_up, "approval": approval.public()}
