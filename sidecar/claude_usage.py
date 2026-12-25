""""Check my Claude usage", answered from ToolBox's Claude Code usage tool.

The local model took 3 to 10 seconds and once read out the Mac's CPU load
instead. The tool returns a short markdown text. Its layout may change, so a
line that can't be read is left out, never guessed.
"""
from __future__ import annotations

import re
import time
from typing import Any

TOOL = "claude-code-usage.get_claude_usage"
TIMEOUT_S = 25.0
FAILED = "The Claude usage lookup didn't work, so I can't tell you. Try again in a moment."
UNREADABLE = "The usage lookup answered, but I couldn't read any figures in it."
NO_TOOLBOX = "I can't reach ToolBox, so I can't check your Claude usage right now."
TOOLBOX_OFF = "I check your Claude usage through ToolBox, and it's turned off in Settings."

# Speech-to-text often writes "Claude" as "cloud".
_NAME = r"(?:(?:claude|cloud|clod|anthropic)(?: (?:code|plan|account))? )"
_USAGE = rf"(?:my {_NAME}?|the {_NAME}|{_NAME})(?:usage|limits?)"
_ASK = re.compile(
    r"(?:(?:hey|ok|okay|so|and|please) )*(?:(?:rigel|regal|rigal) )?"
    r"(?:(?:use|connect to) (?:the )?tool ?box (?:to|and) )?(?:(?:can|could|would) you )?(?:please )?"
    rf"(?:(?:check|show|display|get|give|tell|read|look up|look at|let)(?: me)?(?: know)? )?(?:(?:what(?:'s| is)?|how(?:'s| is)?) )?{_USAGE}"
    r"(?: (?:is|us|looks? like|looking|look|looking like))?(?: (?:today|now|right now|so far))*(?: please)?|"
    r"(?:(?:hey|ok|okay) )?(?:(?:rigel|regal|rigal) )?how much (?:claude|cloud|claude code|cloud code) have i used(?: today| so far)*", re.I)


def is_question(text: str) -> bool:
    return bool(_ASK.fullmatch(" ".join(re.sub(r"[.,!?\u2026]+", " ", text.replace("\u2019", "'")).split())))


def _limits(text: str) -> list[str]:
    """"the 5-hour limit is at 24%", for each plan limit that can be read."""
    said = []
    for part in re.split(r"\n| · ", text):
        label = re.search(r"\b(?:(?P<five>5|five)[\s-]*h(?:(?:ou)?rs?)?|(?P<week>week(?:ly)?|7[\s-]*days?))\b", part, re.I)
        percent = re.search(r"(\d+(?:\.\d+)?)\s*%(?P<left>[^\n]{0,12}\b(?:left|remaining)\b)?", part)
        if not label or not percent:
            continue
        model = re.search(r"\b(opus|sonnet|haiku|fable)\b", part, re.I)
        name = ("5-hour" if label["five"] else "weekly") + (f" {model[1].capitalize()}" if model else "")
        said.append(f"the {name} limit {'has' if percent['left'] else 'is at'} {round(float(percent[1]))}%"
                    + (" left" if percent["left"] else ""))
    return said[:3]


def _cost_today(text: str) -> str | None:
    today = re.search(r"\btoday\b(.*)", text, re.I | re.S)
    cost = re.search(r"\bcost\b[^$\n]*\$\s*([\d,]+(?:\.\d+)?)", today[1], re.I) if today else None
    return cost[1] if cost else None


def reply_from(text: str) -> str:
    text = re.sub(r"[*_`]", "", text)
    if limits := _limits(text):
        said = " and ".join(filter(None, [", ".join(limits[:-1]), limits[-1]]))
        return f"On your Claude plan, {said}."
    cost = _cost_today(text)
    if cost is None:
        return UNREADABLE
    return f"Claude Code has cost ${cost} today. Your plan limits aren't available right now."


def answer(text: str, toolbox_config: dict | None) -> dict[str, Any] | None:
    """``{reply, tool_steps, toolbox}``, or None if this isn't about Claude usage."""
    from sidecar import toolbox_client
    from sidecar.tool_brain import ToolStep

    if not is_question(text):
        return None
    toolbox_config = toolbox_config or {}
    if not toolbox_config.get("enabled", True):
        return {"reply": TOOLBOX_OFF}
    started = time.monotonic()

    def done(reply: str, status: str, state: str = "used", detail: str = "") -> dict[str, Any]:
        step = ToolStep(kind="call", tool=TOOL, arguments={}, status=status,
                        ms=round((time.monotonic() - started) * 1000), detail=detail[:160])
        return {"reply": reply, "tool_steps": [step.public()], "toolbox": {"state": state}}

    try:
        url = toolbox_client.discover_base_url(toolbox_config.get("url"))
        raw, is_error, _ = toolbox_client.client().call(url, TOOL, {}, timeout=TIMEOUT_S)
    except toolbox_client.ToolBoxUnavailable as e:
        offline = "unreachable" in str(e) or "didn't answer within" in str(e)
        return done(NO_TOOLBOX if offline else FAILED, "error", "offline" if offline else "used", str(e))
    if is_error:
        return done(FAILED, "error", detail=raw)
    return done(reply_from(raw), "ok")
