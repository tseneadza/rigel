import { act, fireEvent, render, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ on: {}, focus: null, emit: vi.fn(async () => {}), orb: null, globe: null }));
vi.mock("@tauri-apps/api/event", () => ({
  emit: h.emit,
  emitTo: vi.fn(async () => {}),
  listen: async (event, fn) => {
    h.on[event] = fn;
    return () => {};
  },
}));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => h.orb,
  currentMonitor: async () => ({ position: { x: 0, y: 0 }, size: { width: 2880, height: 1800 } }),
  Window: { getByLabel: async () => h.globe },
}));
import GlobeOrb from "../components/GlobeOrb.jsx";
import { GLOBE_FRONT, ORB_CLICK, ORB_READY, ORB_STATE, cornerPoint, nearestCorner, savedCorner } from "../globeOrb.js";

const GLOBE = { x: 100, y: 200, width: 1000, height: 800 };

describe("corners", () => {
  it("places the orb inside each corner of the globe", () => {
    expect(cornerPoint("top-right", GLOBE, 130, 8)).toEqual({ x: 962, y: 208 });
    expect(cornerPoint("bottom-left", GLOBE, 130, 8)).toEqual({ x: 108, y: 862 });
  });

  it("finds the nearest corner, and starts at the top right", () => {
    expect(nearestCorner({ x: 300, y: 900 }, GLOBE)).toBe("bottom-left");
    expect(nearestCorner({ x: 900, y: 300 }, GLOBE)).toBe("top-right");
    localStorage.setItem("rigel.globeOrbCorner", "nowhere");
    expect(savedCorner()).toBe("top-right");
  });
});

describe("GlobeOrb", () => {
  let at;
  beforeEach(() => {
    localStorage.clear();
    h.emit.mockClear();
    window.__TAURI_INTERNALS__ = {};
    Element.prototype.setPointerCapture = () => {};
    at = { x: 962, y: 208 };
    h.orb = {
      outerPosition: async () => at,
      outerSize: async () => ({ width: 130, height: 130 }),
      scaleFactor: async () => 1,
      setPosition: vi.fn(async (p) => { at = { x: p.x, y: p.y }; }),
      setIgnoreCursorEvents: vi.fn(async () => {}),
    };
    h.globe = {
      innerPosition: async () => ({ x: GLOBE.x, y: GLOBE.y }),
      innerSize: async () => ({ width: GLOBE.width, height: GLOBE.height }),
      scaleFactor: async () => 1,
      isFocused: async () => true,
      onFocusChanged: async (fn) => { h.focus = fn; return () => {}; },
      onMoved: async () => () => {},
      onResized: async () => () => {},
    };
  });

  const show = async () => {
    const view = render(<GlobeOrb />);
    await waitFor(() => expect(h.emit).toHaveBeenCalledWith(ORB_READY));
    const orb = view.container.querySelector(".rigel-orb");
    // jsdom has no PointerEvent, so fireEvent.pointer* would drop the coordinates.
    const pointer = (type, screenX, screenY) => fireEvent(orb, new MouseEvent(type, { bubbles: true, button: 0, screenX, screenY }));
    return { ...view, orb, pointer };
  };

  it("shows the state it is sent, only while the globe is in front", async () => {
    const { container, orb } = await show();
    act(() => h.on[ORB_STATE]({ payload: { state: "recording", caption: "Listening…" } }));
    expect(orb.dataset.state).toBe("recording");
    expect(orb.textContent).toBe("Listening…");
    expect(container.firstChild.dataset.front).toBe("true");
    act(() => h.focus({ payload: false }));
    expect(container.firstChild.dataset.front).toBe("false");
    expect(h.orb.setIgnoreCursorEvents).toHaveBeenLastCalledWith(true);
    expect(h.emit).toHaveBeenLastCalledWith(GLOBE_FRONT, false);
  });

  it("asks Rigel to listen on a click, without moving", async () => {
    const { pointer } = await show();
    pointer("pointerdown", 1000, 250);
    pointer("pointermove", 1001, 251);
    pointer("pointerup", 1001, 251);
    await waitFor(() => expect(h.emit).toHaveBeenCalledWith(ORB_CLICK));
    expect(localStorage.getItem("rigel.globeOrbCorner")).toBeNull();
  });

  it("settles in the nearest corner after a drag, remembers it, and doesn't listen", async () => {
    const { pointer } = await show();
    pointer("pointerdown", 1000, 250);
    pointer("pointermove", 400, 850);
    pointer("pointerup", 400, 850);
    await waitFor(() => expect(savedCorner()).toBe("bottom-left"));
    await waitFor(() => expect(at).toEqual({ x: 108, y: 862 }));
    expect(h.emit).not.toHaveBeenCalledWith(ORB_CLICK);
  });
});
