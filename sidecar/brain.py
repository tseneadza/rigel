"""Rigel's brain — turns user text into a reply + a list of command intents.

``respond(text, llm_config)`` returns ``(reply, commands)`` where ``commands``
is a list of ``{action, args}`` dicts. Every provider, stub or LLM, only
detects intent — it never executes anything itself. Execution (behind an
explicit approval step) lives in ``executor.py``, wired up in ``app.py``.

When ``llm_config`` selects a real provider (Claude or Ollama, see
``llm_providers.py``), that provider produces both the reply and the
commands. If the provider call fails for any reason (no API key, model
unreachable, bad JSON back), this module falls back to the original regex
stub rather than leaving the user without a reply.

On top of that shared four-verb pass (open/close app, create/delete file),
``respond()`` separately checks whether ``text`` matches a registered
``AppHandler`` (see ``sidecar/handlers/``) — an app's own richer vocabulary
("new tab in Chrome") that the shared schema can't express. A match adds
one or more ``app_action`` commands via that handler's own scoped Claude
call (``_app_commands``); it never replaces or blocks the shared pass's
reply and commands, only adds to them.

Before any of that, ``respond()`` also checks for a "what apps are open"
style query and answers it directly (``_running_apps_reply``) — a pure
read, so it skips the provider entirely (no LLM call needed for a fully
deterministic answer) and never produces a command, so it's never
approval-gated.

Last, if nothing above produced any commands at all, ``respond()`` tries
one more thing before returning: ``_menu_action_commands`` (App Menu
Actions, see ``docs/proposals/menu-actions.md``) fuzzy-matches ``text``
against the resolved target app's real menu bar. A single confident match
becomes a real ``click_menu_item`` command — approval-gated through
``executor.py`` exactly like any other command (Slice 4). A no-match or a
genuine tie between multiple candidates produces no command (there's
nothing safe to act on) but still appends an informational note to the
reply, same as Slice 3's read-only behavior — there's no approval card to
represent "I'm not sure which of these you meant." Also no LLM call: app
resolution, menu discovery, and fuzzy matching are all deterministic.
"""
from __future__ import annotations

import logging
import re

from sidecar import llm_providers
from sidecar.handlers import menu_actions, registry

logger = logging.getLogger(__name__)

# Naive intent patterns — enough to prove the log-every-command path end to end.
# A real parser (LLM tool-calling) replaces this wholesale later.
# close_app recognizes "close", "quit", "terminate" and the synonyms people
# actually say ("kill Chrome", "shut down Slack", "exit Preview").
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("open_app",    re.compile(r"\bopen\s+(?P<target>.+)", re.I)),
    ("close_app",   re.compile(r"\b(?:close|quit|terminate|exit|kill|shut down)\s+(?P<target>.+)", re.I)),
    ("create_file", re.compile(r"\bcreate\s+(?:a\s+)?(?:new\s+)?file\s+(?:named\s+)?(?P<target>.+)", re.I)),
    ("delete_file", re.compile(r"\bdelete\s+(?P<target>.+)", re.I)),
]

# The patterns above capture everything after the verb, so natural phrasing
# ("close the Chrome app", "quit Chrome now", "terminate Slack please") drags
# filler words into the target and breaks the exact-name match `executor.py`
# needs (`open -a "the Chrome app"` won't resolve). Strip it off the capture.
# %%
_LEADING_FILLER = re.compile(r"^(?:the|a|an|my|out of)\s+", re.I)
# %%

_TRAILING_FILLER = re.compile(r"(?:\s+(?:app|application|now|please|for me))+$", re.I)

# Matches "what apps are open", "which applications are running", "what's
# open", etc. Deliberately narrow (an app/application noun, or the "what's
# open" short form) so it doesn't fire on unrelated uses of "open"/"running"
# elsewhere in a sentence — this bypasses the LLM entirely, so a false match
# would silently swallow a real request instead of just answering it wrong.
_RUNNING_APPS_QUERY = re.compile(
    r"\b(?:what|which)(?:'s|\s+is|\s+are)?\s+(?:apps?|applications?)\s+(?:are\s+|is\s+)?(?:open|running)\b"
    r"|\bwhat'?s\s+(?:open|running)\b",
    re.I,
)

