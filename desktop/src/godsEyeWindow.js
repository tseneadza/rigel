/**
 * Opens God's Eye View's globe (http://localhost:4173) in its own floating
 * window. Like nativeWindow.js, it does nothing outside a Tauri webview (the
 * plain browser dev preview), so callers can use it without guarding.
 */
const GLOBE_URL = "http://localhost:4173";
const isTauri = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

let openedWindow = null;

/** Returns true when a window was opened (or focused), false outside Tauri. */
export async function openGlobeWindow(url = GLOBE_URL) {
  if (!isTauri()) return false;
  const { WebviewWindow } = await import("@tauri-apps/api/webviewWindow");
  if (openedWindow) {
    try {
      await openedWindow.setFocus();
      return true;
    } catch {
      openedWindow = null; // the window was closed; open a new one
    }
  }
  openedWindow = new WebviewWindow("gods-eye", {
    url,
    title: "God's Eye View",
    width: 760,
    height: 520,
    resizable: true,
    alwaysOnTop: true,
  });
  return true;
}
