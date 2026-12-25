"""Weather answers come from the lookup's own figures, and never from the model.
weather_paris.json is a real result (2026-12-25), with unused fields removed."""
import copy
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from sidecar import brain, llm_providers, toolbox_client, weather
from sidecar.weather import Ask, parse

PARIS = json.loads((Path(__file__).parent / "weather_paris.json").read_text())
LLM = {"provider": "ollama", "ollama_model": "llama3.1:8b", "ollama_host": "http://localhost:1"}


def week():
    """The two real days, repeated to fill a week."""
    data = copy.deepcopy(PARIS)
    two = data["forecast"]["forecastday"]
    days = [copy.deepcopy(two[i % 2]) for i in range(7)]
    for i, day in enumerate(days):
        day["date"] = str(date(2026, 12, 25) + timedelta(days=i))
    data["forecast"]["forecastday"] = days
    return data


class ToolBox:
    def __init__(self, result=None, error=None, is_error=False):
        self.result, self.error, self.is_error, self.calls = result, error, is_error, []

    def call(self, url, tool, arguments, timeout=None, max_chars=None):
        self.calls.append((tool, arguments))
        if self.error:
            raise self.error
        return (self.result if isinstance(self.result, str) else json.dumps(self.result)), self.is_error, []


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    weather.forget()
    monkeypatch.setattr(llm_providers, "_ollama_request", lambda *a, **k: pytest.fail("asked the model"))


def ask(monkeypatch, text, box, config=None):
    monkeypatch.setattr(toolbox_client, "client", lambda: box)
    return brain.respond_with_tools(text, LLM, config or {"enabled": True, "url": "http://localhost:1"})


