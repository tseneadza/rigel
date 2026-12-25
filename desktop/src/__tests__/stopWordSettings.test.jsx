import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";

const voice = vi.hoisted(() => ({ progress: null, trained: false, finish: null }));
vi.mock("../voice.js", async (original) => ({
  ...(await original()),
  onEnrollProgress: async (cb) => ((voice.progress = cb), () => {}),
  getStopwordStatus: async () => voice.trained,
  enrollStopword: vi.fn(() => new Promise((resolve, reject) => (voice.finish = { resolve, reject }))),
  clearStopword: vi.fn(async () => {}),
}));

import SettingsPanel from "../components/SettingsPanel.jsx";
import { enrollStopword, clearStopword } from "../voice.js";

async function openVoiceTab() {
  render(<SettingsPanel open onClose={() => {}} orbConfig={{}} onOrbConfigChange={() => {}} />);
  fireEvent.click(await screen.findByRole("button", { name: /^voice$/i }));
}

beforeEach(() => {
  voice.trained = false;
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
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Record stop word" })).toBeInTheDocument());
    expect(clearStopword).toHaveBeenCalledTimes(1);
  });
});
