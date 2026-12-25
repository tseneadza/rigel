import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";

const voice = vi.hoisted(() => ({ progress: null, state: null, trained: false, finish: null, takes: {} }));
vi.mock("../voice.js", async (original) => ({
  ...(await original()),
  onEnrollProgress: async (cb) => ((voice.progress = cb), () => {}),
  onVoiceState: async (cb) => ((voice.state = cb), () => {}),
  getWakewordStatus: async () => voice.trained,
  getStopwordStatus: async () => voice.trained,
  getTakeCount: async (phrase) => voice.takes[phrase] ?? 0,
  playTake: vi.fn(async () => {}),
  stopSpeaking: vi.fn(async () => {}),
  enrollStopword: vi.fn(() => new Promise((resolve, reject) => (voice.finish = { resolve, reject }))),
  clearStopword: vi.fn(async () => {}),
}));

import SettingsPanel from "../components/SettingsPanel.jsx";
import { enrollStopword, clearStopword, playTake, stopSpeaking } from "../voice.js";

async function openVoiceTab() {
  render(<SettingsPanel open onClose={() => {}} orbConfig={{}} onOrbConfigChange={() => {}} />);
  fireEvent.click(await screen.findByRole("button", { name: /^voice$/i }));
}

beforeEach(() => {
  voice.trained = false;
  voice.takes = {};
  vi.clearAllMocks();
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({}) })));
});

describe("stop word row", () => {
  it("records, shows its own progress, and blocks both buttons meanwhile", async () => {
    await openVoiceTab();
    fireEvent.click(screen.getByRole("button", { name: "Record stop word" }));
    expect(enrollStopword).toHaveBeenCalledTimes(1);

    act(() => voice.progress({ phrase: "stop", stage: "recording", index: 1, total: 3 }));
    expect(screen.getByText(/Say your stop word now/)).toHaveTextContent("(2/3)");
    expect(screen.queryByText(/Say your wake phrase now/)).toBeNull();
    expect(screen.getByRole("button", { name: "Record stop word" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Record wake phrase" })).toBeDisabled();

    await act(async () => voice.finish.resolve());
    expect(screen.getByText("Stop word saved.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Re-record stop word" })).toBeEnabled();
  });

  it("shows why a recording failed", async () => {
    await openVoiceTab();
    fireEvent.click(screen.getByRole("button", { name: "Record stop word" }));
    // Native commands reject with a plain string (live bug, 2026-12-25: a bare "⚠").
    await act(async () => voice.finish.reject("Didn't hear anything on recording 2 of 3."));
    expect(screen.getByText(/Didn't hear anything on recording 2 of 3/)).toBeInTheDocument();
  });

  it("clears a trained stop word", async () => {
    voice.trained = true;
    await openVoiceTab();
    await screen.findByRole("button", { name: "Re-record stop word" });
    fireEvent.click(screen.getAllByRole("button", { name: "Clear" })[1]);
    await waitFor(() => expect(screen.getByRole("button", { name: "Record stop word" })).toBeInTheDocument());
    expect(clearStopword).toHaveBeenCalledTimes(1);
  });
});

describe("playing back recordings", () => {
  it("plays a take, marks it, and unmarks it when it ends", async () => {
    voice.trained = true;
    voice.takes = { rigel: 3, stop: 3 };
    await openVoiceTab();
    fireEvent.click(await screen.findByRole("button", { name: "Play stop word take 2" }));
    expect(playTake).toHaveBeenCalledWith("stop", 1);
    expect(screen.getByRole("button", { name: "Stop stop word take 2" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Play wake word take 2" })).toBeInTheDocument();

    act(() => voice.state({ state: "idle" }));
    expect(screen.getByRole("button", { name: "Play stop word take 2" })).toBeInTheDocument();
  });

  it("stops a take when it is clicked again", async () => {
    voice.trained = true;
    voice.takes = { rigel: 3 };
    await openVoiceTab();
    fireEvent.click(await screen.findByRole("button", { name: "Play wake word take 1" }));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Stop wake word take 1" })));
    expect(stopSpeaking).toHaveBeenCalledTimes(1);
    expect(playTake).toHaveBeenCalledTimes(1);
  });

  it("says when a trained word's recordings weren't kept", async () => {
    voice.trained = true;
    voice.takes = { stop: 3 };
    await openVoiceTab();
    expect(await screen.findByText(/recordings behind this wake word weren't kept/)).toBeInTheDocument();
    expect(screen.queryByText(/recordings behind this stop word/)).toBeNull();
  });

  it("offers nothing to play for a word that isn't trained", async () => {
    await openVoiceTab();
    expect(screen.queryByRole("button", { name: /take/i })).toBeNull();
    expect(screen.queryByText(/weren't kept/)).toBeNull();
  });
});
