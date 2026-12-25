/**
 * Rigel's orb on top of the globe. A small see-through window attached to the
 * globe's shows Rigel's state while the globe is in front; the main window
 * keeps all the logic and only sends this one its state.
 *
 * The orb never takes the keyboard, so clicking it leaves the globe in front.
 * When the globe isn't in front the orb is made invisible and lets clicks
 * through, rather than hidden: macOS detaches a child window that is hidden.
 */
export const ORB_LABEL = "globe-orb";
export const ORB_SIZE = 130;
export const ORB_STATE = "rigel://orb-state"; // main -> orb: { state, caption }
export const ORB_READY = "rigel://orb-ready"; // orb -> main: send me the state
export const ORB_CLICK = "rigel://orb-click"; // orb -> main
export const GLOBE_FRONT = "rigel://globe-front"; // orb -> main: true or false
const CORNER_KEY = "rigel.globeOrbCorner";
const CORNERS = ["top-left", "top-right", "bottom-left", "bottom-right"];
const MARGIN = 8;
const isTauri = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

/** Top right unless Tony moved it: the globe's photo and cockpit views use the other corners. */
export function savedCorner() {
  const corner = localStorage.getItem(CORNER_KEY);
  return CORNERS.includes(corner) ? corner : "top-right";
}

export const saveCorner = (corner) => localStorage.setItem(CORNER_KEY, corner);

/** Where the orb's window goes, in the same pixels as `globe` ({x, y, width, height}). */
export function cornerPoint(corner, globe, size, margin) {
  return {
    x: corner.endsWith("left") ? globe.x + margin : globe.x + globe.width - size - margin,
    y: corner.startsWith("top") ? globe.y + margin : globe.y + globe.height - size - margin,
  };
}

export function nearestCorner(orb, globe) {
  const top = orb.y < globe.y + globe.height / 2 ? "top" : "bottom";
  return `${top}-${orb.x < globe.x + globe.width / 2 ? "left" : "right"}`;
}

export async function globeBounds(globe) {
  const [position, size, scale] = await Promise.all([globe.innerPosition(), globe.innerSize(), globe.scaleFactor()]);
  return { x: position.x, y: position.y, width: size.width, height: size.height, scale };
}

/** Puts this window in its corner of the globe. */
export async function placeOrb(orb, globe, corner = savedCorner()) {
  const { PhysicalPosition } = await import("@tauri-apps/api/dpi");
  const bounds = await globeBounds(globe);
  const { x, y } = cornerPoint(corner, bounds, ORB_SIZE * bounds.scale, MARGIN * bounds.scale);
  await orb.setPosition(new PhysicalPosition(Math.round(x), Math.round(y)));
}

/** Makes the orb's window over the open globe, if it isn't there yet. */
export async function openGlobeOrb(globe) {
  const { WebviewWindow } = await import("@tauri-apps/api/webviewWindow");
  if (await WebviewWindow.getByLabel(ORB_LABEL)) return;
  const bounds = await globeBounds(globe);
  const { x, y } = cornerPoint(savedCorner(), bounds, ORB_SIZE * bounds.scale, MARGIN * bounds.scale);
  const win = new WebviewWindow(ORB_LABEL, {
    url: "index.html?orb=1",
    title: "Rigel",
    parent: globe.label,
    x: x / bounds.scale,
    y: y / bounds.scale,
    width: ORB_SIZE,
    height: ORB_SIZE,
    transparent: true,
    decorations: false,
    shadow: false,
    resizable: false,
    focus: false,
    focusable: false,
    acceptFirstMouse: true,
    alwaysOnTop: true,
    skipTaskbar: true,
  });
  await new Promise((resolve, reject) => {
    win.once("tauri://created", resolve);
    win.once("tauri://error", (event) => reject(new Error(String(event.payload))));
  });
}

export async function sendToOrb(state, caption) {
  if (!isTauri()) return;
  const { emitTo } = await import("@tauri-apps/api/event");
  await emitTo(ORB_LABEL, ORB_STATE, { state, caption });
}

/** Listens for one of the orb's messages. Returns an unlisten fn. */
export async function onOrb(event, callback) {
  if (!isTauri()) return () => {};
  const { listen } = await import("@tauri-apps/api/event");
  return listen(event, ({ payload }) => callback(payload));
}

/**
 * Brings Rigel's own window in front of the globe while something needs an
 * answer. The globe normally floats above every window, so it stops doing that
 * until `globeOnTop` puts it back.
 */
export async function focusRigel() {
  if (!isTauri()) return;
  await globeOnTop(false);
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().setFocus();
}

export async function globeOnTop(onTop) {
  if (!isTauri()) return;
  const { Window } = await import("@tauri-apps/api/window");
  await (await Window.getByLabel("gods-eye"))?.setAlwaysOnTop(onTop);
}
