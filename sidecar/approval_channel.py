"""Rigel's side of ToolBox's approval channel.

ToolBox brokers each approval a backend asks for and pushes it to the calling
app over an authenticated SSE stream (protocol: ToolBox ``docs/APPROVALS.md``;
client: the ``toolbox_approvals`` package). This module runs one
``ApprovalListener`` for the sidecar's lifetime and connects it to
``approvals.py``:

  approval event  -> ``approvals.open_channel_approval`` (the same console card
                     and spoken prompt as before, showing ToolBox's exact text)
  the desktop shows/speaks it -> ``presented(id)`` (ToolBox grants more time)
  click / voice answer        -> ``answer(id, approve|deny, text_hash, via_hint,
                                 grant_minutes)``; ToolBox's verdict (ok,
                                 too_late, conflict, ...) decides the card
  confirming event -> an approve was taken, Touch ID is up: the card says
                     "Waiting for Touch ID…" with its buttons disabled
  resolved event  -> the card closes ("answered on the dashboard", "expired")

Without an app token there is no stream: approvals go to the ToolBox dashboard,
and ``status()`` says so (shown in Settings -> ToolBox).
"""
from __future__ import annotations

import logging
import threading
from typing import Any, Callable

from sidecar import approvals, keychain

logger = logging.getLogger("rigel.approvals")

NO_TOKEN_HELP = ("No ToolBox app token is set, so approvals go to the ToolBox dashboard until one is. "
                 "Run `toolbox token Rigel` and store it in the Keychain (see docs/features/toolbox.md).")

_VIA = {"click": "click", "voice": "voice", "typed": "text", "text": "text"}


class ApprovalChannel:
    def __init__(self, listener_factory: Callable[..., Any] | None = None,
                 token_fn: Callable[[], str | None] = keychain.toolbox_app_token) -> None:
        self._factory = listener_factory
        self._token_fn = token_fn
        self._listener: Any = None
        self._lock = threading.Lock()
        self._state = "stopped"        # stopped | disabled | no_token | no_library | connecting | listening | error
        self._detail: str | None = None

    # ── lifecycle ────────────────────────────────────────────────────────

    def start(self, enabled: bool = True, base_url: str | None = None) -> None:
        self.stop()
        if not enabled:
            self._set("disabled", "ToolBox is switched off in Settings.")
            return
        token = self._token_fn()
        if not token:
            logger.warning(NO_TOKEN_HELP)
            self._set("no_token", NO_TOKEN_HELP)
            return
        factory = self._factory
        if factory is None:
            try:
                from toolbox_approvals import ApprovalListener
                factory = ApprovalListener
            except ImportError:
                msg = "The toolbox_approvals library isn't installed (pip install -r sidecar/requirements.txt)."
                logger.error(msg)
                self._set("no_library", msg)
                return
        self._set("connecting", None)
        listener = factory(token, base_url=base_url, on_approval=self._on_approval,
                           on_resolved=self._on_resolved, on_status=self._on_status,
                           on_confirming=self._on_confirming)
        with self._lock:
            self._listener = listener
        listener.start()
        logger.info("ToolBox approval channel started")

    def stop(self) -> None:
        with self._lock:
            listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:  # noqa: BLE001
                logger.exception("stopping the approval listener")
        self._set("stopped", None)

    def _set(self, state: str, detail: str | None) -> None:
        with self._lock:
            self._state, self._detail = state, detail

    def status(self) -> dict:
        with self._lock:
            return {"state": self._state, "detail": self._detail}

    # ── listener callbacks (the listener's thread: keep them short) ──────

    def _on_status(self, connected: bool, error: str | None) -> None:
        if connected:
            self._set("listening", None)
        else:
            hint = " The app token was refused: mint a new one with `toolbox token Rigel`." if error and "401" in error else ""
            self._set("error", f"Can't reach ToolBox's approval channel ({error or 'disconnected'}).{hint}")
            logger.warning("approval channel down: %s", error)

    def _on_approval(self, record: dict) -> None:
        aid, text_hash = str(record["id"]), record.get("text_hash")

        def responder(decision: str, via: str, grant_minutes: int | None) -> str:
            listener = self._listener
            if listener is None:
                return "error"
            result, retry_after = listener.answer_detail(
                aid, "approve" if decision == "approve" else "deny", text_hash,
                grant_minutes=grant_minutes, via_hint=_VIA.get(via, "click"))
            if result == "busy":   # 429: keep how long ToolBox wants us to wait (the card says it)
                a = approvals.get(aid)
                if a is not None:
                    a.retry_after = retry_after
            return result

        approvals.open_channel_approval(record, responder)

    def _on_confirming(self, record: dict) -> None:
        approvals.confirming_from_event(record)

    def _on_resolved(self, event: dict) -> None:
        approvals.close_from_event(event)

    # ── called by the desktop's endpoints ────────────────────────────────

    def refresh_deadlines(self) -> None:
        """ToolBox moves a deadline once (after ``presented``) with an update
        event the listener keeps in ``pending``; copy it onto our approvals."""
        listener = self._listener
        for aid, rec in dict(getattr(listener, "pending", None) or {}).items():
            a = approvals.get(aid)
            if a is not None and rec.get("deadline") is not None:
                a.deadline = rec["deadline"]

    def presented(self, approval_id: str) -> None:
        """The card is up / the question is being spoken. Once per approval."""
        a = approvals.get(approval_id)
        listener = self._listener
        if a is None or listener is None or a.responder is None or a.presented or a.status != "pending":
            return
        a.presented = True
        result = listener.presented(approval_id)
        logger.info("approval %s presented -> %s", approval_id, result)


_CHANNEL = ApprovalChannel()


def channel() -> ApprovalChannel:
    return _CHANNEL
