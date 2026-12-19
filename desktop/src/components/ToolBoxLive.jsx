/**
 * ToolBoxLive — Rigel's Toolbox view is an embed of ToolBox's shared Live view
 * (ToolBox PRD-live-view-hud D22/D23, R21; spec live-view-v8 AC8). ToolBox serves
 * the view at `<base>/live`; Rigel only frames it.
 *
 * Before showing the frame it checks that ToolBox answers (`<base>/status`,
 * 3 s timeout, `no-cors`: the Tauri origin can't read the reply, but an opaque
 * response still proves the service is up, and a network error means it isn't).
 * When ToolBox isn't reachable it shows a message with a Retry button and
 * retries on its own every 10 s, so the view is never a blank frame. It keeps
 * probing every 10 s while the frame is shown too: if ToolBox stops, the
 * message replaces the frame; when it comes back, the frame is loaded afresh.
 *
 * The frame is sandboxed (scripts, same-origin for its own /api, popups for
 * the full-dashboard links) so the framed page can't navigate Rigel's window.
 *
 * "Open in ToolBox" links: inside a frame the Live view posts
 * `{type: "toolbox:open", path}` to Rigel instead of opening a popup. Rigel only
 * accepts it from this frame's window and ToolBox's origin, only a plain path,
 * and hands it to the Rust command `toolbox_open`, which checks the address
 * again and opens it in the system browser.
 */
import { useCallback, useEffect, useRef, useState } from "react";

// The sidecar's default too. Not http://toolbox: port 80 there is a redirect to
// :8795, and CSP frame-src checks the redirect target.
export const DEFAULT_TOOLBOX_BASE = "http://127.0.0.1:8795";
export const FRAME_SANDBOX = "allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox";
export const RETRY_MS = 10000;
export const PROBE_TIMEOUT_MS = 3000;

/** `http://host:port` without a trailing slash or `/mcp`. */
export function toolboxBase(url) {
  if (!url) return DEFAULT_TOOLBOX_BASE;
  return String(url).trim().replace(/\/+$/, "").replace(/\/mcp$/, "") || DEFAULT_TOOLBOX_BASE;
}

/** Resolves true when ToolBox answers at `base`, false otherwise. */
/** Opens `<base><path>` in the system browser through Rigel's Rust command. */
export async function openInBrowser(base, path) {
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke("toolbox_open", { base, path });
}

/** The path to open if `ev` is a valid "toolbox:open" message from `frameWindow` at `base`, else null. */
export function openRequest(ev, frameWindow, base) {
  if (!frameWindow || ev.source !== frameWindow) return null;
  let origin;
  try {
    origin = new URL(base).origin;
  } catch {
    return null;
  }
  if (ev.origin !== origin) return null;
  const d = ev.data;
  if (!d || typeof d !== "object" || d.type !== "toolbox:open" || typeof d.path !== "string") return null;
  const path = d.path;
  if (!path.startsWith("/") || path.startsWith("//") || path.includes("\\") || path.length > 300 || /\s/.test(path) || /[\u0000-\u001f\u007f-\u009f]/.test(path)) return null;   // same as toolbox_link.rs
  return path;
}

export async function probeToolbox(base, timeoutMs = PROBE_TIMEOUT_MS) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    await fetch(`${base}/status`, { mode: "no-cors", cache: "no-store", signal: ctrl.signal });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

export default function ToolBoxLive({ baseUrl, probe = probeToolbox, retryMs = RETRY_MS, openLink = openInBrowser }) {
  const base = toolboxBase(baseUrl);
  // "checking" (first probe), "up" (frame shown), "down" (message shown)
  const [state, setState] = useState("checking");
  const seq = useRef(0);
  const frame = useRef(null);

  const check = useCallback(async () => {
    const mine = ++seq.current;
    let ok = false;
    try {
      ok = await probe(base);
    } catch {
      ok = false;
    }
    if (mine === seq.current) setState(ok ? "up" : "down");
  }, [base, probe]);

  useEffect(() => {
    setState("checking");
    check();
    return () => {
      seq.current++; // ignore answers from a stale base
    };
  }, [check]);

  // Probe again every retryMs, whether the frame or the message is showing.
  useEffect(() => {
    if (state === "checking") return undefined;
    const timer = setInterval(check, retryMs);
    return () => clearInterval(timer);
  }, [state, check, retryMs]);

  // Links from the Live view, opened in the system browser.
  useEffect(() => {
    if (state !== "up") return undefined;
    const onMessage = (ev) => {
      const path = openRequest(ev, frame.current && frame.current.contentWindow, base);
      if (path) Promise.resolve(openLink(base, path)).catch(() => {});
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [state, base, openLink]);

  if (state === "up") {
    return (
      <iframe
        ref={frame}
        className="tb-live-frame"
        title="ToolBox Live view"
        src={`${base}/live`}
        sandbox={FRAME_SANDBOX}
      />
    );
  }

  if (state === "checking") {
    return (
      <div className="tb-live-msg" role="status">
        <p>Connecting to ToolBox at {base}…</p>
      </div>
    );
  }

  return (
    <div className="tb-live-msg" role="alert">
      <h2>ToolBox isn't running</h2>
      <p>
        Rigel couldn't reach ToolBox at <code>{base}</code>. Start it in a terminal with{" "}
        <code>toolbox serve</code>, then retry.
      </p>
      <p>Rigel tries again every {Math.round(retryMs / 1000)} seconds.</p>
      <button type="button" className="tb-live-retry" onClick={check}>
        Retry
      </button>
    </div>
  );
}