# Cheap pre-filter for _menu_action_note(): resolving a target app and
# walking its full menu bar is a real AppleScript round trip (467 items for
# a real iTerm2, timed live during Slice 1/2 testing) — worth paying only
# when the phrase plausibly names an action at all. Plain conversation
# ("thanks", "how's it going") never reaches menu_actions because of this
# gate, not because fuzzy_match() would happen to score it low.
_MENU_ACTION_VERB_HINT = re.compile(
    r"\b(close|open|new|save|copy|paste|cut|undo|redo|print|export|import|"
    r"quit|minimize|maximize|zoom|find|search|show|hide|start|stop|create|"
    r"delete|clear|duplicate|split|merge|switch|toggle|enable|disable|reset)\b",
    re.I,
)

# The "<Provider> ...: " label llm_providers puts in front of LLMError text
# ("Claude connection error: ", "Ollama unreachable at http://x: ").
_PROVIDER_LABEL = re.compile(r"^(?:Claude|Ollama)\b[^:]*:\s*")


# %%
def _clean_target(raw: str) -> str:
    target = raw.strip(" .!?\"'")
    target = _TRAILING_FILLER.sub("", target)
    target = _LEADING_FILLER.sub("", target)
    return target.strip(" .!?\"'")


# %%
def detect_commands(text: str) -> list[dict]:
    """Return command intents found in ``text`` as ``{action, args}`` dicts."""
    commands: list[dict] = []
    for action, pattern in _PATTERNS:
        m = pattern.search(text)
        if m:
            commands.append({"action": action, "args": {"target": _clean_target(m.group("target"))}})
    return commands


def _stub_respond(text: str, brain_down: str | None = None) -> tuple[str, list[dict]]:
    """The original regex-based stub. Pure + deterministic; also the fallback
    when a configured LLM provider is unavailable. ``brain_down`` is the
    notice to give in that fallback case, so the user hears that the real
    brain failed instead of a reply that looks like a normal one (seen live
    2026-12-14: a usage-limited API key made every turn "Nothing to act on")."""
    commands = detect_commands(text)

    if not text:
        return ("Standing by.", commands)

    if commands:
        actions = ", ".join(c["action"].replace("_", " ") for c in commands)
        reply = (
            f"Understood. I've logged that and I'm waiting on your approval to "
            f"{actions} — check the console. What's next?"
        )
        if brain_down:
            reply = f"{brain_down} {reply}"
    elif brain_down:
        reply = brain_down
    else:
        reply = f'Received: "{text}". Nothing to act on there — '\
                f"for now I'm logging our conversation. What is our next objective?"
    return (reply, commands)


def _error_message(err: Exception) -> str:
    """The provider's own one-line message for ``err``, without the SDK's
    "Error code: 400 - {...}" wrapping when the API sent a structured body,
    and without ``llm_providers``' log label ("Claude connection error: ")
    otherwise, so the spoken notice doesn't say "Claude" twice."""
    body = getattr(err.__cause__, "body", None)
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        message = body["error"].get("message")
        if message:
            return str(message)
    return _PROVIDER_LABEL.sub("", str(err), count=1)


def _brain_down_notice(provider: str, message: str) -> str:
    """What Rigel says (and speaks aloud) when ``provider`` failed with
    ``message`` and the regex stub is answering instead. Claude's API
    messages are short sentences worth hearing ("You have reached your
    specified API usage limits..."); Ollama's are raw strings with a URL in
    them, which read badly aloud, so those get a fixed sentence."""
    still = "I can still open and close apps and handle files."
    if provider == "claude":
        return f"My Claude brain is offline: {message.rstrip('.')}. {still}"
    return f"My {provider.capitalize()} brain isn't responding. {still}"


