import { useEffect, useRef, useState } from "react";
import RigelOrb from "./components/RigelOrb.jsx";
import ChatConsole from "./components/ChatConsole.jsx";
import SettingsPanel from "./components/SettingsPanel.jsx";
import BrainChip from "./components/BrainChip.jsx";
import ViewArea from "./components/ViewArea.jsx";
import { openGlobeWindow } from "./godsEyeWindow.js";
import { GLOBE_FRONT, ORB_CLICK, ORB_READY, focusRigel, globeOnTop, onOrb, sendToOrb } from "./globeOrb.js";
import RunningApps from "./components/RunningApps.jsx";
import ConversationControls from "./components/ConversationControls.jsx";
import HistoryPanel from "./components/HistoryPanel.jsx";
import { setWakeWordMuted } from "./voice.js";
import {
  getLogs,
  getOrbConfig,
  saveOrbConfig,
  getVoiceConfig,
  sendChat,
  getToolboxApprovals,
  getToolboxStatus,
  interpretToolboxApproval,
  presentToolboxApproval,
  getMicWakeWord,
  saveMicWakeWord,
  listConversations,
  startNewConversation,
} from "./api.js";
import {
  restoreRestingBounds,
  shrinkToCorner,
  beginWindowDrag,
  dragWindowTo,
  endWindowDrag,
} from "./nativeWindow.js";
import { installToggleHotkey } from "./hotkey.js";
import {
  onVoiceState,
  speak,
  setVoiceEnabled,
  onTranscript,
  onVoiceError,
  subscribeInEffect,
  looksLikeSpeech,
  errorText,
  listenOnce,
  cancelListenOnce,
  stopSpeaking,
} from "./voice.js";

// How often to check for ToolBox approvals while a reply is in flight, and
// how often to refresh the ToolBox badge otherwise.
const APPROVAL_POLL_MS = 600;
const CONFIRM_SPOKEN = "Touch the sensor to confirm.";
const TOOLBOX_STATUS_POLL_MS = 20000;
// How many times to listen again for a spoken answer after a listen ends
// with nothing usable (a cough, a click, silence), before "click to answer".
const MAX_RELISTENS = 2; // re-listens after the first listen: 3 empty listens in total
// Said once when a spoken request is still unanswered after this long. Quick
// answers take up to about 3 seconds and should not be talked over.
const WAIT_SPOKEN = "One moment.";
const WAIT_SPOKEN_AFTER_MS = 3500;

// Fallback only — used before orbConfig has loaded from the sidecar; the
// real minimized size comes from orbConfig.min_diameter_px (Settings → Orb).
const DEFAULT_MIN_DIAMETER_PX = 90;
const MINIMIZED_WINDOW_MARGIN_PX = 40;
// Rigel must be continuously busy for this long before the window shrinks.
// A voice round trip (transcribe → reply → start speaking) takes well under
// a second, and shrinking/restoring the OS window for that reads as the
// window vanishing and popping back. The shrink is for genuinely long work.
const WORKING_MINIMIZE_DELAY_MS = 2500;
// Main-view choices (PRD v6 FR-1). Non-chat views dock the orb at this size.
const VIEWS = [
  { id: "chat", label: "Agent Chat" },
  { id: "toolbox", label: "Toolbox" },
  { id: "presentation", label: "Presentation" },
  { id: "gods-eye", label: "God's Eye View" },
];
const DOCKED_DIAMETER_PX = 120;

