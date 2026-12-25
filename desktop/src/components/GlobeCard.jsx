/**
 * GlobeCard — the one generic card for a God's Eye View result, under Rigel's
 * reply and in the God's Eye View view. The globe itself opens in its own
 * window beside Rigel's.
 *
 * Card shape (sidecar gods_eye.to_card):
 *   {status: complete|truncated|offline|error, title, headline, detail, source,
 *    time, rows: [{label, note}], groups: ["DAL 12"], missing: ["DAL507"], image}
 */
function when(time) {
  const d = time ? new Date(time) : null;
  return d && !Number.isNaN(d.getTime()) ? d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : null;
}

export default function GlobeCard({ card }) {
  const { status, title, headline, detail, source, rows = [], groups = [], missing = [], image } = card;
  const time = when(card.time);
  return (
    <article className={`gods-eye-card gods-eye-card--${status}`} aria-label="Result card">
      <div className="gods-eye-top">
        <h3>{status === "offline" ? "Globe offline" : title}</h3>
        {headline != null && <span className="gods-eye-headline">{headline}</span>}
      </div>
      {groups.length > 0 && (
        <div className="gods-eye-groups">
          {groups.map((g) => (
            <span key={g} className="tool-chip">{g}</span>
          ))}
        </div>
      )}
      {image && <img src={image} alt={title} />}
      {rows.length > 0 ? (
        <ul className="gods-eye-rows">
          {rows.map((r, i) => (
            <li key={i}>
              <span>{r.label}</span>
              <span className="gods-eye-meta">{r.note}</span>
            </li>
          ))}
        </ul>
      ) : (
        detail && <div>{detail}</div>
      )}
      {missing.length > 0 && (
        <div className="gods-eye-missing">No longer in the live feed: {missing.join(", ")}</div>
      )}
      <div className="gods-eye-meta">
        {[source, time, status === "truncated" ? "partial list" : null].filter(Boolean).join(" · ")}
      </div>
    </article>
  );
}
