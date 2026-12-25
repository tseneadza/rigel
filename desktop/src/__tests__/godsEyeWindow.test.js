import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ open: null, created: [], error: null, invoke: vi.fn(async () => {}) }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: h.invoke }));
vi.mock("@tauri-apps/api/webviewWindow", () => ({
  WebviewWindow: class {
    constructor(label, options) {
      h.created.push({ label, options });
    }
    once(name, fn) {
      if (name === (h.error ? "tauri://error" : "tauri://created")) fn({ payload: h.error });
    }
    innerSize = async () => ({});
    onMoved = async () => {};
    onResized = async () => {};
    static getByLabel = async () => h.open;
  },
}));
const screen = { position: { x: 0, y: 0 }, size: { width: 2880, height: 1800 }, scaleFactor: 2 };
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({
    outerPosition: async () => ({ x: 0, y: 100 }),
    outerSize: async () => ({ width: 1200, height: 1000 }),
    scaleFactor: async () => 2,
  }),
  currentMonitor: async () => screen,
  availableMonitors: async () => [screen],
}));
vi.mock("../globeOrb.js", () => ({ openGlobeOrb: vi.fn(async () => {}) }));
import { openGlobeOrb } from "../globeOrb.js";
import { bareGlobe, besideRigel, onScreen, openGlobeWindow } from "../godsEyeWindow.js";

const VIEW = "http://localhost:4173/#v=2&lat=33.75";
const BARE = "http://localhost:4173/?embed=1#v=2&lat=33.75";
const SCREEN = { x: 0, y: 0, width: 1440, height: 900 };

describe("openGlobeWindow", () => {
  beforeEach(() => {
    h.open = null;
    h.error = null;
    h.created.length = 0;
    h.invoke.mockClear();
    localStorage.clear();
    window.__TAURI_INTERNALS__ = {};
  });
  afterEach(() => delete window.__TAURI_INTERNALS__);

  it("does nothing outside the app", async () => {
    delete window.__TAURI_INTERNALS__;
    expect(await openGlobeWindow(VIEW)).toBe(false);
    expect(h.created).toEqual([]);
  });

  it("opens on the view it was given, beside Rigel", async () => {
    await openGlobeWindow(VIEW);
    expect(h.created[0].options).toMatchObject({ url: BARE, x: 612, y: 50 });
  });

  it("puts Rigel's orb on the globe, and opens the globe even if that fails", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    openGlobeOrb.mockClear();
    openGlobeOrb.mockRejectedValueOnce(new Error("no orb"));
    expect(await openGlobeWindow(VIEW)).toBe(true);
    expect(openGlobeOrb).toHaveBeenCalledTimes(1);
  });

  it("says why when the window can't be made", async () => {
    h.error = "not allowed";
    await expect(openGlobeWindow(VIEW)).rejects.toThrow("not allowed");
    expect(h.invoke).toHaveBeenCalledWith("globe_window_failed", { reason: "not allowed" });
  });

  it("opens where it was last left, unless that screen is gone", async () => {
    localStorage.setItem("rigel.godsEyeWindow", JSON.stringify({ x: 40, y: 60, width: 500, height: 400 }));
    await openGlobeWindow();
    expect(h.created[0].options).toMatchObject({ x: 40, y: 60, width: 500 });
    localStorage.setItem("rigel.godsEyeWindow", JSON.stringify({ x: 5000, y: 60, width: 500, height: 400 }));
    await openGlobeWindow();
    expect(h.created[1].options.x).toBe(612);
  });

  it("moves an open window to the new view instead of opening another", async () => {
    h.open = { unminimize: vi.fn(async () => {}), setFocus: vi.fn(async () => {}) };
    await openGlobeWindow(VIEW);
    expect(h.invoke).toHaveBeenCalledWith("globe_navigate", { url: BARE });
    expect(h.open.setFocus).toHaveBeenCalled();
    expect(h.created).toEqual([]);
  });
});

describe("a view from a tool", () => {
  const cockpit = { layers: ["flights"], follow: { kind: "aircraft", id: "ad479d", cockpit: true } };
  beforeEach(() => {
    h.open = null;
    h.error = null;
    h.created.length = 0;
    h.invoke.mockClear();
    window.__TAURI_INTERNALS__ = {};
  });
  afterEach(() => delete window.__TAURI_INTERNALS__);

  it("goes to an open window as a view, not a link", async () => {
    h.open = { unminimize: vi.fn(async () => {}), setFocus: vi.fn(async () => {}) };
    await openGlobeWindow(VIEW, cockpit);
    expect(h.invoke.mock.calls).toEqual([["globe_show_view", { view: cockpit }]]);
  });

  it("enters the cockpit in a new window too, and otherwise lets the link do it", async () => {
    await openGlobeWindow(VIEW, cockpit);
    expect(h.invoke).toHaveBeenCalledWith("globe_show_view", { view: cockpit });
    h.invoke.mockClear();
    await openGlobeWindow(VIEW, { layers: [], follow: null });
    expect(h.invoke).not.toHaveBeenCalled();
  });
});

describe("bareGlobe", () => {
  it("asks for the globe without panels or voice controls, once", () => {
    expect(bareGlobe()).toBe("http://localhost:4173/?embed=1");
    expect(bareGlobe(VIEW)).toBe(BARE);
    expect(bareGlobe(BARE)).toBe(BARE);
  });
});

describe("placement", () => {
  it("uses the left side, then the screen edge, when the right has no room", () => {
    expect(besideRigel({ x: 800, y: 0, width: 600, height: 500 }, SCREEN).x).toBe(28);
    expect(besideRigel({ x: 80, y: 40, width: 1280, height: 820 }, SCREEN)).toMatchObject({ x: 680, y: 40 });
  });
  it("knows when a saved spot can't be reached", () => {
    expect(onScreen({ x: 1430, y: 10, width: 500, height: 400 }, [SCREEN])).toBe(false);
    expect(onScreen({ x: 100, y: 10, width: 500, height: 400 }, [SCREEN])).toBe(true);
  });
});
