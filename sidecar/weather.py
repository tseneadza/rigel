"""Weather questions, answered without the model.

Live (llama3.1:8b, 2026-12-25): "Tell me the weather in Paris" took 19 to 104
seconds and gave three different answers. One was 18°C, on a day the weather
service said 10. Here the question picks the tool, and every figure in the
reply comes from its result. If the lookup fails, Rigel says so.
"""
from __future__ import annotations

import difflib
import json
import re
import time
import unicodedata
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from sidecar import capitals

CURRENT = "weatherapi.get_current_weather"
FORECAST = "weatherapi.get_forecast"
TIMEOUT_S = 25.0
MAX_CHARS = 1_000_000      # a week's forecast is about 250,000 characters
FOLLOW_UP_S = 180.0        # how long "what about London?" still means the weather

_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_HOURS = {"morning": (6, 12), "afternoon": (12, 18), "evening": (18, 24), "night": (18, 24)}


@dataclass(frozen=True)
class Ask:
    kind: str                 # 'weather' | 'temperature' | 'rain' | 'snow'
    place: str | None
    when: str = "now"         # 'now' | 'today' | 'tomorrow' | a weekday | 'weekend' | 'week'
    part: str | None = None   # a key of _HOURS
    celsius: bool = False


# ── understanding the question ───────────────────────────────────────────

_LEAD = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay|so|and|please|now)\s+)*(?:(?:rigel|regal|rigal)\s+)?(?:please\s+)?"
    r"(?:(?:can|could|would|will) you (?:please )?(?=tell|show|give|get|check|look)|i(?:'d| would) like to know |do you know |i want to know )?", re.I)
_WHEN = re.compile(
    r"\b(?:(?P<now>right now|at the moment|currently|now)|(?P<tonight>tonight)|"
    r"(?:later )?(?P<today>today)|this (?P<part>morning|afternoon|evening)|"
    r"(?P<tomorrow>tomorrow)(?: (?P<tpart>morning|afternoon|evening|night))?|"
    r"(?:over |on )?(?:this|the) (?P<weekend>weekend)|"
    rf"(?:on |this )?(?P<day>{'|'.join(_DAYS)})(?: (?P<dpart>morning|afternoon|evening|night))?|"
    r"(?:for |over )?(?P<week>this week|the week|the next few days|the next (?:seven|7) days))(?:'s)?\b", re.I)
_UNITS = re.compile(r"\b(?:in )?(?:degrees )?(?P<c>celsius|centigrade)\b|\b(?:in )?(?:degrees )?fahrenheit\b", re.I)
# Times the forecast can't answer, or that need more than one lookup.
_NOT_HERE = re.compile(
    r"\b(?:yesterday|last (?:night|week|month|year)|next (?:week|month|year|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|weekend)|average|usually|warmer|colder|than|if|because|map|radar|globe|god'?s eye)\b", re.I)

_IN = r"(?: (?:in|at|for|near|around|over|of) (?P<place>.+?))?"
_PATTERNS = (
    ("weather", rf"(?:what|how)(?:'s| is| will)?(?: the)? weather(?: forecast| report)?(?: going to)?(?: be)?(?: looking)?(?: like)?{_IN}(?: be)?(?: like)?"),
    ("weather", rf"(?:tell|show|give|get)(?: me)?(?: about)?(?: the)? (?:current )?(?:weather|forecast)(?: forecast| report)?(?: is)?(?: like)?{_IN}"),
    ("weather", rf"(?:tell me |check )?(?:what|how) the weather(?:'s| is| will be)(?: going to be)?(?: like)?{_IN}(?: like)?"),
    ("weather", rf"(?:check|look up)(?: the)? (?:weather|forecast)(?: forecast)?{_IN}"),
    ("weather", rf"(?:what's|what is) the forecast{_IN}"),
    ("weather", rf"(?:the )?(?:weather|forecast)(?: forecast)?{_IN}"),
    ("weather", r"(?!(?:nice|lovely|beautiful|gorgeous|terrible|awful|horrible|cold|hot|warm|wet|stormy|crazy|strange|such) )"
                r"(?P<place>[^ ]+(?: [^ ]+){0,2}) weather(?: forecast)?"),
    ("temperature", rf"(?:what's|what is|what will)(?: the)? (?:temperature|temp)(?: going to)?(?: be)?{_IN}(?: be)?"),
    ("temperature", rf"(?:tell|give)(?: me)? the (?:temperature|temp){_IN}"),
    ("temperature", rf"how (?:hot|cold|warm|chilly) (?:is it|will it be|is it going to be|will it get){_IN}"),
    ("temperature", rf"(?:is it|will it be|is it going to be) (?:hot|cold|warm|chilly|freezing)(?: outside)?{_IN}"),
    ("rain", rf"(?:is it|will it be|will it|is it going to|is it gonna|does it look like) (?:rain|raining){_IN}"),
    ("rain", rf"(?:is there|will there be|is there going to be)(?: any)? rain{_IN}"),
    ("rain", rf"(?:what's|what is) the chance of rain{_IN}"),
    ("rain", rf"(?:do i need|will i need|should i (?:take|bring))(?: an| my)? umbrella{_IN}"),
    ("snow", rf"(?:is it|will it be|will it|is it going to|is it gonna|does it look like) (?:snow|snowing){_IN}"),
    ("snow", rf"(?:is there|will there be|is there going to be)(?: any)? snow{_IN}"),
)
_COMPILED = tuple((kind, re.compile(pattern, re.I)) for kind, pattern in _PATTERNS)

