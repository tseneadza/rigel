// A spoken request that takes a while gets one "One moment." instead of silence.
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, act } from "@testing-library/react";

const h = vi.hoisted(() => ({ transcript: null, state: null, finish: null, approvals: [] }));

vi.mock("../voice.js", async (original) => ({
  ...(await original()),
  onTranscript: async (cb) => ((h.transcript = cb), () => {}),
  onVoiceState: async (cb) => ((h.state = cb), () => {}),
  speak: vi.fn(async () => {}),
  listenOnce: vi.fn(async () => {}),
  cancelListenOnce: vi.fn(async () => {}),
  setVoiceEnabled: vi.fn(async () => {}),
}));
vi.mock("../api.js", async (original) => {
  const real = await original();
  const never = () => new Promise(() => {});
  return {
    ...Object.fromEntries(Object.keys(real).map((k) => [k, typeof real[k] === "function" ? never : real[k]])),
    sendChat: vi.fn(() => new Promise((resolve, reject) => (h.finish = { resolve, reject }))),
    getToolboxApprovals: async () => ({ approvals: h.approvals }),
    presentToolboxApproval: async () => ({}),
  };
});
vi.mock("../nativeWindow.js", () => ({
  restoreRestingBounds: vi.fn(), shrinkToCorner: vi.fn(), beginWindowDrag: vi.fn(), dragWindowTo: vi.fn(), endWindowDrag: vi.fn(),
}));
vi.mock("../components/RigelOrb.jsx", () => ({ default: ({ state }) => <div data-testid="orb">{state}</div> }));

import App from "../App.jsx";
import { speak } from "../voice.js";

const spoken = () => speak.mock.calls.map(([text]) => text);
const wait = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const reply = (text) => act(async () => { h.finish.resolve({ reply: text, commands: [] }); });
let orb;

async function ask(text) {
  const view = render(<App />);
  orb = () => view.getByTestId("orb").textContent;
  await wait(0);
  await act(async () => { h.transcript({ text, listen_once: false }); });
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  h.approvals = [];
});
afterEach(() => vi.useRealTimers());

describe("a slow spoken reply", () => {
  it("says one moment once, and stays on thinking until the reply", async () => {
    await ask("Tell me about Saturn");
    await wait(3400);
    expect(spoken()).toEqual([]);
    await wait(200);
    expect(spoken()).toEqual(["One moment."]);
    act(() => h.state({ state: "speaking" }));
    expect(orb()).toBe("thinking"); // or the shrunken window would pop open
    act(() => h.state({ state: "idle" }));
    expect(orb()).toBe("thinking");
    await wait(30000);
    await reply("It has rings.");
    expect(spoken()).toEqual(["One moment.", "It has rings."]);
    act(() => h.state({ state: "speaking" }));
    expect(orb()).toBe("speaking");
  });

  it("says nothing extra for a quick reply, even long after it", async () => {
    await ask("Tell me about Saturn");
    await wait(2000);
    await reply("It has rings.");
    await wait(10000);
    expect(spoken()).toEqual(["It has rings."]);
  });

  it("says nothing extra once a request has failed", async () => {
    await ask("Tell me about Saturn");
    await act(async () => { h.finish.reject(new Error("down")); });
    await wait(10000);
    expect(spoken()).toEqual(["⚠ Rigel is offline (down)."]);
  });

  it("never talks over an approval question", async () => {
    h.approvals = [{ id: "a1", status: "pending", spoken: "I need your OK.", message: "Delete it", tool: "x.y" }];
    await ask("Delete the file");
    await wait(10000);
    expect(spoken()).not.toContain("One moment.");
  });
});