def respond(text: str, llm_config: dict | None = None) -> tuple[str, list[dict]]:
    """Produce Rigel's reply and any command intents.

    ``llm_config`` is the ``{provider, claude_model, ollama_model,
    ollama_host}`` dict persisted via the sidecar's settings endpoints. With
    no provider configured (or on provider failure), falls back to the
    regex stub.
    """
    text = text.strip()

    if not text:
        return ("Standing by.", [])

    running_apps_reply = _running_apps_reply(text)
    if running_apps_reply is not None:
        return (running_apps_reply, [])

    from sidecar import app_control_intents
    control_commands, control_note = app_control_intents.commands_for(text)
    if control_commands or control_note:
        return ((control_note or app_control_intents.reply_for(control_commands)), control_commands)

    reply, commands = _respond_via_provider(text, llm_config)
    if not commands:
        menu_commands, note = _menu_action_commands(text)
        commands = menu_commands
        if note:
            reply = f"{reply} {note}"
    return reply, commands


TOOLBOX_OFFLINE_NOTE = (
    " Your tool gateway, ToolBox, is unreachable right now, so you have no tools this turn. If the "
    "user asks for something that needs a tool (system status, mail, files, the web, their notes), "
    "say plainly that you can't reach ToolBox at the moment, and don't guess the answer."
)


# What Tony calls the globe, and what speech-to-text makes of it. "GEV" went to
# the local model and never opened (Tony, 2026-12-25).
_GLOBE_SAID = re.compile(
    r"\bg\.?[\s-]?e\.?[\s-]?v\b\.?|"
    r"\b(?:god|guy|got|guard)(?:['\u2019]?s)?(?:\s+his)?[\s-]+(?:eyes?|i)[\s-]+view\b|\bgod\s+side\s+view\b|"
    r"\bgod(?:['\u2019]?s)?[\s-]+eyes?\b(?:[\s-]+view\b)?", re.I)


def _name_globe(text: str) -> str:
    return _GLOBE_SAID.sub("God's Eye View", text)


# Anchored, so "don't open the globe" and "open globe.txt" don't match. Voice
# and macOS smart quotes send a curly apostrophe.
_GODS_EYE_OPEN = re.compile(
    r"^(?:(?:hey|ok|okay)[,\s]+)?(?:(?:rigel|regal|rigal)[,\s]+)?"
    r"(?:(?:please|now|just|can you|could you|would you|will you|let['\u2019]?s|i want you to|i want to|i['\u2019]d like (?:you )?to|go ahead and)\s+)*"
    r"(?:open|show|see|launch|start|bring up|pull up)\s+(?:up\s+|me\s+|the\s+)*"
    r"(?:god['\u2019]?s eye(?: view)?(?:\s+globe)?|globe)(?:\s+(?:window|app|please|now|again|up|for (?:me|us|you)))*\s*[.!?]*$", re.I)


# "Can you show me those airlines on the God's Eye View globe?" At most one
# word after "those": "those Delta flights" is a choice the AI brain has to make.
_GODS_EYE_SHOW_LAST = re.compile(
    r"^(?:(?:hey|ok|okay)\s+)?(?:rigel[,\s]+)?(?:(?:please|can you|could you|would you|now)\s+)*"
    r"(?:show|put|display|plot|open)\s+(?:me\s+)?(?:(?:all|both)\s+(?:of\s+)?)?(?:those|these|them|that|it)"
    r"(?:\s+[a-z]+)?\s+(?:up\s+)?(?:on|in)\s+(?:the\s+)?"
    r"(?:god['\u2019]?s eye(?: view)?(?: globe)?|globe)(?:\s+(?:please|now|for me))*\s*[.!?]*$", re.I)


_NAMES_GLOBE = re.compile(r"\bgod['\u2019]?s\s+eye\b|\bthe\s+globe\b", re.I)
_MENU_WORDS = re.compile(r"\b(?:menu|click|press|select)\b", re.I)
_NEEDS_TOOLBOX = re.compile(
    r"\b(?:e-?mails?|mail|messages?|text|slack|calendar|remind(?:er)?|notes?|files?|folders?|documents?|save|send|write|"
    r"git|github|repo|code|commit|log|logs|disk|memory|cpu|process(?:es)?|restart|install)\b", re.I)


