/**
 * ToolBoxApproval — the card for a ToolBox server that's asking permission.
 * ToolBox brokers the approval and pushes it to Rigel's sidecar over its
 * approval channel; the card shows the exact text ToolBox sent.
 *
 * Answered by clicking (Approve, Allow 5 / 10 min, Decline), or by voice
 * (App.jsx speaks `spoken`, listens once without the wake word, listens again
 * a few times if it heard nothing usable, and routes the transcript to
 * /interpret). ToolBox owns the time limit and the card counts it down; a late
 * or already-answered answer comes back as an outcome and is shown as a notice
 * (App.jsx keeps it up a few seconds after the card goes away).
 */
import { useEffect, useState } from "react";
import { answerToolboxApproval } from "../api.js";

function secondsLeft(deadline, now) {
  return deadline ? Math.max(0, Math.ceil(deadline - now / 1000)) : null;
}

function details(message) {
  // First line is "osa-system wants to run: fs.delete  [irreversible]";
  // the rest are "  key: value" argument lines, then a "Why…" line.
  const lines = (message || "").split("\n").map((l) => l.trim()).filter(Boolean);
  const head = lines[0] || "";
  const risk = (head.match(/\[([\w-]+)\]/) || [])[1];
  const args = lines.slice(1).filter((l) => !/^why approval|^details:/i.test(l)).slice(0, 4);
  return { head: head.replace(/\s*\[[\w-]+\]\s*/, ""), risk, args };
}

export default function ToolBoxApproval({ approvals, voiceStatus, onAnswered, notice }) {
  const [now, setNow] = useState(Date.now());
  const [problems, setProblems] = useState({}); // id -> why the last click didn't stick
  const counting = (approvals || []).some((a) => a.deadline);
  useEffect(() => {
    if (!counting) return undefined;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [counting]);

  if ((!approvals || approvals.length === 0) && !notice) return null;

  async function answer(a, decision, grantMinutes = null) {
    try {
      const updated = await answerToolboxApproval(a.id, decision, "click", grantMinutes);
      if (updated.status === "pending") {
        // ToolBox couldn't take it (changed request, refused, unreachable): keep the card.
        setProblems((p) => ({ ...p, [a.id]: updated.detail || "That answer didn't go through." }));
        return;
      }
      onAnswered?.(updated);
    } catch (err) {
      setProblems((p) => ({ ...p, [a.id]: err.message }));
    }
  }

  return (
    <div className="tb-approvals">
      {notice && (
        <div className="tb-card" role="status">
          <div className="tb-card-q">{notice}</div>
        </div>
      )}
      {(approvals || []).map((a) => {
        const confirming = a.status === "confirming";
        const left = confirming ? null : secondsLeft(a.deadline, now);
        const d = details(a.message);
        const target = a.target || a.tool;                       // ambiguous: "server (one of N concurrent calls)", never an empty tool
        const canGrant = a.grantable && !a.ambiguous && !!a.tool;   // no grant for "one of N concurrent calls"
        return (
          <div key={a.id} className="tb-card" role="alertdialog" aria-label={`Approval needed: ${target}`}>
            <div className="tb-card-hd">
              <span>⚠ Approval needed · {a.ambiguous ? target : a.server}</span>
              {!a.remote && d.risk && <span className="tb-risk">{d.risk}</span>}
            </div>
            {a.remote ? (
              // ToolBox's exact text, as text (never HTML), nothing trimmed.
              <pre className="tb-arg" style={{ whiteSpace: "pre-wrap" }}>{a.message}</pre>
            ) : (
              <>
                <div className="tb-card-q">{d.head}</div>
                {d.args.map((line, i) => (
                  <code key={i} className="tb-arg">{line}</code>
                ))}
              </>
            )}
            <div className="tb-card-said">Rigel said: “{a.spoken}”</div>
            {confirming && (
              // An approve was taken; ToolBox is showing Touch ID on the Mac. Not final yet.
              <div className="tb-confirming" role="status">
                <span className="tb-spinner" aria-hidden="true" />
                {a.detail || "Waiting for Touch ID…"}
              </div>
            )}
            <div className="tb-btns">
              <button type="button" className="tb-yes" disabled={confirming} onClick={() => answer(a, "approve")}>
                Approve
              </button>
              {canGrant && (
                <>
                  <button type="button" className="tb-yes" disabled={confirming} onClick={() => answer(a, "approve", 5)}>
                    Allow 5 min
                  </button>
                  <button type="button" className="tb-yes" disabled={confirming} onClick={() => answer(a, "approve", 10)}>
                    Allow 10 min
                  </button>
                </>
              )}
              <button type="button" className="tb-no" disabled={confirming} onClick={() => answer(a, "decline")}>
                Decline
              </button>
              {left !== null && <span className="tb-voice">{left}s left</span>}
              {!confirming && voiceStatus === "listening" && (
                <span className="tb-voice">
                  <span className="tb-bars"><i /><i /><i /><i /></span>
                  listening for your answer
                </span>
              )}
              {!confirming && voiceStatus === "click" && (
                <span className="tb-voice">didn't catch an answer; click to answer</span>
              )}
            </div>
            {problems[a.id] && <div className="tb-card-said" role="alert">{problems[a.id]}</div>}
          </div>
        );
      })}
    </div>
  );
}