@pytest.mark.parametrize("text, expected", [
    ("Tell me the weather in Paris.", Ask("weather", "Paris")),
    ("What's the weather like in New York City right now?", Ask("weather", "New York City")),
    ("What\u2019s the weather in Paris today?", Ask("weather", "Paris", "today")),
    ("Hey Rigel, can you tell me the weather in Tokyo, Japan?", Ask("weather", "Tokyo, Japan")),
    ("How's the weather in St. Louis?", Ask("weather", "St. Louis")),
    ("What will the weather be like in Rome tomorrow?", Ask("weather", "Rome", "tomorrow")),
    ("What's the forecast for Boston this weekend?", Ask("weather", "Boston", "weekend")),
    ("Give me the forecast for Denver this week.", Ask("weather", "Denver", "week")),
    ("Atlanta weather", Ask("weather", "Atlanta")),
    ("Will it rain in London?", Ask("rain", "London", "today")),
    ("Will it rain tomorrow in London?", Ask("rain", "London", "tomorrow")),
    ("Is it going to rain in Paris on Saturday?", Ask("rain", "Paris", "saturday")),
    ("Is it raining in Seattle?", Ask("rain", "Seattle")),
    ("Do I need an umbrella in Miami tonight?", Ask("rain", "Miami", "today", "night")),
    ("Will it snow in Denver tomorrow night?", Ask("snow", "Denver", "tomorrow", "night")),
    ("How cold is it in Oslo in Celsius?", Ask("temperature", "Oslo", celsius=True)),
    ("What's the temperature in 30301?", Ask("temperature", "30301")),
    ("What's the weather in NYC?", Ask("weather", "New York")),
    ("What's the weather in a craw ganna?", Ask("weather", "Accra, Ghana")),
    ("What's tomorrow's weather in Paris?", Ask("weather", "Paris", "tomorrow")),
    ("What's today's weather?", Ask("weather", None, "today")),
    ("Do you know what the weather is in Paris?", Ask("weather", "Paris")),
    ("Can you tell me what the weather is like in Paris?", Ask("weather", "Paris")),
    ("What's the weather in Nice?", Ask("weather", "Nice")),
    # The next three are from Tony's own log.
    ("What's the weather for tomorrow?", Ask("weather", None, "tomorrow")),
    ("Tell me what the weather will be like in Atlanta for tomorrow.", Ask("weather", "Atlanta", "tomorrow")),
    ("Use the toolbox to tell me the weather in Los Angeles", Ask("weather", "Los Angeles")),
    ("What's the weather?", Ask("weather", None)),
    ("Will it rain today?", Ask("rain", None, "today")),
    ("What's the weather like outside?", Ask("weather", None)),
])
def test_weather_questions(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize("text", [
    "", "Nice weather.", "Lovely weather today.", "Open Weather.", "Open the weather app.", "Show me the weather map.", "Show me the weather on the globe.",
    "What was the weather yesterday in Paris?", "Is Paris warmer than Rome?", "Will it rain in Paris next week?",
    "What's the weather in Paris today and tomorrow?", "Remind me to check the weather in Paris if it rains.",
    "Write a poem about the weather in Paris.", "How does weather radar work?", "What's flying over Atlanta?",
    "Is it going to work?", "Is it hot in the server room of my database project folder?", "Save the weather report to a file.",
])
def test_other_requests_are_left_alone(text):
    assert parse(text) is None


@pytest.mark.parametrize("text, reply", [
    ("Tell me the weather in Paris.", "In Paris, France it's 50°F, with mist. It feels like 48°F."),
    ("What's the temperature in Paris in celsius?", "In Paris, France it's 10°C, with mist. It feels like 9°C."),
    ("Is it raining in Paris?", "Not right now. In Paris, France it's 50°F, with mist."),
    ("Will it rain in Paris tomorrow?", "Probably. There's a 67% chance of rain in Paris, France tomorrow."),
    ("Will it snow in Paris tomorrow?", "Probably not. There's a 0% chance of snow in Paris, France tomorrow."),
    ("What's the weather in Paris tomorrow?",
     "In Paris, France tomorrow, it should be partly cloudy, with a high of 52°F and a low of 47°F. There's a 67% chance of rain."),
])
def test_the_reply_uses_the_real_figures(monkeypatch, text, reply):
    box = ToolBox(PARIS)
    out = ask(monkeypatch, text, box)
    assert out["reply"] == reply
    assert out["tool_steps"][0]["status"] == "ok"
    assert len(box.calls) == 1


def test_the_right_tool_and_arguments(monkeypatch):
    box = ToolBox(week())
    for text in ("Weather in Paris", "Will it rain in Paris?", "Weather in Paris tomorrow", "Weather in Paris on Sunday"):
        ask(monkeypatch, text, box)
    assert box.calls == [
        (weather.CURRENT, {"q": "Paris"}), (weather.FORECAST, {"q": "Paris", "days": 1}),
        (weather.FORECAST, {"q": "Paris", "days": 2}), (weather.FORECAST, {"q": "Paris", "days": 7})]


def test_today_counts_only_the_hours_left(monkeypatch):
    data = copy.deepcopy(PARIS)          # local time there: 10:56
    for h in data["forecast"]["forecastday"][0]["hour"]:
        hour = int(h["time"].split(" ")[1][:2])
        h["chance_of_rain"] = 95 if hour < 10 else 10 if hour < 18 else 40
    assert "40% chance of rain in Paris, France today" in ask(monkeypatch, "Will it rain in Paris today?", ToolBox(data))["reply"]
    assert "10% chance of rain in Paris, France this afternoon" in ask(monkeypatch, "Will it rain in Paris this afternoon?", ToolBox(data))["reply"]
    assert "40% chance of rain in Paris, France tonight" in ask(monkeypatch, "Will it rain in Paris tonight?", ToolBox(data))["reply"]
    data["location"]["localtime"] = "2026-12-25 13:05"
    assert "already past that" in ask(monkeypatch, "Will it rain in Paris this morning?", ToolBox(data))["reply"]


def test_weekend_and_week(monkeypatch):
    assert ask(monkeypatch, "What's the weather in Paris this weekend?", ToolBox(week()))["reply"] == (
        "In Paris, France: Saturday, partly cloudy, high 52°F, low 47°F. Sunday, "
        + weather._sky(PARIS["forecast"]["forecastday"][0]["day"]) + ", high 53°F, low 49°F.")
    reply = ask(monkeypatch, "What's the weather in Paris this week?", ToolBox(week()))["reply"]
    assert "highs run from 52°F to 53°F. Rain is likely every day." in reply


def test_clear_skies_read_naturally(monkeypatch):
    data = copy.deepcopy(PARIS)
    data["current"]["condition"]["text"] = "Clear "
    assert ask(monkeypatch, "Weather in Paris", ToolBox(data))["reply"].startswith("In Paris, France it's 50°F and clear.")


@pytest.mark.parametrize("sat, sun, reply", [
    (10, 75, "Probably. The chance of rain in Paris, France is 10% on Saturday and 75% on Sunday."),
    (10, 0, "Probably not. The chance of rain in Paris, France is 10% on Saturday and 0% on Sunday."),
])
def test_rain_this_weekend_covers_both_days(monkeypatch, sat, sun, reply):
    data = week()                                   # starts on a Friday
    for i, chance in ((1, sat), (2, sun)):
        data["forecast"]["forecastday"][i]["day"]["daily_chance_of_rain"] = chance
    assert ask(monkeypatch, "Will it rain in Paris this weekend?", ToolBox(data))["reply"] == reply


def test_rain_this_week_names_the_likely_days(monkeypatch):
    data = week()
    for i, d in enumerate(data["forecast"]["forecastday"]):
        d["day"]["daily_chance_of_rain"] = {1: 40, 2: 75}.get(i, 5)
    assert ask(monkeypatch, "Will it rain in Paris this week?", ToolBox(data))["reply"] == (
        "Probably. The chance of rain in Paris, France is 40% on Saturday and 75% on Sunday. The other days are under 30%.")


@pytest.mark.parametrize("text, expected", [
    ("I would like you to use the toolbox to find out the next time it will rain in Atlanta.", Ask("rain", "Atlanta", "next")),
    ("When's the next time you're going to rain? Use the toolbox to answer.", Ask("rain", None, "next")),
    ("When will it rain in Atlanta?", Ask("rain", "Atlanta", "next")), ("When is it going to rain next?", Ask("rain", None, "next")),
    ("When will it next rain in Paris?", Ask("rain", "Paris", "next")), ("When will it snow in Denver?", Ask("snow", "Denver", "next")),
    ("Can you tell me what time it is in Los Angeles, California?", Ask("time", "Los Angeles California")),
    ("What time is it in Tokyo right now?", Ask("time", "Tokyo")),
    ("What time is it?", None), ("What's the time?", None), ("Tell me the next time a flight lands in Atlanta.", None),
])
def test_next_rain_and_the_time_elsewhere(text, expected):
    got = parse(text)
    assert (got and Ask(got.kind, got.place and got.place.replace(",", ""), got.when)) == expected


def test_next_rain(monkeypatch):
    # The first hour at 50% or more in the real forecast is 58% at 22:00 on Saturday.
    assert ask(monkeypatch, "When will it rain in Paris?", ToolBox(PARIS))["reply"] == \
        "The next likely rain in Paris, France is on Saturday around 10 PM, with a 58% chance."
    assert ask(monkeypatch, "When will it snow in Paris?", ToolBox(PARIS))["reply"] == \
        "There's no snow in the 2-day forecast for Paris, France."
    dry = copy.deepcopy(PARIS)
    for d in dry["forecast"]["forecastday"]:
        for h in d["hour"]:
            h["chance_of_rain"] = min(h["chance_of_rain"], 40)
    assert ask(monkeypatch, "When will it rain in Paris?", ToolBox(dry))["reply"] == \
        "Rain isn't likely in Paris, France in the next 2 days. The highest chance is 40%, on Saturday."
    dry["current"]["condition"]["text"] = "Light rain"
    assert ask(monkeypatch, "When will it rain in Paris?", ToolBox(dry))["reply"] == "It's raining in Paris, France now."


def test_the_time_in_another_city(monkeypatch):
    from datetime import datetime, timezone

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 25, 23, 5, tzinfo=timezone.utc).astimezone(tz)
    monkeypatch.setattr(weather, "datetime", Clock)
    box = ToolBox(PARIS)
    assert ask(monkeypatch, "What time is it in Paris?", box)["reply"] == "It's 12:05 AM on Saturday in Paris, France."
    assert box.calls == [(weather.CURRENT, {"q": "Paris"})]


