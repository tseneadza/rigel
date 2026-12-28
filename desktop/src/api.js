import { runLocalRoute } from "./voiceRoutes.js";
// Thin client for the Rigel sidecar. Base URL is overridable at build time
// via VITE_RIGEL_API so the packaged Tauri app and dev server can differ.
const BASE = import.meta.env.VITE_RIGEL_API || "http://localhost:5140";

async function req(path, opts) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) throw new Error(`${path} → ${res.status}`);
  return res.json();
}

export const getState = () => req("/api/rigel/state");
export const getLogs = (limit = 50) => req(`/api/rigel/logs?limit=${limit}`);
export const getHandlers = () => req("/api/rigel/handlers");
export const getRunningApps = () => req("/api/rigel/running-apps");
// Fast routes (stop, time, date) answer here, before the brain. Typed and
// spoken sentences both come through sendChat, so both get the same routes.
export const sendChat = async (text) => {
  const local = await runLocalRoute(text);
  if (local) return local;
  return req("/api/rigel/chat", { method: "POST", body: JSON.stringify({ text }) });
};
export const approveCommand = (id) =>
  req(`/api/rigel/commands/${id}/approve`, { method: "POST" });
export const rejectCommand = (id) =>
  req(`/api/rigel/commands/${id}/reject`, { method: "POST" });
export const getGodsEyeHealth = () => req("/api/rigel/gods-eye/health");
export const callGodsEye = (tool, args = {}) =>
  req("/api/rigel/gods-eye/call", { method: "POST", body: JSON.stringify({ tool, arguments: args }) });
export const getOrbConfig = () => req("/api/rigel/settings/orb-config");
export const saveOrbConfig = (config) =>
  req("/api/rigel/settings/orb-config", {
    method: "POST",
    body: JSON.stringify(config),
  });
export const getLlmConfig = () => req("/api/rigel/settings/llm-config");
export const saveLlmConfig = (config) =>
  req("/api/rigel/settings/llm-config", {
    method: "POST",
    body: JSON.stringify(config),
  });
export const getLlmOptions = (ollamaHost) =>
  req(
    `/api/rigel/settings/llm-options${
      ollamaHost ? `?ollama_host=${encodeURIComponent(ollamaHost)}` : ""
    }`
  );
export const getVoiceConfig = () => req("/api/rigel/settings/voice-config");
export const saveVoiceConfig = (config) =>
  req("/api/rigel/settings/voice-config", {
    method: "POST",
    body: JSON.stringify(config),
  });
export const getWhitelistConfig = () => req("/api/rigel/settings/whitelist-config");
export const saveWhitelistConfig = (config) =>
  req("/api/rigel/settings/whitelist-config", {
    method: "POST",
    body: JSON.stringify(config),
  });

// ── ToolBox (MCP gateway) ────────────────────────────────────────────────
export const getToolboxStatus = () => req("/api/rigel/toolbox/status");
export const getToolboxConfig = () => req("/api/rigel/settings/toolbox-config");
export const saveToolboxConfig = (config) =>
  req("/api/rigel/settings/toolbox-config", {
    method: "POST",
    body: JSON.stringify(config),
  });
/** Approvals ToolBox is waiting on: {approvals: pending, closed: recently closed, with why}. */
export const getToolboxApprovals = () => req("/api/rigel/toolbox/approvals");
/**
 * Answer by click. `grantMinutes` (5 | 10, approve only) = "allow the same
 * request for N minutes". Resolves with the approval: read `status`, `outcome`
 * (ok | too_late | conflict | ...) and `detail`; a ToolBox refusal is not an error.
 */
export const answerToolboxApproval = (id, decision, via = "click", grantMinutes = null) =>
  req(`/api/rigel/toolbox/approvals/${id}/answer`, {
    method: "POST",
    body: JSON.stringify({ decision, via, ...(grantMinutes ? { grant_minutes: grantMinutes } : {}) }),
  });
/** The card is up / being spoken: ToolBox gives a little more time, once. */
export const presentToolboxApproval = (id) =>
  req(`/api/rigel/toolbox/approvals/${id}/presented`, { method: "POST", body: "{}" });
/** Free-form answer (spoken or typed). Returns {decision: approve|decline|unclear|closed, follow_up?}. */
export const interpretToolboxApproval = (id, text, via = "voice") =>
  req(`/api/rigel/toolbox/approvals/${id}/interpret`, {
    method: "POST",
    body: JSON.stringify({ text, via }),
  });

// ── New Chat, history, and mute (P2) ───────────────────────────────────────
export const getMicWakeWord = () => req("/api/rigel/settings/mic-wake-word");
export const saveMicWakeWord = (enabled) =>
  req("/api/rigel/settings/mic-wake-word", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
export const listConversations = () => req("/api/rigel/conversations");
export const startNewConversation = () =>
  req("/api/rigel/conversations/new", { method: "POST" });
export const getConversationTurns = (id) =>
  req(`/api/rigel/conversations/${id}/turns`);
