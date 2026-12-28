/**
 * Opens God's Eye View's globe (http://localhost:4173) in its own floating
 * window. Like nativeWindow.js, it does nothing outside a Tauri webview (the
 * plain browser dev preview), so callers can use it without guarding.
 *
 * The window first opens beside Rigel's, so it doesn't cover the result cards,
 * and after that wherever Tony last left it.
 *
 * It shows only the globe: `?embed=1` is the globe app's own bare view, with no
 * panels, HUD or voice controls, so the only voice is Rigel's.
 */
import { openGlobeOrb } from "./globeOrb.js";

const GLOBE_URL = "http://localhost:4173";
const LABEL = "gods-eye";
const BOUNDS_KEY = "rigel.godsEyeWindow";
const DEFAULT_SIZE = { width: 760, height: 520 };
const GAP = 12;
const isTauri = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

export function savedBounds() {
  try {
    const b = JSON.parse(localStorage.getItem(BOUNDS_KEY));
    return ["x", "y", "width", "height"].every((k) => Number.isFinite(b?.[k])) && b.width > 100 && b.height > 100
      ? b
      : null;
  } catch {
    return null;
  }
}

/** Whether enough of the window's title bar is on one of the screens to grab it. */
export function onScreen(b, screens) {
  return screens.some(
    (s) => b.x + b.width > s.x + 80 && b.x < s.x + s.width - 80 && b.y >= s.y && b.y < s.y + s.height - 40
  );
}

/** Right of Rigel's window, else left of it, else against the screen's right edge. */
export function besideRigel(rigel, screen, size = DEFAULT_SIZE) {
  const right = rigel.x + rigel.width + GAP;
  const left = rigel.x - size.width - GAP;
  const x =
    right + size.width <= screen.x + screen.width
      ? right
      : left >= screen.x
        ? left
        : screen.x + screen.width - size.width;
  const y = Math.max(screen.y, Math.min(rigel.y, screen.y + screen.height - size.height));
  return { x, y, ...size };
}

const logical = (position, size, scale) => ({
  x: position.x / scale,
  y: position.y / scale,
  width: size.width / scale,
  height: size.height / scale,
});

async function startBounds() {
  const { getCurrentWindow, availableMonitors, currentMonitor } = await import("@tauri-apps/api/window");
  const saved = savedBounds();
  if (saved) {
    const screens = (await availableMonitors()).map((m) => logical(m.position, m.size, m.scaleFactor));
    if (onScreen(saved, screens)) return saved;
  }
  const win = getCurrentWindow();
  const [position, size, scale, monitor] = await Promise.all([
    win.outerPosition(),
    win.outerSize(),
    win.scaleFactor(),
    currentMonitor(),
  ]);
  if (!monitor) return DEFAULT_SIZE;
  return besideRigel(logical(position, size, scale), logical(monitor.position, monitor.size, monitor.scaleFactor));
}

async function rememberBounds(win) {
  const save = async () => {
    try {
      if (await win.isMinimized()) return;
      const [position, size, scale] = await Promise.all([win.outerPosition(), win.innerSize(), win.scaleFactor()]);
      localStorage.setItem(BOUNDS_KEY, JSON.stringify(logical(position, size, scale)));
    } catch {
      // the window closed while we were asking
    }
  };
  await win.onMoved(save);
  await win.onResized(save);
}

/** The same view of the globe with nothing drawn over it. */
export function bareGlobe(url) {
  const bare = new URL(url || GLOBE_URL);
  bare.searchParams.set("embed", "1");
  return bare.href;
}

/**
 * Opens the globe, on `url` when given (a view one of its tools made). An open
 * window is brought forward and moved to that view. Returns false outside Tauri,
 * and throws when the window can't be made.
 */
export async function openGlobeWindow(url, view) {
  if (!isTauri()) return false;
  try {
    return await showGlobe(url, view);
  } catch (err) {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("globe_window_failed", { reason: String(err?.message || err) }).catch(() => {});
    throw err;
  }
}

/** The globe is worth having without the orb, so a failure is only logged. */
function addOrb(globe) {
  openGlobeOrb(globe).catch((err) => console.error("Couldn't put Rigel's orb on the globe:", err));
}

/** Hands the open globe a view, which it flies to without reloading. */
async function applyView(view) {
  const { invoke } = await import("@tauri-apps/api/core");
  await invoke("globe_show_view", { view });
}

async function showGlobe(url, view) {
  const { WebviewWindow } = await import("@tauri-apps/api/webviewWindow");
  const open = await WebviewWindow.getByLabel(LABEL);
  if (open) {
    addOrb(open);
    if (view) await applyView(view);
    else if (url) {
      const { invoke } = await import("@tauri-apps/api/core");
      await invoke("globe_navigate", { url: bareGlobe(url) });
    }
    await open.unminimize().catch(() => {});
    await open.setFocus();
    return true;
  }
  const win = new WebviewWindow(LABEL, {
    url: bareGlobe(url),
    title: "God's Eye View",
    ...(await startBounds().catch(() => DEFAULT_SIZE)),
    resizable: true,
    alwaysOnTop: true,
  });
  await new Promise((resolve, reject) => {
    win.once("tauri://created", resolve);
    win.once("tauri://error", (event) => reject(new Error(String(event.payload))));
  });
  rememberBounds(win).catch(() => {});
  addOrb(win);
  if (view?.follow?.cockpit) await applyView(view);   // the link only follows the plane
  return true;
}