def test_a_day_the_forecast_does_not_reach(monkeypatch):
    assert ask(monkeypatch, "Will it rain in Paris on Tuesday?", ToolBox(PARIS))["reply"] == \
        "The forecast I got for Paris, France doesn't reach Tuesday."


@pytest.mark.parametrize("box, reply", [
    (ToolBox(error=toolbox_client.ToolBoxUnavailable("ToolBox unreachable at x")), weather.NO_TOOLBOX),
    (ToolBox(error=toolbox_client.ToolBoxTimeout("didn't answer in time")), weather.FAILED),
    (ToolBox(error=toolbox_client.ToolBoxUnavailable("ToolBox call() failed: boom")), weather.FAILED),
    (ToolBox("quota exceeded", is_error=True), weather.FAILED),
    (ToolBox("not json"), weather.FAILED),
    (ToolBox({"location": PARIS["location"]}), weather.FAILED),
    (ToolBox(json.dumps(PARIS)[:8000] + "\n… (truncated, 60000 more chars)"), weather.FAILED),
])
def test_a_failed_lookup_says_so_with_no_figures(monkeypatch, box, reply):
    out = ask(monkeypatch, "Weather in Paris tomorrow", box)
    assert out["reply"] == reply
    assert out["tool_steps"][0]["status"] == "error"