# Said instead of a place: Rigel doesn't know where "here" is, so he asks.
_NOWHERE = re.compile(r"^(?:here|outside|outdoors|my (?:area|city|town|place|location)|this area|town|me|us|the|the city)$", re.I)
_BACK = re.compile(r"^(?:there|that (?:city|place))$", re.I)
_PLACE = re.compile(r"^(?:\d{5}|[^\W\d_](?:[^\W\d_]|[.'\-])*(?: [^\W\d_](?:[^\W\d_]|[.'\-])*){0,5})$")
_NOT_A_PLACE = re.compile(
    r"^(?:what|how|who|why|when|where|which|the|a|my|your|is|do|did|will|can|open|close|show|tell|play|stop|start|create|"
    r"delete|send|turn|set|make|find|get|go|zoom|track|follow|no|yes|yeah|ok|okay|never|cancel|forget|nothing|thanks?|hi|hello|"
    r"hey|i|it|that|this|me|bad|good|great|check|quit)\b", re.I)
_ALIASES = {"nyc": "New York", "la": "Los Angeles", "dc": "Washington DC", "d.c.": "Washington DC", "sf": "San Francisco",
            "vegas": "Las Vegas", "philly": "Philadelphia"}
_WHAT_ABOUT = re.compile(r"^(?:and |but |so )?(?:(?:what|how) about |and )(?P<rest>.+)$", re.I)


def _tidy(text: str) -> str:
    text = text.replace("\u2019", "'")
    text = re.sub(r"(?<!\bD)(?<!\bSt)[.!?\u2026]+(?=\s|$)|[,;:]", " ", text)
    return " ".join(text.split())


def _take_when(text: str) -> tuple[str, dict[str, Any]] | None:
    """The text without its time words, and what they meant. None for two times."""
    found = list(_WHEN.finditer(text))
    if len(found) > 1:
        return None
    if not found:
        return text, {}
    m = found[0]
    if m["now"]:
        when: dict[str, Any] = {"when": "now"}
    elif m["tonight"]:
        when = {"when": "today", "part": "night"}
    elif m["today"]:
        when = {"when": "today"}
    elif m["part"]:
        when = {"when": "today", "part": m["part"].lower()}
    elif m["tomorrow"]:
        when = {"when": "tomorrow", "part": (m["tpart"] or "").lower() or None}
    elif m["day"]:
        when = {"when": m["day"].lower(), "part": (m["dpart"] or "").lower() or None}
    else:
        when = {"when": "weekend" if m["weekend"] else "week"}
    return " ".join((text[:m.start()] + " " + text[m.end():]).split()), when


def _place(said: str | None) -> str | None:
    """The place to look up, or None if what was said can't be one."""
    said = (said or "").strip()
    if said.lower() in _ALIASES:
        return _ALIASES[said.lower()]
    if meant := capitals.sounds_like(said):      # "a craw ganna"
        return meant
    return said if _PLACE.match(said) and not _NOT_A_PLACE.match(said) else None