def _only_about_globe(text: str) -> bool:
    """Names the globe, and nothing ToolBox might be needed for as well."""
    return bool(_NAMES_GLOBE.search(_name_globe(text))) and not _NEEDS_TOOLBOX.search(text)


def _gods_eye_answer(text: str) -> dict | None:
    """Deterministic God's Eye View intents: no LLM, so they work while the brain is offline.

    - "open God's Eye View" / "show the globe": a window-open command the desktop acts on.
    - "show those on the globe": the last result with places in it, framed on the globe and listed.
    - flights, ships, satellites, layers, moving to a place and more: see ``globe_intents``.
    Returns None when the text is not a God's Eye View request.
    """
    from sidecar import globe_intents, gods_eye

    text = _name_globe(text)
    if _GODS_EYE_OPEN.search(text):
        globe_intents.new_subject()
        return {"reply": "Opening God's Eye View.",
                "commands": [{"action": "open_globe", "args": {}}]}

    if _GODS_EYE_SHOW_LAST.search(text) and not globe_intents.points_at_one(text):
        globe_intents.new_subject()
        shown = gods_eye.show_last()
        return {"reply": shown["text"], "cards": [shown["card"]] if shown["card"] else [],
                "commands": [gods_eye.open_command(shown["url"])] if shown["ok"] else []}

    return globe_intents.answer(text)


# A question or an offer: "yes" to one has to reach the brain that can act on it.
_WANTS_AN_ANSWER = re.compile(
    r"\?|\bif\s+you(?:'d|\u2019d|\s+would)?\s+(?:like|want|prefer)\b|\blet\s+me\s+know\b|\b(?:just\s+)?say\s+(?:yes|the\s+word)\b|"
    r"\b(?:do|would)\s+you\s+(?:want|like)\b|\bwant\s+me\s+to\b|\b(?:shall|should)\s+i\b", re.I)
NO_ANSWER = "Sorry, I didn't come up with an answer to that. Could you say it another way?"