def test_unknown_place(monkeypatch):
    for box in (ToolBox("WeatherAPI error 1006: No matching location found.", is_error=True),
                ToolBox(error=toolbox_client.ToolBoxUnavailable("ToolBox call() failed: 1006: No matching location found."))):
        assert ask(monkeypatch, "Weather in Zzqxville", box)["reply"] == \
            "I couldn't find a place called Zzqxville. Which city did you mean?"


def test_a_different_place_is_not_passed_off_as_the_answer(monkeypatch):
    out = ask(monkeypatch, "What's the weather in Springfield?", ToolBox(PARIS))
    assert out["reply"] == "I looked for Springfield and the closest I got was Paris, France. Which city did you mean?"


@pytest.mark.parametrize("asked, name, region, country", [
    ("New York City", "New York", "New York", "United States of America"), ("Tokyo Japan", "Tokyo", "Tokyo", "Japan"),
    ("Accra, Ghana", "Accra", "Greater Accra", "Ghana"), ("St. Louis", "Saint Louis", "Missouri", "United States of America"),
    ("Zurich", "Zürich", "", "Switzerland"), ("Paris Texas", "Paris", "Texas", "United States of America"),
])
def test_the_same_place_written_differently(asked, name, region, country):
    assert weather._is_that_place(asked, {"name": name, "region": region, "country": country})


def test_asks_for_the_city_then_uses_the_answer(monkeypatch):
    box = ToolBox(PARIS)
    assert ask(monkeypatch, "Will it rain tomorrow?", box)["reply"] == weather.WHICH
    assert box.calls == []
    assert ask(monkeypatch, "Paris.", box)["reply"].endswith("in Paris, France tomorrow.")


def test_follow_ups(monkeypatch):
    box = ToolBox(PARIS)
    ask(monkeypatch, "What's the weather in Rome tomorrow?", box)
    ask(monkeypatch, "What about Paris?", box)
    ask(monkeypatch, "And today?", box)
    assert [c[1] for c in box.calls] == [{"q": "Rome", "days": 2}, {"q": "Paris", "days": 2}, {"q": "Paris", "days": 1}]
    box = ToolBox(PARIS)
    ask(monkeypatch, "What's the weather in Paris?", box)
    assert "tomorrow" in ask(monkeypatch, "What about tomorrow?", box)["reply"]
    assert "tonight" in ask(monkeypatch, "Will it rain there tonight?", box)["reply"]


@pytest.mark.parametrize("text", ["Never mind.", "Open Safari.", "No.", "Close it."])
def test_another_request_after_which_city_is_not_a_place(monkeypatch, text):
    box = ToolBox(PARIS)
    ask(monkeypatch, "What's the weather?", box)
    assert weather.answer(text, {"enabled": True}) is None
    assert box.calls == []
    assert weather.answer("Paris", {"enabled": True}) is None      # the question is over


def test_a_follow_up_is_forgotten_after_a_while(monkeypatch):
    box = ToolBox(PARIS)
    ask(monkeypatch, "What's the weather in Paris?", box)
    now = weather.time.monotonic()
    monkeypatch.setattr(weather.time, "monotonic", lambda: now + weather.FOLLOW_UP_S + 1)
    assert weather.answer("What about London?", {"enabled": True}) is None


def test_toolbox_off(monkeypatch):
    box = ToolBox(PARIS)
    assert ask(monkeypatch, "Weather in Paris", box, {"enabled": False})["reply"] == weather.TOOLBOX_OFF
    assert box.calls == []


def test_a_call_that_hangs_is_given_up(monkeypatch):
    import asyncio

    client = toolbox_client.ToolBoxClient()

    class Slow:
        async def call_tool(self, *a):
            await asyncio.sleep(30)

    async def ensure(url):
        return Slow()
    monkeypatch.setattr(client, "_ensure", ensure)
    with pytest.raises(toolbox_client.ToolBoxTimeout):
        client.call("http://localhost:1", weather.CURRENT, {}, timeout=0.05)