export default function App() {
  const [turns, setTurns] = useState([]);
  const [pendingCommands, setPendingCommands] = useState([]);
  const [orbState, setOrbState] = useState("idle");
  const [online, setOnline] = useState(null); // null = unknown, true/false once probed
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [manualMinimize, setManualMinimize] = useState(false);
  const [activeView, setActiveView] = useState("chat");
  const [orbConfig, setOrbConfig] = useState({
    diameter_px: 620,
    min_diameter_px: DEFAULT_MIN_DIAMETER_PX,
    position_corner: "center",
    is_minimized: false,
  });
  const voiceConfigRef = useRef({ tts_voice: null, speak_typed_replies: false });
  // Typed and voice exchanges can be in flight at the same time (the console
  // stays mounted while minimized), so they must not share one busy flag —
  // a typed send finishing would otherwise un-guard the voice flow mid-way.
  const typedBusyRef = useRef(false);
  const voiceBusyRef = useRef(false);
  const saidWaitRef = useRef(false); // said "One moment", still waiting for the reply
  const isBusy = () => typedBusyRef.current || voiceBusyRef.current;

  // ToolBox: approvals a server is waiting on (only possible while a /chat
  // is in flight), whether Rigel is listening for a spoken answer, and the
  // header badge.
  const [chatsInFlight, setChatsInFlight] = useState(0);
  const [toolboxApprovals, setToolboxApprovals] = useState([]);
  const approvalsRef = useRef([]);
  // Why a card went away or didn't take an answer ("Too late...", "Answered
  // on the ToolBox dashboard."), shown briefly in place of the card.
  const [approvalNotice, setApprovalNotice] = useState(null);
  const noticeTimerRef = useRef(null);
  const announcedApprovalsRef = useRef(new Set());
  // Spoken-answer status shown on the approval card:
  //   null        not listening (voice off, or answered)
  //   "waiting"   listening requested; Rigel is still speaking the question
  //   "listening" the mic is actually recording an answer
  //   "click"     gave up listening after a few empty tries; click to answer
  // Live bugs (2026-11-22): the bars showed while Rigel was still talking,
  // and a stray sound used up the single listen while the card still said
  // "listening for your answer".
  const [approvalVoice, setApprovalVoice] = useState(null);
  const listenArmedRef = useRef(false);   // a listen-once is pending or recording for the current card
  const sawRecordingRef = useRef(false);  // that listen actually started recording
  const relistensRef = useRef(0);         // re-listens used for the current card
  const [toolboxStatus, setToolboxStatus] = useState(null);

  // The orb over the globe: whether it's showing, a short message on it, and
  // whether a listen was started by clicking it ("armed", then "recording").
  const [globeInFront, setGlobeInFront] = useState(false);
  const [orbNotice, setOrbNotice] = useState(null);
  const talkRef = useRef(null);

  // P2: mute (wake-word listening on/off), New Chat, and history.
  const [micOn, setMicOn] = useState(true);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);

  function refreshConversations() {
    listConversations()
      .then((data) => {
        setConversations(data.conversations);
        setActiveConvId(data.active_id);
      })
      .catch(() => {});
  }

  useEffect(() => {
    getMicWakeWord()
      .then((cfg) => {
        setMicOn(cfg.enabled);
        setWakeWordMuted(!cfg.enabled).catch(() => {});
      })
      .catch(() => {});
    refreshConversations();
  }, []);

  function handleToggleMic() {
    const next = !micOn;
    setMicOn(next);
    setWakeWordMuted(!next).catch(() => {});
    saveMicWakeWord(next).catch(() => {
      setMicOn(!next);
      setWakeWordMuted(next).catch(() => {});
    });
  }

  // New Chat clears only the transcript. Pending approvals stay in state (NFR-4).
  function handleNewChat() {
    startNewConversation()
      .then(() => {
        setTurns([]);
        refreshConversations();
      })
      .catch(() => {});
  }

  function handleToggleHistory() {
    if (!historyOpen) refreshConversations();
    setHistoryOpen((open) => !open);
  }

  // Rehydrate the transcript and orb config on launch.
  useEffect(() => {
    Promise.all([getLogs(50), getOrbConfig()])
      .then(([logsData, configData]) => {
        setTurns(logsData.turns.map((t) => ({ role: t.role, text: t.text, tool_steps: t.tool_steps })));
        setOrbConfig(configData);
        setOnline(true);
      })
      .catch(() => setOnline(false));
    getVoiceConfig()
      .then((config) => {
        voiceConfigRef.current = config;
        if (config.enabled) {
          setVoiceEnabled(true).catch((err) => {
            console.error("Voice not started (set it up in Settings → Voice):", errorText(err));
          });
        }
      })
      .catch(() => {});
  }, []);

  // Reflect the native voice pipeline's state (idle/recording/thinking/
  // speaking) onto the orb. Only "idle" is suppressed while a chat request
  // is in flight, so a stray TTS-finished event can't clobber "thinking".
  useEffect(
    () =>
      subscribeInEffect(onVoiceState, (payload) => {
        trackApprovalListening(payload.state);
        trackClickToTalk(payload.state);
        if (payload.state === "idle" && isBusy()) return;
        // Still working while saying "One moment": showing "speaking" would
        // pop the shrunken window back open for a second.
        if (payload.state === "speaking" && saidWaitRef.current && approvalsRef.current.length === 0) return;
        setOrbState(payload.state);
      }),
    []
  );

  // A wake-word-triggered command, transcribed natively — feed it through
  // the same chat pipeline typed input uses, then always speak the reply
  // (unlike typed messages, where that's opt-in via Settings).
  useEffect(
    () =>
      subscribeInEffect(onTranscript, async ({ text, listen_once }) => {
        const clickedToTalk = talkRef.current !== null;
        talkRef.current = null;
        if (!looksLikeSpeech(text)) {
          console.warn("Dropped non-speech transcript:", text);
          setOrbState("idle");
          if (listen_once) listenAgainOrGiveUp();
          return;
        }
        // A ToolBox server is waiting on an answer: this utterance is the
        // answer, not a new request (with or without the wake word).
        if (approvalsRef.current.length > 0) {
          stopListeningForAnswer();
          // A card already waiting on Touch ID can't take another answer.
          const waiting = approvalsRef.current.find((a) => a.status !== "confirming");
          if (waiting) await answerApprovalByVoice(waiting, text);
          else setOrbState("idle");
          return;
        }
        // Unless Tony clicked the orb, a listen-once recording is only ever
        // an answer to a card. With no card waiting it's stray audio (live
        // bug, 2026-11-22: Rigel's own spoken reply came back in as a
        // message), never a new request.
        if (listen_once && !clickedToTalk) {
          console.info("Dropped listen-once transcript with no approval waiting:", text);
          setOrbState("idle");
          return;
        }
        voiceBusyRef.current = true;
        setOrbState("thinking");
        setChatsInFlight((n) => n + 1);
        // A slow reply is otherwise silence. Never over an approval question.
        const waiting = setTimeout(() => {
          if (approvalsRef.current.length > 0) return;
          saidWaitRef.current = true;
          speak(WAIT_SPOKEN, voiceConfigRef.current.tts_voice).catch(() => {});
        }, WAIT_SPOKEN_AFTER_MS);
        try {
          const res = await sendChat(text);
          clearTimeout(waiting);
          handleExchange(text, res, "voice");
        } catch (err) {
          clearTimeout(waiting);
          handleExchange(text, { reply: `⚠ Rigel is offline (${err.message}).`, commands: [] }, "voice");
        } finally {
          saidWaitRef.current = false;
          voiceBusyRef.current = false;
          setChatsInFlight((n) => n - 1);
        }
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  useEffect(
    () =>
      subscribeInEffect(onVoiceError, ({ message }) => {
        console.error("Voice pipeline error:", message);
        if (!isBusy()) setOrbState("idle");
      }),
    []
  );

  // Cmd+Shift+R toggles expansion/minimization by hand, on top of the
  // automatic minimize-while-working below.
  useEffect(() => {
    return installToggleHotkey(() => setManualMinimize((m) => !m));
  }, []);

  // ── the orb over the globe ──────────────────────────────────────────
  // A click listens without the wake phrase. While Rigel is talking it cuts
  // the reply short first; while already listening it stops.
  const orbStateRef = useRef(orbState);
  orbStateRef.current = orbState;
  async function handleOrbClick() {
    const state = orbStateRef.current;
    if (state === "thinking" || isBusy()) return;
    if (state === "recording") {
      talkRef.current = null;
      await cancelListenOnce().catch(() => {});
      return;
    }
    try {
      if (state === "speaking") await stopSpeaking();
      if (approvalsRef.current.length > 0) return await armListen();
      talkRef.current = "armed";
      await listenOnce();
    } catch {
      talkRef.current = null;
      setOrbNotice("Voice is off");
    }
  }

  // Silence, or a cancelled recording, ends in "idle" with no transcript.
  function trackClickToTalk(state) {
    if (talkRef.current === "armed" && state === "recording") talkRef.current = "recording";
    else if (talkRef.current === "recording" && state === "idle") talkRef.current = null;
  }

  useEffect(() => subscribeInEffect((cb) => onOrb(ORB_CLICK, cb), handleOrbClick), []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => subscribeInEffect((cb) => onOrb(GLOBE_FRONT, cb), setGlobeInFront), []);
  useEffect(() => {
    if (!orbNotice) return;
    const timer = setTimeout(() => setOrbNotice(null), 4000);
    return () => clearTimeout(timer);
  }, [orbNotice]);

  // ── ToolBox approvals ───────────────────────────────────────────────
  // Poll while a reply is in flight; that's the only time a ToolBox server
  // can be waiting on an answer (the sidecar holds the /chat open).
  useEffect(() => {
    if (chatsInFlight <= 0) {
      if (approvalsRef.current.length > 0) cancelListenOnce().catch(() => {});
      approvalsRef.current = [];
      setToolboxApprovals([]);
      stopListeningForAnswer();
      return;
    }
    let stopped = false;
    const tick = () =>
      getToolboxApprovals()
        .then(({ approvals, closed = [] }) => {
          if (stopped) return;
          const hadApprovals = approvalsRef.current.length > 0;
          const gone = approvalsRef.current.filter((o) => !approvals.some((n) => n.id === o.id));
          for (const o of gone) {
            const why = closed.find((c) => c.id === o.id)?.detail;
            if (why) showApprovalNotice(why);
            // A yes that was waiting on Touch ID: say how it ended.
            if (why && o.status === "confirming" && voiceConfigRef.current.enabled) {
              speak(why, voiceConfigRef.current.tts_voice).catch(() => {});
            }
          }
          approvalsRef.current = approvals;
          setToolboxApprovals(approvals);
          if (approvals.length === 0) {
            stopListeningForAnswer();
            // The card went away (answered elsewhere, or the server stopped
            // waiting): stop listening for an answer to it.
            if (hadApprovals) cancelListenOnce().catch(() => {});
          }
          for (const a of approvals) {
            if (announcedApprovalsRef.current.has(a.id)) continue;
            announcedApprovalsRef.current.add(a.id);
            announceApproval(a);
          }
        })
        .catch(() => {});
    tick();
    const timer = setInterval(tick, APPROVAL_POLL_MS);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chatsInFlight > 0]);

  // Say what needs approving, then listen once without the wake word.
  // Only when voice is on; otherwise the card alone asks.
  async function askOutLoud(sentence) {
    if (!voiceConfigRef.current.enabled) return;
    try {
      await speak(sentence, voiceConfigRef.current.tts_voice);
      await armListen();
    } catch (err) {
      console.error("Couldn't ask for approval out loud:", err);
      stopListeningForAnswer("click");
    }
  }

  // Request one listen (the native side starts recording only once Rigel
  // has finished speaking). The bars wait for the real "recording" state.
  async function armListen() {
    sawRecordingRef.current = false;
    listenArmedRef.current = true;
    setApprovalVoice("waiting");
    await listenOnce();
  }

  function stopListeningForAnswer(next = null) {
    listenArmedRef.current = false;
    sawRecordingRef.current = false;
    setApprovalVoice(next);
  }

  // A listen ended with nothing usable while the card is still waiting:
  // listen again, a few times, then say so instead of pretending to listen.
  function listenAgainOrGiveUp() {
    if (!listenArmedRef.current || !approvalsRef.current.some((a) => a.status !== "confirming")) return;
    if (relistensRef.current >= MAX_RELISTENS) {
      stopListeningForAnswer("click");
      return;
    }
    relistensRef.current += 1;
    armListen().catch(() => stopListeningForAnswer("click"));
  }

  // Follow the native voice state for the listen we asked for.
  function trackApprovalListening(state) {
    if (!listenArmedRef.current || approvalsRef.current.length === 0) return;
    if (state === "recording") {
      sawRecordingRef.current = true;
      setApprovalVoice("listening");
    } else if (state === "thinking" && sawRecordingRef.current) {
      setApprovalVoice("waiting"); // transcribing what it heard
    } else if (state === "idle" && sawRecordingRef.current) {
      // Ended with nothing usable: gave up waiting, empty transcript.
      sawRecordingRef.current = false;
      listenAgainOrGiveUp();
    }
  }

  function showApprovalNotice(text) {
    setApprovalNotice(text);
    clearTimeout(noticeTimerRef.current);
    noticeTimerRef.current = setTimeout(() => setApprovalNotice(null), 8000);
  }

  function announceApproval(a) {
    relistensRef.current = 0;
    // The card is up now: ToolBox gives a little more time (once).
    presentToolboxApproval(a.id).catch(() => {});
    askOutLoud(a.spoken);
  }

  async function answerApprovalByVoice(approval, text) {
    setOrbState("thinking");
    try {
      const r = await interpretToolboxApproval(approval.id, text, "voice");
      if (r.decision === "unclear" && r.follow_up) {
        await askOutLoud(r.follow_up);
      } else if (r.decision === "closed") {
        if (r.approval?.detail) showApprovalNotice(r.approval.detail);
      } else if (r.decision === "confirming") {
        // The yes was taken, but it isn't final: Touch ID is up on the Mac.
        keepConfirming(r.approval);
        await speak(r.follow_up || CONFIRM_SPOKEN, voiceConfigRef.current.tts_voice).catch(() => {});
      } else if (r.decision === "approve" || r.decision === "decline") {
        const left = approvalsRef.current.filter((a) => a.id !== approval.id);
        approvalsRef.current = left;
        setToolboxApprovals(left);
      }
    } catch (err) {
      console.error("Couldn't send the spoken answer:", err);
    }
  }

  // An approve was taken (202): the card stays, showing "Waiting for Touch ID…"
  // with its buttons off, until the poll sees ToolBox's final result.
  function keepConfirming(updated) {
    const next = approvalsRef.current.map((a) => (a.id === updated.id ? { ...a, ...updated } : a));
    approvalsRef.current = next;
    setToolboxApprovals(next);
  }

  function handleApprovalAnswered(updated) {
    if (updated.status === "confirming") {
      keepConfirming(updated);
      stopListeningForAnswer();
      cancelListenOnce().catch(() => {});
      if (voiceConfigRef.current.enabled) speak(CONFIRM_SPOKEN, voiceConfigRef.current.tts_voice).catch(() => {});
      return;
    }
    if (updated.outcome && updated.outcome !== "ok" && updated.detail) showApprovalNotice(updated.detail);
    const left = approvalsRef.current.filter((a) => a.id !== updated.id);
    approvalsRef.current = left;
    setToolboxApprovals(left);
    stopListeningForAnswer();
    // Answered by click: stop the spoken-answer recording, or it keeps
    // running and picks up Rigel's own reply (live bug, 2026-11-22).
    cancelListenOnce().catch(() => {});
  }

  // Header badge: is ToolBox reachable?
  useEffect(() => {
    let stopped = false;
    const tick = () =>
      getToolboxStatus()
        .then((st) => !stopped && setToolboxStatus(st))
        .catch(() => !stopped && setToolboxStatus(null));
    tick();
    const timer = setInterval(tick, TOOLBOX_STATUS_POLL_MS);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, []);

  function handleExchange(userMsg, res, source = "typed") {
    // "Stop" has no reply to show or speak, so nothing else would take the
    // orb off "thinking".
    if (res.local === "stop") {
      setTurns((prev) => [...prev, { role: "user", text: userMsg }]);
      setOrbState("idle");
      return;
    }
    setTurns((prev) => [
      ...prev,
      { role: "user", text: userMsg },
      {
        role: "rigel",
        text: res.reply,
        tool_steps: res.tool_steps,
        toolbox_offline: res.toolbox?.state === "offline",
        cards: res.cards,
      },
    ]);
    if (!res.local) setOnline(true); // a local answer says nothing about the sidecar
    if (res.toolbox?.state === "offline") {
      setToolboxStatus((st) => ({ ...(st || {}), state: "offline" }));
    }
    const pending = (res.commands || []).filter((c) => c.status === "pending");
    if (pending.length > 0) {
      setPendingCommands((prev) => [...prev, ...pending]);
    }
    // "open God's Eye View" from the brain or voice: open the globe window here.
    const globe = (res.commands || []).find((c) => c.action === "open_globe" && c.status === "done");
    if (globe) {
      openGlobeWindow(globe.args?.url, globe.args?.view).catch((err) => {
        console.error("Couldn't open the globe window:", err);
        setTurns((prev) => [...prev, { role: "rigel", text: `⚠ The globe window didn't open: ${err?.message || err}` }]);
      });
    }
    const shouldSpeak = source === "voice" || voiceConfigRef.current.speak_typed_replies;
    if (shouldSpeak) {
      speak(res.reply, voiceConfigRef.current.tts_voice).catch(() => setOrbState("idle"));
    }
  }

  // A pending command was approved/denied — drop it from the queue and note
  // the outcome in the transcript, same as any other Rigel turn.
  function handleCommandResolved(updated) {
    setPendingCommands((prev) => prev.filter((c) => c.id !== updated.id));
    const icon = updated.status === "ok" ? "✅" : updated.status === "rejected" ? "🚫" : "⚠";
    setTurns((prev) => [...prev, { role: "rigel", text: `${icon} ${updated.detail}` }]);
  }

  function handleOrbConfigChange(newConfig) {
    setOrbConfig(newConfig);
    saveOrbConfig(newConfig).catch((err) => {
      console.error("Failed to save orb config:", err);
    });
  }

  function handleOrbDrag(xPct, yPct) {
    handleOrbConfigChange({
      ...orbConfig,
      position_corner: "custom",
      x_pct: xPct,
      y_pct: yPct,
    });
  }

  // Dragging only happens while minimized (see RigelOrb) — it moves the real
  // OS window live, the same way dragging a titlebar would, rather than a
  // CSS position inside a window that never moves. On release, the final
  // spot is persisted the normal way so it's restored on the next minimize.
  function handleMinimizedDrag(phase, screenX, screenY) {
    if (phase === "start") {
      beginWindowDrag(screenX, screenY);
    } else if (phase === "move") {
      dragWindowTo(screenX, screenY);
    } else if (phase === "end") {
      dragWindowTo(screenX, screenY);
      endWindowDrag().then((pos) => {
        if (pos) handleOrbDrag(pos.xPct, pos.yPct);
      });
    }
  }

  const activity = { recording: "Listening…", thinking: "Working…", speaking: "Speaking…" }[orbState];
  const caption = online === false ? "Offline — start the sidecar." : activity ?? "Standing by.";

  // The orb over the globe shows words only when there is something to say.
  const globeCaption = orbNotice ?? activity ?? (online === false ? "Offline" : "");
  const globeShownRef = useRef(null);
  globeShownRef.current = [orbState, globeCaption];
  useEffect(() => {
    sendToOrb(orbState, globeCaption).catch(() => {});
  }, [orbState, globeCaption]);
  useEffect(
    () => subscribeInEffect((cb) => onOrb(ORB_READY, cb), () => sendToOrb(...globeShownRef.current).catch(() => {})),
    []
  );

  // Minimized to just the orb — no header, no console — either because
  // Rigel is working (automatic) or because the hotkey toggled it by hand.
  // Purely a visual override, never persisted, so the user's chosen resting
  // size/position comes right back once it expands again. "recording" is
  // deliberately not included: shrinking the orb into a corner the instant
  // the wake word lands hides the very "I heard you" cue the user is
  // looking at while they speak.
  const isWorking = orbState === "thinking";
  const [autoMinimized, setAutoMinimized] = useState(false);
  useEffect(() => {
    if (!isWorking) {
      setAutoMinimized(false);
      return;
    }
    const timer = setTimeout(() => setAutoMinimized(true), WORKING_MINIMIZE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [isWorking]);
  // A ToolBox approval needs the console (its card and buttons), so Rigel
  // expands while one is waiting, even mid-reply or after ⌘⇧R.
  const awaitingApproval = toolboxApprovals.length > 0;
  // The card is in Rigel's own window, which the globe covers.
  const needsAnswer = toolboxApprovals.length + pendingCommands.length;
  const cameForwardRef = useRef(false);
  useEffect(() => {
    if (!needsAnswer && cameForwardRef.current) {
      cameForwardRef.current = false;
      globeOnTop(true).catch(() => {});
    }
    if (!needsAnswer || !globeInFront) return;
    cameForwardRef.current = true;
    setManualMinimize(false);
    focusRigel().catch(() => {});
    // Only when something new needs an answer, not each time the globe comes forward.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [needsAnswer]);
  useEffect(() => {
    document.body.dataset.orbOnGlobe = globeInFront ? "true" : "false";
  }, [globeInFront]);
  const minimized = (autoMinimized || manualMinimize) && !awaitingApproval;
  // Settings → Orb's size slider now covers the expanded/resting ("maximum")
  // size; its minimized ("minimum") size is separate, defaulting to the
  // constant this used to be hardcoded to. The position picker (and dragging)
  // governs only where the orb parks while minimized, so it's forced to
  // "center" at rest — that's a CSS position within the (large) resting
  // window, unrelated to the minimized window's real screen placement below.
  const minDiameterPx = orbConfig.min_diameter_px ?? DEFAULT_MIN_DIAMETER_PX;
  const minimizedWindowPx = minDiameterPx + MINIMIZED_WINDOW_MARGIN_PX;
  const displayDiameter = minimized ? minDiameterPx : orbConfig.diameter_px;
  const displayCorner = minimized ? "center" : orbConfig.position_corner;
  const displayXPct = minimized ? null : orbConfig.x_pct;
  const displayYPct = minimized ? null : orbConfig.y_pct;
  // Non-chat views dock the orb in the bottom-right corner inside the normal-size
  // window; no OS-window shrink (PRD v6 FR-9). Minimizing still shrinks the window.
  const docked = activeView !== "chat" && !minimized;
  const orbDiameter = docked ? DOCKED_DIAMETER_PX : displayDiameter;
  const orbCorner = docked ? "docked" : displayCorner;
  const orbX = docked ? null : displayXPct;
  const orbY = docked ? null : displayYPct;

  // Shrink the real OS window (not just the CSS orb) down to a small
  // borderless square while minimized, and restore it once expanded again.
  // The square itself is placed at orbConfig's chosen corner/custom position
  // so the minimized orb actually lands where Settings → Orb says it should.
  useEffect(() => {
    // Drives `body[data-minimized]` — the CSS drops the opaque starfield so
    // the (transparent-capable) window shows only the orb while shrunk.
    document.body.dataset.minimized = minimized ? "true" : "false";
    if (minimized) {
      shrinkToCorner({
        widthPx: minimizedWindowPx,
        heightPx: minimizedWindowPx,
        corner: orbConfig.position_corner,
        xPct: orbConfig.x_pct,
        yPct: orbConfig.y_pct,
      });
    } else {
      restoreRestingBounds();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [minimized]);

  return (
    <div className="app-shell">
      {!minimized && (
        <header className="brandline" data-tauri-drag-region>
          <span className="brand">RIGEL</span>
          <span className="brand-sub">Really Intelligent Graphical Execution Layer</span>
          <select className="view-select" aria-label="Main view" value={activeView} onChange={(e) => setActiveView(e.target.value)}>
            {VIEWS.map((v) => (
              <option key={v.id} value={v.id}>{v.label}</option>
            ))}
          </select>
          <RunningApps />
          {toolboxStatus && toolboxStatus.state !== "disabled" && (
            <span
              className={`tb-badge ${toolboxStatus.state === "connected" ? "" : "tb-badge--off"}`}
              title={toolboxStatus.url || ""}
            >
              <span className="tb-badge-dot" />
              {toolboxStatus.state === "connected"
                ? `ToolBox · ${toolboxStatus.servers} servers`
                : "ToolBox offline"}
            </span>
          )}
          <ConversationControls
            micOn={micOn}
            onToggleMic={handleToggleMic}
            onNewChat={handleNewChat}
            historyOpen={historyOpen}
            onToggleHistory={handleToggleHistory}
          />
          <button
            className="settings-btn"
            onClick={() => setSettingsOpen(true)}
            aria-label="Open settings"
            title="Settings"
          >
            ⚙
          </button>
        </header>
      )}

      <main className="stage">
        <RigelOrb
          state={orbState}
          caption={caption}
          diameterPx={orbDiameter}
          positionCorner={orbCorner}
          positionXPct={orbX}
          positionYPct={orbY}
          isMinimized={minimized || orbConfig.is_minimized}
          onDrag={handleOrbDrag}
          onMinimizedDrag={handleMinimizedDrag}
        />
        {activeView !== "chat" && (
          <ViewArea
            view={activeView}
            // The Live view has its own 2D/3D toggle; Rigel only passes where ToolBox is.
            toolbox={{ url: toolboxStatus?.url }}
          />
        )}
        {!minimized && <BrainChip />}
        {!minimized && historyOpen && (
          <HistoryPanel
            conversations={conversations}
            activeId={activeConvId}
            onClose={() => setHistoryOpen(false)}
          />
        )}
      </main>

      {/* Kept mounted (just hidden) while minimized so an in-flight send isn't torn down mid-request. */}
      {/* Non-chat views show only their own content (Toolbox replaces the chat, mockup v2).
          Kept mounted (just hidden) so an in-flight send isn't torn down. */}
      <footer
        className="dock"
        style={minimized || activeView !== "chat" ? { display: "none" } : undefined}
      >
        <ChatConsole
          turns={turns}
          onExchange={handleExchange}
          onBusy={(b) => {
            typedBusyRef.current = b;
            setChatsInFlight((n) => n + (b ? 1 : -1));
            // Don't yank the orb back to idle if a voice exchange or TTS
            // is still under way.
            if (b) setOrbState("thinking");
            else if (!voiceBusyRef.current) setOrbState("idle");
          }}
          hidden={minimized}
          pendingCommands={pendingCommands}
          onCommandResolved={handleCommandResolved}
          toolboxApprovals={toolboxApprovals}
          approvalVoice={approvalVoice}
          onApprovalAnswered={handleApprovalAnswered}
          approvalNotice={approvalNotice}
        />
      </footer>

      <SettingsPanel
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        orbConfig={orbConfig}
        onOrbConfigChange={handleOrbConfigChange}
      />
    </div>
  );
}