def respond_with_tools(text: str, llm_config: dict | None, toolbox_config: dict | None,
                       history: list[dict] | None = None) -> dict:
    """``respond()`` plus ToolBox tool use. Returns ``{reply, commands,
    tool_steps, toolbox}`` where ``toolbox`` is ``{state, detail?}``:
    'used' (tool loop ran), 'offline' (ToolBox unreachable — answered
    without tools, and the brain was told so), 'unsupported' (provider or
    Ollama model can't do tool calls), or 'disabled'. Rigel's own
    deterministic answers and command intents behave exactly as in
    ``respond()``."""
    from sidecar import about_self, claude_usage, globe_intents, gods_eye, small_talk, tool_brain, weather
    from sidecar.toolbox_client import ToolBoxUnavailable

    text = text.strip()
    toolbox_config = toolbox_config or {}
    provider = (llm_config or {}).get("provider", "stub")
    out = {"reply": "Standing by.", "commands": [], "tool_steps": [], "toolbox": {"state": "disabled"}, "cards": []}
    if not text:
        return out

    gods_eye_answer = _gods_eye_answer(text)
    was_globe = gods_eye.in_conversation()
    if gods_eye_answer is not None:
        gods_eye.set_topic(True)
        return {**out, **gods_eye_answer}

    # A "yes" to nothing sent the model back to an earlier request (live, 2026-12-25).
    said = next((h["content"] for h in reversed(history or []) if h.get("role") == "assistant"), "?")
    if was_globe and globe_intents.is_yes(text) and not _WANTS_AN_ANSWER.search(said):
        return {**out, "reply": globe_intents.NOTHING_ASKED}

    running_apps_reply = _running_apps_reply(text)
    if running_apps_reply is not None:
        gods_eye.set_topic(False)
        return {**out, "reply": running_apps_reply}

    if small_talk.is_small_talk(text):
        gods_eye.set_topic(None)
        if written := small_talk.reply(text):
            return {**out, "reply": written}
        reply, _ = _respond_via_provider(text, llm_config, small_talk.INSTRUCTIONS, history)
        return {**out, "reply": tool_brain.without_plumbing(reply) or NO_ANSWER}

    about_rigel = about_self.answer(text, llm_config, toolbox_config)
    if about_rigel is not None:
        return {**out, "reply": about_rigel}

    looked_up = weather.answer(text, toolbox_config) or claude_usage.answer(text, toolbox_config)
    if looked_up is not None:
        gods_eye.set_topic(False)
        return {**out, **looked_up}
    # App-control phrases (type, press keys, click a button, scroll). Matched here too: this is the
    # chat entry point, and it does not call respond(). Each command still needs approval.
    from sidecar import app_control_intents
    control_commands, control_note = app_control_intents.commands_for(text)
    if control_commands or control_note:
        return {**out, "reply": control_note or app_control_intents.reply_for(control_commands), "commands": control_commands}

    enabled = toolbox_config.get("enabled", True)
    supported = provider == "claude" or (
        provider == "ollama"
        and tool_brain.ollama_supports_tools(
            llm_config["ollama_model"], llm_config.get("ollama_host", llm_providers.DEFAULT_OLLAMA_HOST))
    )
    reply: str | None = None
    commands: list[dict] = []
    # A request that is only about the globe never needs ToolBox, so it can't end in one of its approvals.
    globe_only = supported and _only_about_globe(text) and gods_eye.health()[0]
    if globe_only:
        out["toolbox"] = {"state": "available" if enabled else "disabled"}
    elif enabled and supported:
        try:
            reply, commands, steps = tool_brain.respond(text, llm_config, toolbox_config, history, cards=out["cards"])
        except ToolBoxUnavailable as e:
            logger.warning("ToolBox unavailable (%s); answering without tools.", e)
            out["toolbox"] = {"state": "offline", "detail": str(e)}
            out["tool_steps"] = [s.public() for s in getattr(e, "steps", [])]
        except llm_providers.LLMError as e:
            logger.warning("Tool brain failed (%s); falling back.", e)
            out["toolbox"] = {"state": "error", "detail": str(e)}
        else:
            out["toolbox"] = {"state": "used" if steps else "available"}
            out["tool_steps"] = [s.public() for s in steps]
            if provider == "claude":
                commands = _with_app_commands(commands, text, llm_config)
    elif enabled:
        out["toolbox"] = {"state": "unsupported",
                          "detail": f"{provider} can't use tools" if provider != "ollama"
                          else f"{llm_config.get('ollama_model')} doesn't support tool calling"}

    # ToolBox off or down doesn't take the globe with it: Rigel reaches that directly.
    if reply is None and supported and (globe_only or (
            out["toolbox"]["state"] in ("disabled", "offline") and not out["tool_steps"] and gods_eye.health()[0])):
        try:
            reply, commands, steps = tool_brain.respond(
                text, llm_config, toolbox_config, history, use_toolbox=False, cards=out["cards"])
        except llm_providers.LLMError as e:
            logger.warning("Globe-only tool brain failed (%s); falling back.", e)
        else:
            out["tool_steps"] = [s.public() for s in steps]
            if provider == "claude":
                commands = _with_app_commands(commands, text, llm_config)

    if reply is None:
        extra = TOOLBOX_OFFLINE_NOTE if out["toolbox"]["state"] == "offline" else ""
        reply, commands = _respond_via_provider(text, llm_config, extra, history)
        reply = tool_brain.without_plumbing(reply, text) or NO_ANSWER

    # Menu-action fallback only when ToolBox didn't already handle the turn:
    # after a tool answered, a fuzzy menu note ("could be File > New File…")
    # is noise unrelated to what was asked (seen live 2026-11-15).
    # Nor for the globe: "zoom in as far as you can go" matched another app's
    # Zoom In menu item and left an approval waiting (live 2026-12-25).
    about_globe = bool(_NAMES_GLOBE.search(_name_globe(text))) or (was_globe and not _MENU_WORDS.search(text))
    if not commands and not out["tool_steps"] and not about_globe:
        menu_commands, note = _menu_action_commands(text)
        commands = menu_commands
        if note:
            reply = f"{reply} {note}"
    commands = [gods_eye.as_globe_command(c) for c in commands]
    opens = [c for c in commands if c.get("action") == "open_globe"]
    if len(opens) > 1:   # one window: keep the one with a view to open on
        keep = next((c for c in opens if c["args"].get("url")), opens[0])
        commands = [c for c in commands if c.get("action") != "open_globe" or c is keep]
    if opens or any(str(s.get("tool")).startswith("gods-eye-view.") for s in out["tool_steps"]):
        gods_eye.set_topic(True)
    else:
        gods_eye.set_topic(False if commands or out["tool_steps"] else None)
    out["reply"], out["commands"] = reply, commands
    return out