def parse(text: str) -> Ask | None:
    """What a weather question asks for. None for anything that isn't clearly one."""
    text = _LEAD.sub("", _tidy(text), count=1)
    if _NOT_HERE.search(text):
        return None
    celsius = any(m["c"] for m in _UNITS.finditer(text))
    taken = _take_when(" ".join(_UNITS.sub(" ", text).split()))
    if taken is None:
        return None
    rest, when = taken
    rest = re.sub(r" (?:outside|outdoors)$", "", rest, flags=re.I)
    rest = re.sub(r"(?<! in) there$", " in there", rest, flags=re.I)
    for kind, pattern in _COMPILED:
        if not (m := pattern.fullmatch(rest)):
            continue
        said = (m["place"] or "").strip()
        if not said or _NOWHERE.match(said):
            place = None
        elif _BACK.match(said):
            place = _LAST[1].place if _recent() else None
        elif (place := _place(said)) is None:
            continue
        # "Will it rain in Paris?" is about the rest of the day, not this minute.
        if not when and re.match(r"(?:will|is it (?:going to|gonna)|is there going to|what's the chance|what is the chance|does|do i|should i)",
                                 rest, re.I):
            when = {"when": "today"}
        return Ask(kind, place, celsius=celsius, **when)
    return None


# The last weather turn: (when, what was asked, whether Rigel is waiting for a place).
_LAST: tuple[float, Ask, bool] | None = None


def _recent() -> bool:
    return _LAST is not None and time.monotonic() - _LAST[0] < FOLLOW_UP_S


def forget() -> None:
    global _LAST
    _LAST = None


def _follow_up(text: str) -> tuple[Ask, bool] | None:
    """"What about London?", "and tomorrow?", or the answer to "Which city?".
    The flag is True for a bare word that may not be a place at all."""
    if not _recent():
        return None
    _, last, waiting = _LAST
    text = _tidy(text)
    about = _WHAT_ABOUT.match(text)
    if not about and not waiting:
        return None
    taken = _take_when(about["rest"] if about else text)
    if taken is None:
        return None
    rest, when = taken
    rest = re.sub(r"^(?:in|for|at|near)\b ?", "", rest, flags=re.I)
    if not rest:
        return (replace(last, **{"part": None, **when}), False) if when and last.place else None
    place = _place(rest)
    return (replace(last, place=place, **when), not about) if place else None


# ── the lookup ───────────────────────────────────────────────────────────

