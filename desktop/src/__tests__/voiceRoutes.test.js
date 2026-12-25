import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

const stopSpeaking = vi.fn(() => Promise.resolve());
vi.mock("../voice.js", () => ({ stopSpeaking: (...a) => stopSpeaking(...a) }));

import { runLocalRoute, timeReply, dateReply } from "../voiceRoutes.js";

// A fixed clock: comparing two reads of the real one fails across a minute.
beforeEach(() => {
  stopSpeaking.mockClear();
  vi.useFakeTimers({ now: new Date(2026, 11, 25, 15, 5) });
});
afterEach(() => vi.useRealTimers());

describe("stop route", () => {
  it.each(["stop", "Stop.", "Rigel, stop", "hey Rigel stop it", "wait", "be quiet", "that’s enough", "Stop talking!"])(
    "cuts speech for %j and speaks nothing",
    async (text) => {
      const res = await runLocalRoute(text);
      expect(res).toEqual({ reply: "", commands: [], local: "stop" });
      expect(stopSpeaking).toHaveBeenCalledTimes(1);
    }
  );

  it.each(["wait, open Safari", "don't stop the music", "stop the timer in my calendar", "I wait for the bus"])(
    "does not treat %j as a stop",
    async (text) => {
      expect(await runLocalRoute(text)).toBeNull();
      expect(stopSpeaking).not.toHaveBeenCalled();
    }
  );
});

describe("time and date routes", () => {
  it("answers the time without a model", async () => {
    const res = await runLocalRoute("What time is it?");
    expect(res.local).toBe("time");
    expect(res.reply).toBe(timeReply());
    expect(res.reply).toMatch(/^It's .+\.$/);
  });

  it("answers the date for each common wording", async () => {
    for (const text of ["what's the date", "What is today's date?", "what day is it", "Rigel, what day is today"]) {
      const res = await runLocalRoute(text);
      expect(res.local).toBe("date");
      expect(res.reply).toBe(dateReply());
    }
  });

  it.each(["What's the... date?", "What's the, date?", "What\u2019s the\u2026 date?"])(
    "still answers when a pause is transcribed as punctuation: %j",
    async (text) => {
      expect((await runLocalRoute(text))?.local).toBe("date");
    }
  );

  it("leaves other sentences to the brain", async () => {
    expect(await runLocalRoute("what time is my flight")).toBeNull();
    expect(await runLocalRoute("open Safari")).toBeNull();
    expect(await runLocalRoute("")).toBeNull();
  });

  it("formats a fixed date and time", () => {
    const d = new Date(2026, 11, 25, 15, 5);
    expect(dateReply(d)).toMatch(/December 25, 2026/);
    expect(timeReply(d)).toMatch(/3:05/);
  });
});