def _respond_via_provider(text: str, llm_config: dict | None, extra_system: str = "",
                          history: list[dict] | None = None) -> tuple[str, list[dict]]:
    """The original provider dispatch (stub, Claude, or Ollama), unchanged
    in behavior — split out of ``respond()`` so Slice 3's read-only menu
    note can be layered on top of *any* provider's result in one place,
    rather than duplicated into every branch below."""
    provider = (llm_config or {}).get("provider", "stub")
    failure: llm_providers.LLMError | None = None

    if provider == "claude":
        try:
            reply, commands = llm_providers.claude_respond(text, llm_config["claude_model"], extra_system, history)
        except llm_providers.LLMError as e:
            logger.warning("Claude brain failed (%s); falling back to stub.", e)
            failure = e
        else:
            return reply, _with_app_commands(commands, text, llm_config)
    elif provider == "ollama":
        try:
            return llm_providers.ollama_respond(
                text,
                llm_config["ollama_model"],
                llm_config.get("ollama_host", llm_providers.DEFAULT_OLLAMA_HOST),
                extra_system,
                history,
            )
        except llm_providers.LLMError as e:
            logger.warning("Ollama brain failed (%s); falling back to stub.", e)
            failure = e

    notice = _brain_down_notice(provider, _error_message(failure)) if failure else None
    return _stub_respond(text, notice)


def _running_apps_reply(text: str) -> str | None:
    """Direct answer to a "what apps are open" style query, or ``None`` if
    ``text`` isn't one. A pure read — never produces a command, so it's
    never approval-gated, and it's checked before any provider call since
    the answer is fully deterministic (no LLM needed to look up a fact)."""
    if not _RUNNING_APPS_QUERY.search(text):
        return None
    try:
        apps = menu_actions.list_running_apps()
    except menu_actions.MenuDiscoveryError as e:
        return f"I couldn't check what's open: {e}"
    if not apps:
        return "I couldn't find any open apps."
    return "Open apps: " + ", ".join(apps) + "."


def _with_app_commands(commands: list[dict], text: str, llm_config: dict) -> list[dict]:
    """``commands`` plus any per-app handler commands for ``text``. When a
    handler claims the turn, a generic ``open_app`` for that same app is
    dropped: every handler action already launches or focuses its app, so
    "open a new Chrome tab to github.com" was asking for two approvals
    (``open_app Chrome`` + ``chrome.new_tab``; seen live 2026-11-16). Only
    ``open_app`` is dropped — anything else the brain proposed is kept."""
    app_commands = _app_commands(text, llm_config)
    if not app_commands:
        return commands
    claimed = {c["args"].get("app_id") for c in app_commands if c.get("action") == "app_action"}

    def redundant(c: dict) -> bool:
        if c.get("action") != "open_app":
            return False
        handler = registry.match(str(c.get("args", {}).get("target", "")))
        return handler is not None and handler.app_id in claimed

    return [c for c in commands if not redundant(c)] + app_commands