def _plain(name: str) -> str:
    name = unicodedata.normalize("NFKD", name.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", "", name.replace("-", " ").replace("st.", "saint")).split())


def _is_that_place(asked: str, found: dict[str, Any]) -> bool:
    """Whether the service found what was asked for: it always finds something."""
    asked, name = _plain(asked), _plain(str(found.get("name") or ""))
    if not name:
        return False
    if asked.isdigit():
        return True
    whole = [name, _plain(str(found.get("region") or "")), _plain(str(found.get("country") or ""))]
    if f" {name} " in f" {asked} " or asked in whole:
        return True
    return max(difflib.SequenceMatcher(None, asked, n).ratio() for n in (name, " ".join(whole[::2]), " ".join(whole[:2]))) >= 0.75


def _label(found: dict[str, Any]) -> str:
    country = str(found.get("country") or "")
    area = found.get("region") if country.startswith("United States") else country
    name = str(found["name"])
    return f"{name}, {area}" if area and area != name else name


def _days_needed(ask: Ask) -> int:
    return {"today": 1, "tomorrow": 2}.get(ask.when, 7)


# ── the reply ────────────────────────────────────────────────────────────

def _deg(row: dict[str, Any], key: str, celsius: bool) -> str:
    return f"{round(float(row[key + ('_c' if celsius else '_f')]))}°{'C' if celsius else 'F'}"


def _sky(row: dict[str, Any]) -> str:
    return str(row["condition"]["text"]).strip().lower()


def _odds(chance: float, what: str, where: str) -> str:
    likely = "Probably" if chance >= 60 else "Maybe" if chance >= 30 else "Probably not"
    return f"{likely}. There's a {round(chance)}% chance of {what} {where}."


def _now_reply(ask: Ask, place: str, now: dict[str, Any]) -> str:
    temp, sky = _deg(now, "temp", ask.celsius), _sky(now)
    if ask.kind in ("rain", "snow"):
        words = r"rain|drizzle|shower|thunder" if ask.kind == "rain" else r"snow|sleet|blizzard|ice pellets"
        # "Patchy rain nearby" is not rain here.
        yes = re.search(words, sky) and "nearby" not in sky and "possible" not in sky
        return f"{'Yes' if yes else 'Not right now'}. In {place} it's {temp}, with {sky}."
    feels = _deg(now, "feelslike", ask.celsius)
    return f"In {place} it's {temp}, with {sky}." + (f" It feels like {feels}." if feels != temp else "")


def _day_name(ask: Ask) -> str:
    if ask.when == "today":
        return {None: "today", "night": "tonight"}.get(ask.part, f"this {ask.part}")
    day = ask.when.capitalize() if ask.when in _DAYS else ask.when
    return f"{day} {ask.part}" if ask.part else day


def _pick(ask: Ask, days: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if ask.when == "today":
        return days[:1]
    if ask.when == "tomorrow":
        return days[1:2]
    if ask.when == "week":
        return days
    named = [(date.fromisoformat(d["date"]).weekday(), d) for d in days[:7]]
    if ask.when == "weekend":
        weekend = [d for n, d in named if n >= 5]
        # On a Sunday the next Saturday is another weekend.
        return days[:1] if named and named[0][0] == 6 else weekend[:2]
    return [d for n, d in named if n == _DAYS.index(ask.when)][:1]


def _hours_left(ask: Ask, day: dict[str, Any], local_time: str) -> list[dict[str, Any]]:
    """The hours asked about that aren't over yet."""
    start, end = _HOURS.get(ask.part or "", (0, 24))
    if ask.when == "today":
        start = max(start, int(local_time.split(" ")[1].split(":")[0]))
    return [h for h in day.get("hour") or [] if start <= int(h["time"].split(" ")[1].split(":")[0]) < end]


def _day_reply(ask: Ask, place: str, day: dict[str, Any], local_time: str) -> str:
    when, total = _day_name(ask), day["day"]
    hours = _hours_left(ask, day, local_time)
    if ask.part and not hours:
        return f"It's already past that in {place}. Ask me about tonight or tomorrow."
    what = "snow" if ask.kind == "snow" else "rain"
    by_hour = bool(hours) and (ask.part is not None or ask.when == "today")
    chance = max(float(h[f"chance_of_{what}"]) for h in hours) if by_hour else float(total[f"daily_chance_of_{what}"])
    if ask.kind in ("rain", "snow"):
        return _odds(chance, what, f"in {place} {when}")
    if ask.part:
        unit = "temp_c" if ask.celsius else "temp_f"
        temps = sorted(hours, key=lambda h: float(h[unit]))
        low, high = _deg(temps[0], "temp", ask.celsius), _deg(temps[-1], "temp", ask.celsius)
        sky = _sky(hours[len(hours) // 2])
        span = low if low == high else f"between {low} and {high}"
        reply = f"In {place} {when}, expect {sky}, {span}."
    else:
        reply = (f"In {place} {when}, expect {_sky(total)}, with a high of {_deg(total, 'maxtemp', ask.celsius)} "
                 f"and a low of {_deg(total, 'mintemp', ask.celsius)}.")
    return reply + (f" There's a {round(chance)}% chance of {what}." if chance >= 30 else "")


def _several_reply(ask: Ask, place: str, days: list[dict[str, Any]]) -> str:
    named = [(date.fromisoformat(d["date"]).strftime("%A"), d["day"]) for d in days]
    if ask.kind in ("rain", "snow"):
        rated = [(name, float(d[f"daily_chance_of_{ask.kind}"])) for name, d in named]
        likely = [f"{name} {round(c)}%" for name, c in rated if c >= 30]
        if not likely:
            return f"Probably not. No day has more than a {round(max(c for _, c in rated))}% chance of {ask.kind} in {place}."
        return f"Chance of {ask.kind} in {place}: {', '.join(likely)}."
    if len(named) <= 2:
        return f"In {place}: " + " ".join(
            f"{name}, {_sky(d)}, high {_deg(d, 'maxtemp', ask.celsius)}, low {_deg(d, 'mintemp', ask.celsius)}." for name, d in named)
    highs = sorted((d for _, d in named), key=lambda d: float(d["maxtemp_c"]))
    wet = [name for name, d in named if float(d["daily_chance_of_rain"]) >= 50]
    rain = ("Rain is likely every day." if len(wet) == len(named) else
            f"Rain is likely on {', '.join(wet)}." if wet else "No day looks likely to be wet.")
    return (f"Over the next {len(named)} days in {place}, highs run from {_deg(highs[0], 'maxtemp', ask.celsius)} "
            f"to {_deg(highs[-1], 'maxtemp', ask.celsius)}. {rain}")


def reply_from(ask: Ask, data: dict[str, Any]) -> str:
    """The reply, from the service's own figures. A missing one raises."""
    place = _label(data["location"])
    if ask.when == "now":
        return _now_reply(ask, place, data["current"])
    days = _pick(ask, data["forecast"]["forecastday"])
    if not days:
        return f"The forecast I got for {place} doesn't reach {_day_name(ask)}."
    if ask.when in ("weekend", "week"):
        return _several_reply(ask, place, days)
    return _day_reply(ask, place, days[0], data["location"]["localtime"])


FAILED = "The weather lookup didn't work, so I can't tell you. Try again in a moment."
NO_TOOLBOX = "I can't reach ToolBox, so I can't check the weather right now."
TOOLBOX_OFF = "I check the weather through ToolBox, and it's turned off in Settings."
WHICH = "Which city?"


def answer(text: str, toolbox_config: dict | None) -> dict[str, Any] | None:
    """``{reply, tool_steps, toolbox}`` for a weather question, or None."""
    global _LAST
    from sidecar import toolbox_client
    from sidecar.tool_brain import ToolStep

    maybe_not = False
    ask = parse(text)
    if ask is None and (follow := _follow_up(text)):
        ask, maybe_not = follow
    if ask is None:
        forget()        # a new subject
        return None
    toolbox_config = toolbox_config or {}
    if not toolbox_config.get("enabled", True):
        return {"reply": TOOLBOX_OFF}
    if ask.place is None:
        _LAST = (time.monotonic(), ask, True)
        return {"reply": WHICH}

    tool = CURRENT if ask.when == "now" else FORECAST
    arguments: dict[str, Any] = {"q": ask.place}
    if tool == FORECAST:
        arguments["days"] = _days_needed(ask)
    started = time.monotonic()

    def done(reply: str, status: str, state: str = "used", detail: str = "") -> dict[str, Any]:
        step = ToolStep(kind="call", tool=tool, arguments=arguments, status=status,
                        ms=round((time.monotonic() - started) * 1000), detail=detail[:160])
        return {"reply": reply, "tool_steps": [step.public()], "toolbox": {"state": state}}

    try:
        url = toolbox_client.discover_base_url(toolbox_config.get("url"))
        raw, is_error, _ = toolbox_client.client().call(url, tool, arguments, timeout=TIMEOUT_S, max_chars=MAX_CHARS)
    except toolbox_client.ToolBoxTimeout as e:
        return done(FAILED, "error", detail=str(e))
    except toolbox_client.ToolBoxUnavailable as e:
        raw, is_error = str(e), True
        # The client reports a tool's own error the same way as no connection.
        if "unreachable" in raw or "didn't answer within" in raw:
            return done(NO_TOOLBOX, "error", "offline", raw)

    if is_error:
        if "no matching location" in raw.lower():
            if maybe_not:
                forget()
                return None     # "Which city?" was answered with something else
            _LAST = (time.monotonic(), ask, True)
            return done(f"I couldn't find a place called {ask.place}. Which city did you mean?", "error", detail=raw)
        return done(FAILED, "error", detail=raw)
    try:
        data = json.loads(raw)
        if not _is_that_place(ask.place, data["location"]):
            if maybe_not:
                forget()
                return None
            _LAST = (time.monotonic(), ask, True)
            return done(f"I looked for {ask.place} and the closest I got was {_label(data['location'])}. Which city did you mean?", "ok")
        reply = reply_from(ask, data)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
        return done(FAILED, "error", detail=f"unexpected result: {type(e).__name__} {e}")
    _LAST = (time.monotonic(), ask, False)
    return done(reply, "ok")
