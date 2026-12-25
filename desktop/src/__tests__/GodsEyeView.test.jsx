import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api.js", () => ({ getGodsEyeHealth: vi.fn(), callGodsEye: vi.fn() }));
import { getGodsEyeHealth } from "../api.js";
import GodsEyeView from "../components/GodsEyeView.jsx";

describe("GodsEyeView", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("recovers by itself when the globe was only slow at startup", async () => {
    getGodsEyeHealth
      .mockResolvedValueOnce({ up: false, detail: "timed out", restart: "restart-cmd" })
      .mockResolvedValue({ up: true, detail: "HTTP 200", url: "http://localhost:4173" });
    render(<GodsEyeView />);
    await act(async () => {});
    expect(screen.getByText(/slow to answer/)).toBeTruthy();
    expect(screen.queryByText(/restart-cmd/)).toBeNull();
    expect(screen.getByRole("button", { name: "Open globe" }).disabled).toBe(true);
    await act(async () => vi.advanceTimersByTimeAsync(10000));
    expect(screen.getByRole("button", { name: "Open globe" }).disabled).toBe(false);
  });
});
