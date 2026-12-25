/**
 * Fast routes checked before a sentence goes to the brain (typed or spoken).
 * Each route answers in the browser with no network call and no model, so it
 * answers at once even when the sidecar or the model is slow or down.
 *
 * A route returns {reply, commands, local}, or null when nothing matched.
 * Keep each pattern to a whole sentence: a route that catches a sentence it
 * was not meant for is worse than none.
 */
import { stopSpeaking } from "./voice.js";

// "Rigel, " or "hey Rigel, " in front. Speech-to-text may add a full stop.
const PREFIX = "(?:(?:hey|ok|okay)[,\\s]+)?(?:rigel[,\\s]+)?";
const END = "\\s*[.!?]*$";

const STOP = new RegExp(
  `^${PREFIX}(?:stop|stop it|stop talking|stop speaking|wait|wait wait|be quiet|that'?s enough)${END}`,
  "i"
);
const TIME = new RegExp(`^${PREFIX}(?:what(?:'s| is) the time|what time is it|what time)\\??${END}`, "i");
const DATE = new RegExp(
  `^${PREFIX}(?:what(?:'s| is) (?:today'?s |the )?date|what(?:'s| is) today|what day is (?:it|today))\\??${END}`,
  "i"
);

function normalize(text) {
  // Speech-to-text writes a pause as "..." or a comma: "What's the... date?"
  return String(text ?? "").replace(/\u2019/g, "'").replace(/[\s,.\u2026]+/g, " ").trim();
}

export function timeReply(now = new Date()) {
  const time = now.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `It's ${time}.`;
}

export function dateReply(now = new Date()) {
  const date = now.toLocaleDateString([], {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  return `It's ${date}.`;
}

const ROUTES = [
  {
    name: "stop",
    match: (t) => STOP.test(t),
    // Cuts the current reply. Empty reply, so nothing is spoken after the cut.
    run: async () => {
      await stopSpeaking().catch(() => {});
      return { reply: "", commands: [], local: "stop" };
    },
  },
  {
    name: "time",
    match: (t) => TIME.test(t),
    run: () => ({ reply: timeReply(), commands: [], local: "time" }),
  },
  {
    name: "date",
    match: (t) => DATE.test(t),
    run: () => ({ reply: dateReply(), commands: [], local: "date" }),
  },
];

/** The route for this sentence, run now, or null if the brain should answer. */
export async function runLocalRoute(text) {
  const t = normalize(text);
  if (!t) return null;
  const route = ROUTES.find((r) => r.match(t));
  return route ? route.run() : null;
}

export const ROUTE_NAMES = ROUTES.map((r) => r.name);
