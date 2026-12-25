import { act, render, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { h, keep } = vi.hoisted(() => {
  const h = { on: {} };
  const keep = (name) => async (fn) => {
    h.on[name] = fn;
    return () => {};
  };
  return { h, keep };
});
vi.mock("../voice.js", async (original) => ({
  ...(await original()),
  onVoiceState: keep("state"),
  onTranscript: keep("transcript"),
  onVoiceError: keep("error"),
  listenOnce: vi.fn(async () => {}),
  cancelListenOnce: vi.fn(async () => {}),
  stopSpeaking: vi.fn(async () => {}),
  speak: vi.fn(async () => {}),
}));
vi.mock("../globeOrb.js", async (original) => ({
  ...(await original()),
  onOrb: async (event, fn) => keep(event)(fn),
  sendToOrb: vi.fn(async () => {}),
  focusRigel: vi.fn(async () => {}),
  globeOnTop: vi.fn(async () => {}),
}));
vi.mock("../api.js", async (original) => {
  const real = await original();
  const calls = Object.fromEntries(Object.keys(real).map((k) => [k, vi.fn(async () => ({}))]));
  return {
    ...calls,
    getLogs: vi.fn(async () => ({ turns: [] })),
    getVoiceConfig: vi.fn(async () => ({ enabled: true })),
    getToolboxApprovals: vi.fn(async () => ({ approvals: [] })),
    listConversations: vi.fn(async () => ({ conversations: [] })),
    sendChat: vi.fn(async () => ({ reply: "Hello.", commands: [] })),
  };
});
import { getToolboxApprovals, sendChat } from "../api.js";
import App from "../App.jsx";
import { GLOBE_FRONT, ORB_CLICK, focusRigel, globeOnTop, sendToOrb } from "../globeOrb.js";
import { cancelListenOnce, listenOnce, stopSpeaking } from "../voice.js";

const send = (name, payload) => act(async () => { await h.on[name](payload); });
const hear = (text) => send("transcript", { text, listen_once: true });

describe("clicking the orb on the globe", () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    Element.prototype.scrollIntoView = () => {};
    render(<App />);
    await waitFor(() => expect(h.on[ORB_CLICK] && h.on.transcript && h.on.state).toBeTruthy());
  });

  it("listens without the wake phrase and treats what it hears as a request", async () => {
    await send(ORB_CLICK);
    expect(listenOnce).toHaveBeenCalledTimes(1);
    await send("state", { state: "recording" });
    expect(sendToOrb).toHaveBeenLastCalledWith("recording", "Listening…");
    await hear("what is flying over Atlanta");
    expect(sendChat).toHaveBeenCalledWith("what is flying over Atlanta");
  });

  it("still drops a recording nobody asked for", async () => {
    await hear("Here is what I found over Atlanta.");
    expect(sendChat).not.toHaveBeenCalled();
  });

  it("doesn't carry over a click that ended in silence", async () => {
    await send(ORB_CLICK);
    await send("state", { state: "recording" });
    await send("state", { state: "idle" });
    await hear("Here is what I found over Atlanta.");
    expect(sendChat).not.toHaveBeenCalled();
  });

  it("stops listening on a second click, and cuts speech short on a click while talking", async () => {
    await send("state", { state: "recording" });
    await send(ORB_CLICK);
    expect(cancelListenOnce).toHaveBeenCalled();
    expect(listenOnce).not.toHaveBeenCalled();
    await send("state", { state: "speaking" });
    await send(ORB_CLICK);
    expect(stopSpeaking).toHaveBeenCalled();
    expect(listenOnce).toHaveBeenCalledTimes(1);
  });

  it("says on the orb when voice is off", async () => {
    listenOnce.mockRejectedValueOnce(new Error("Voice listening is off."));
    await send(ORB_CLICK);
    expect(sendToOrb).toHaveBeenLastCalledWith("idle", "Voice is off");
  });

  it("brings Rigel forward when something needs approval", async () => {
    getToolboxApprovals.mockResolvedValue({
      approvals: [{ id: "A1", tool: "x", server: "x", message: "Send it?", spoken: "Send it?", status: "pending" }],
    });
    let reply;
    sendChat.mockReturnValueOnce(new Promise((resolve) => { reply = resolve; }));
    await send(GLOBE_FRONT, true);
    await send(ORB_CLICK);
    act(() => void h.on.transcript({ text: "send an email", listen_once: true }));
    await waitFor(() => expect(focusRigel).toHaveBeenCalledTimes(1));
    expect(globeOnTop).not.toHaveBeenCalled();
    await act(async () => reply({ reply: "Sent.", commands: [] }));
    await waitFor(() => expect(globeOnTop).toHaveBeenCalledWith(true));
  });
});