def _app_commands(text: str, llm_config: dict) -> list[dict]:
    """Route ``text`` to a matching per-app handler's own scoped Claude
    call, if one matches. Handler support is Claude-only for now — Ollama's
    JSON-mode prompting (see ``ollama_respond``) doesn't have an equivalent
    to real tool-use, so extending this to Ollama needs its own design
    rather than reusing ``claude_app_action`` as-is. Failure here (no match,
    or the scoped call itself failing) never blocks the reply already
    produced by the shared four-verb pass — it only ever adds commands, and
    an empty list is a perfectly normal outcome, not a fallback condition.
    """
    handler = registry.match(text)
    if handler is None:
        return []
    try:
        return llm_providers.claude_app_action(text, llm_config["claude_model"], handler)
    except llm_providers.LLMError as e:
        logger.warning("App handler '%s' call failed (%s); skipping.", handler.app_id, e)
        return []


def _resolve_target_app(text: str) -> str | None:
    """If ``text`` names one of the currently-running apps, return that
    app's process name; otherwise ``None`` (caller falls back to
    frontmost). Checked against *running* apps rather than a fixed list so
    this works for any app — Finder, Safari, anything — consistent with
    the "any running app" scope decided in the source scoping note, not
    just apps with a registered ``AppHandler``. Longest name wins if more
    than one running app's name appears in the text."""
    try:
        running = menu_actions.list_running_apps()
    except menu_actions.MenuDiscoveryError:
        return None
    lowered = text.lower()
    best: str | None = None
    for name in running:
        if name.lower() in lowered and (best is None or len(name) > len(best)):
            best = name
    return best


def _without_app_name(text: str, app: str) -> str:
    """``text`` with the target app's name removed before fuzzy matching.
    Otherwise "copy this in TextEdit" scores the app menu's own items
    ("TextEdit > About TextEdit", "TextEdit > Services") as high as
    "Edit > Copy", and "show fonts in TextEdit" picks "TextEdit > Show All"
    over "Format > Font > Show Fonts" (seen live 2026-11-16)."""
    return re.sub(rf"\b{re.escape(app)}\b", " ", text, flags=re.I)


def _menu_action_commands(text: str) -> tuple[list[dict], str | None]:
    """App Menu Actions (docs/proposals/menu-actions.md), Slice 4: real
    execution on a confident match, still read-only-style reporting on an
    ambiguous one. If ``text`` plausibly names an action (see
    ``_MENU_ACTION_VERB_HINT``) and fuzzy-matches exactly one menu item in
    the resolved target app, returns a single ``click_menu_item`` command
    — approval-gated through ``executor.py`` exactly like any other
    command, never executed here. A genuine tie between multiple
    candidates returns no command (nothing here should guess which one)
    but a note describing the candidates, same as Slice 3; a no-match, no
    verb hint, no resolvable app, or no menu access (permission, app not
    running) returns ``([], None)`` — every one of those is a quiet no-op,
    not an error surfaced to the user, since this is a best-effort
    addition to an already-complete reply, not something asked for
    directly."""
    if not _MENU_ACTION_VERB_HINT.search(text):
        return [], None
    app = _resolve_target_app(text)
    if app is None:
        try:
            app = menu_actions.frontmost_app()
        except menu_actions.MenuDiscoveryError:
            return [], None
    if app is None:
        return [], None
    try:
        menu = menu_actions.discover_menu(app)
    except menu_actions.MenuDiscoveryError:
        return [], None
    matches = menu_actions.fuzzy_match(_without_app_name(text, app), menu)
    if not matches:
        return [], None
    if len(matches) == 1:
        path, _ratio = matches[0]
        return ([{"action": "click_menu_item", "args": {"app": app, "menu_path": path}}], None)
    options = "; or ".join(" > ".join(path) for path, _ratio in matches)
    note = (
        f"(That could be a few different menu actions in {app}: {options} — "
        f"not sure which, so I didn't guess.)"
    )
    return [], note

# %%
