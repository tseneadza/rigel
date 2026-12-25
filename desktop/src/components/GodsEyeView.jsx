/**
 * God's Eye View view (decision set 2026-12-22): globe window plus the
 * generic result card. Calls go straight to the God's Eye View bridge through
 * the sidecar; ToolBox is not involved.
 */
import { useEffect, useState } from "react";
import { callGodsEye, getGodsEyeHealth } from "../api.js";
import { openGlobeWindow } from "../godsEyeWindow.js";

// One sample query so the view can show a real result on the real path.
const SAMPLE = { tool: "get_earthquakes", args: { area: { place: "California" }, limit: 5 } };

export default function GodsEyeView() {
  const [health, setHealth] = useState(null);
  const [card, setCard] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    const check = () =>
      getGodsEyeHealth()
        .catch(() => ({ up: false, detail: "sidecar unreachable" }))
        .then((h) => live && setHealth(h));
    check();
    // Keep checking: one slow answer at startup must not disable the buttons for good.
    const timer = setInterval(check, 10000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);

  async function runSample() {
    setBusy(true);
    try {
      const res = await callGodsEye(SAMPLE.tool, SAMPLE.args);
      setCard(res.card);
    } catch (e) {
      setCard({ status: "error", title: SAMPLE.tool, headline: null, detail: String(e), source: "God's Eye View" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="view-area" aria-label="God's Eye View">
      <h2>God's Eye View</h2>
      <p className={health?.up ? "" : "gods-eye-offline"}>
        {health == null
          ? "Checking the globe…"
          : health.up
            ? `Globe is up (${health.url}).`
            : health.detail === "sidecar unreachable"
              ? "Rigel's sidecar isn't answering."
              : health.detail?.includes("timed out")
                ? "The globe is slow to answer. Checking again…"
                : `Globe offline. Restart: ${health.restart}`}
      </p>
      <div className="gods-eye-actions">
        <button type="button" onClick={() => openGlobeWindow()} disabled={!health?.up}>
          Open globe
        </button>
        <button type="button" onClick={runSample} disabled={busy || !health?.up}>
          Quakes, California (last 24 h)
        </button>
      </div>
      {card && (
        <article className={`gods-eye-card gods-eye-card--${card.status}`} aria-label="Result card">
          <h3>{card.title}</h3>
          {card.headline != null && <div className="gods-eye-headline">{card.headline}</div>}
          {card.detail && <div>{card.detail}</div>}
          {card.time && <div className="gods-eye-meta">{card.time}</div>}
          <div className="gods-eye-meta">
            {card.source} · {card.status}
          </div>
        </article>
      )}
    </section>
  );
}
