# Feature: Voice I/O (wake word → speech-to-text → spoken reply)

## Overview
Rigel can be spoken to. Say the wake word you trained ("Rigel" by default,
but it's whatever you recorded), then your command; Rigel transcribes it,
runs it through the same brain typed messages use, and speaks the reply
aloud. Everything runs on-device: wake-word matching against your own
recordings, whisper.cpp for transcription, and macOS's built-in `say` for
speech. No accounts, no network calls, no audio leaves the machine.

## Status
- [ ] Planned
- [ ] In Development
- [x] Alpha/Beta — verified live end-to-end on 2026-09-17 with real
      speech ("Rigel … open Safari", "Who am I?"); not yet tested at
      whisper/raised volume or with TV/music in the room.
- [ ] Production

## User-Facing Description
- **Set-up once** (Settings ⚙ → Voice): record your wake phrase three
  times, download the ~148 MB speech model, tick **Listen for the wake
  word**. See [`docs/setup/voice.md`](../setup/voice.md).
- **Talk:** say the wake word, pause half a beat, say the command. The orb
  turns **orange** ("Listening…") while it records, then "Working…" while
  it transcribes and thinks, then **"Speaking…"** while the reply plays.
- **Rigel is deaf while it talks.** Wake-word detection is muted for the
  duration of a spoken reply plus 0.7 s, so it can't hear itself.
  The one exception is the [stop word](#stop-word), if you recorded one.
- **Typed replies stay silent** unless you tick *Also speak replies to
  typed messages*. Voice-initiated replies are always spoken.
- **Voice picker:** any installed macOS voice (`say -v ?`). The default,
  **Samantha**, is pinned at the top. Voices are grouped ♀ Female / ♂ Male ×
  Lifelike / Artificial (novelty voices like Zarvox last), with filters, search,
  an *All languages* toggle (English only by default), accent tags
  (US/GB/AU/IE/IN/ZA) and a ▶ preview on every row. Gender and
  lifelike/artificial come from tables in `src/voice/tts.rs` (macOS doesn't
  report gender for the Eloquence/MacinTalk voices); downloaded *Enhanced* or
  *Premium* voices count as Lifelike. Mockup:
  [`docs/mockups/voice-picker-v1.html`](../mockups/voice-picker-v1.html).
- **No saved voice = Samantha**, not the macOS system voice, so every reply
  sounds the same whatever System Settings says.
- **Warm voice treatment.** When ffmpeg is installed (Homebrew, at
  `/opt/homebrew/bin` or `/usr/local/bin`), every reply is rendered by `say`
  at 178 wpm, passed through `WARM_FILTER` in `src/voice/tts.rs` (softens
  the tinny 3.5/7 kHz bands, adds body at 200 Hz, a faint room, gentle
  compression), then played with `afplay`. Chosen by ear from
  [`docs/mockups/voice/h2-warm.wav`](../mockups/voice/h2-warm.wav). Without
  ffmpeg, or if rendering fails, Rigel falls back to plain `say`. It adds
  a short render delay before speech starts. Applies to every voice, not
  just Samantha; there's no Settings toggle yet.

## Technical Implementation

### Architecture
All audio work lives in the native Rust process (`desktop/src-tauri/src/voice/`).
The Python sidecar only ever sees final text, exactly as it does for typed
input — `brain.py` and the chat endpoint were not touched.

```
mic (cpal, native rate) ──► rustpotter (wake-word DTW match, own VAD gate)
                                   │ hit
                                   ▼
                     record until 1.2 s of silence (adaptive RMS VAD)
                     ├─ nothing above the speech threshold? drop it, back to idle
                     ▼
                     whisper.cpp (ggml-base.en) ──► reject "[BLANK_AUDIO]"-style output
                                   │ text
                                   ▼  Tauri event  voice://transcript
                     App.jsx ──► sendChat(text) ──► sidecar /api/rigel/chat (unchanged)
                                   │ reply
                                   ▼  Tauri command voice_speak
                     say -o → ffmpeg WARM_FILTER → afplay  (plain say if no ffmpeg)
                                   ──► speech gate mutes the listener until done + 0.7 s
```

### Key Components
- **Native (Rust):** `voice/listener.rs` (always-on thread: wake word →
  record → transcribe state machine), `voice/enroll.rs` (records and
  silence-trims the wake-word samples, builds `~/.rigel/wakeword.rpw`),
  `voice/stt.rs` (whisper model download + transcription + non-speech
  filter), `voice/tts.rs` (`say` + ffmpeg warm-filter wrapper, emits `speaking`/`idle`),
  `voice/capture.rs` (one-shot recording for enrollment), `voice/mod.rs`
  (enable/disable commands + the TTS↔listener speech gate).
- **Frontend:** `desktop/src/voice.js` (typed wrappers for every voice
  command/event, `subscribeInEffect`, `looksLikeSpeech`), `App.jsx`
  (transcript → chat → speak, orb state), `SettingsPanel.jsx` (Voice tab).
- **Sidecar:** `VoiceConfig` model + `GET/POST /api/rigel/settings/voice-config`
  — see [`docs/api/voice-settings-endpoints.md`](../api/voice-settings-endpoints.md).
- **Storage:** `voice_config` in the `settings` table; on disk
  `~/.rigel/wakeword.rpw` (wake-word reference), `~/.rigel/models/ggml-base.en.bin`
  (speech model), `~/.rigel/debug/*.wav` (last enrollment + last 12
  captured utterances, for diagnosis).
- **Permissions:** `NSMicrophoneUsageDescription` in
  `desktop/src-tauri/Info.plist`; `core:event:default` in
  `capabilities/default.json` (required for JS `listen()` — without it
  events silently never arrive).

### Data Flow
1. Listener thread feeds the mic into rustpotter in exact
   `get_samples_per_frame()` chunks (it silently ignores any other size).
2. On a hit it emits `voice://state {recording}` and records until 1.2 s
   of quiet after speech was heard (or 12 s hard cap). If speech never
   crossed the threshold within 2.5 s, the recording is discarded.
3. Audio is downmixed/resampled to 16 kHz mono and transcribed on a
   worker thread; `[BLANK_AUDIO]`, `(silence)` and similar are rejected.
4. `voice://transcript {text}` → `App.jsx` posts it to `/api/rigel/chat`
   and appends both turns to the transcript, exactly like typed input.
5. The reply goes to `voice_speak`, which sets the speech gate, spawns
   `say`, and clears the gate (plus a 0.7 s cooldown) when it exits.

## Configuration
Persisted via Settings → Voice (no env vars):
```json
{ "tts_voice": "Samantha", "speak_typed_replies": false, "enabled": true }
```
Tunables are constants at the top of `listener.rs` (speech floor 0.003,
6× noise floor, 1.2 s hangover, 2.5 s onset grace, 12 s cap) and
`enroll.rs` (trim thresholds). rustpotter runs at library defaults
(threshold 0.5, avg 0.2) with `VADMode::Easy`.

## Usage Examples

### User Perspective
```
You:   "Rigel" … "open Safari"
Orb:   orange → "Working…" → "Speaking…"
Rigel: (aloud) "Understood. I would open app — but command execution is
        not wired up yet, so I've logged the intent instead. What's next?"
```

### Developer Perspective
```js
import { onTranscript, speak } from "./voice.js";
const unlisten = await onTranscript(({ text }) => console.log("heard:", text));
await speak("Hello there", "Samantha");
```

## Testing
- **Unit tests:** `cd desktop/src-tauri && cargo test --lib voice::` —
  silence trimming (incl. click rejection) and the non-speech text filter.
- **Real-audio check:** `cargo test --lib real_audio -- --ignored --nocapture`
  runs the trim over the last enrollment recordings in `~/.rigel/debug/`.
- **Manual checklist (live, 2026-09-17):**
  - [x] Wake word fires on the trained voice at normal volume (scores
        0.54–0.61 vs 0.5 threshold, three for three).
  - [x] Stays quiet through idle room noise and normal conversation.
  - [x] Command transcribed correctly ("Open Safari.", "Who am I?").
  - [x] Reply spoken; no re-trigger from Rigel's own voice.
  - [x] Window does not shrink/restore during a voice exchange.
  - [ ] Whispered / raised voice.
  - [ ] TV or music in the room.
  - [ ] Mic permission denied → clear in-app message.
  - [ ] Mid-sentence pause: say "Rigel, open … (pause about one second) … Safari". It must reach Rigel as one sentence, not be cut at the pause.
  - [ ] Stop while Rigel is talking, typed: type "stop" during a reply. The speech stops at once and nothing more is spoken.
  - [ ] Stop word, spoken during a long reply: the speech stops, and nothing is recorded or sent.
  - [ ] Echo: with a stop word recorded, Rigel gets through several long replies without cutting itself off.
  - [ ] Playback: record the stop word, then play each take. Each one is heard, its button lights up while it plays, and it neither wakes nor stops Rigel.
  - [ ] Fast routes: "what time is it" and "what's the date" answer at once with no model. A longer sentence that mentions the time still goes to the brain.

## Fast Routes (no model)
`desktop/src/voiceRoutes.js` answers a few whole sentences in the browser before the brain sees them. Typed and spoken input both pass through it, via `sendChat` in `api.js`.
- **stop**: "stop", "stop talking", "wait", "be quiet", "that's enough" (optionally after "Rigel,"). Cuts the current reply through `stopSpeaking()`. Nothing is spoken afterwards.
- **time**: "what time is it". **date**: "what's the date", "what day is it".

These turns never reach the sidecar, so they are not in the saved chat history.

## Stop Word
Say it while Rigel is talking to cut the reply off. Record it in Settings > Voice (three takes, like the wake phrase); it is saved as `~/.rigel/stopword.rpw`. The listener checks for it only while Rigel speaks, and a hit starts no recording. With no stop word recorded, Rigel stays deaf while it talks.

## Hearing Your Recordings
Settings > Voice has a play button for each of the three takes behind the wake word and the stop word. The takes are saved as `~/.rigel/takes/{rigel,stop}/sample_N.wav`, trimmed as Rigel learned them, and never leave the Mac. Recording again replaces them; Clear deletes them and their debug copies. A word trained before this was added has no takes to play, and the dialog says so. The listener ignores the microphone while a take plays, including the stop word.

## Known Limitations
- Wake word is speaker- and mic-specific: re-record if you switch mics
  (headset vs. built-in report very different levels).
- CPU-only whisper (the `metal` feature crashes at process exit); ~1 s per
  command on Apple Silicon.
- Enrollment and listening both open the default input; don't enrol while
  listening is on (Settings handles this by design order, not by lock).
- The permission-denied state has no dedicated UI yet.

## Keeping a Conversation Moving
Measured from Tony's Mac log, 2026-12-25 (52 spoken replies): speech-to-text took about 1 s; the reply took a median of 5 s and over a minute for the slowest tenth.

- **Small talk is answered in code** (`sidecar/small_talk.py`). Greetings, thanks and "how are you" get one of a few written replies, never the same one twice running. Every sentence has to be small talk; anything else takes the usual path. Jokes go to the plain brain, without the tool instructions.
- **Weather is answered in code** (`sidecar/weather.py`). The question picks the ToolBox tool (`weatherapi.get_current_weather` or `get_forecast`), and every figure in the reply comes from its result. A failed lookup says so. With no place named, Rigel asks "Which city?". "What about London?" and "and tomorrow?" work for three minutes. Fahrenheit unless Celsius is asked for. Questions it can't read clearly still go to the model.
- **Rain and the time elsewhere** (also `weather.py`). "When will it rain in Atlanta?" gives the first hour with a 50% chance or more, up to 7 days ahead. "What time is it in Tokyo?" uses the city's time zone.
- **Questions about Rigel** (`sidecar/about_self.py`): the model in use, status, ToolBox, version, whose Mac it is. Each answer comes from a setting or a check made then. What can't be checked is said.
- **Claude usage** (`sidecar/claude_usage.py`) reads `claude-code-usage.get_claude_usage`: the plan limits if listed, otherwise today's cost. A line it can't read is left out.
- **The local model stays loaded** for 30 minutes after each request (`DEFAULT_KEEP_ALIVE`; `OLLAMA_KEEP_ALIVE` overrides it). Ollama's own default is 5 minutes.
- **No raw tool text** (`without_plumbing` in `sidecar/tool_brain.py`). JSON and talk about tool calls are removed from replies, unless the user asked about JSON or code. If every tool call failed and the reply claims a result anyway, Rigel says it didn't work.
- **"One moment."** is spoken once if a spoken request has had no answer after 3.5 s, unless an approval question is waiting.
- **`~/Library/Logs/com.tonyseneadza.rigel/brain-timing.log`** records load, read and write times for each local-model call. Counts and seconds only.
- **The 1.2 s silence wait stays.** In nine saved recordings, pauses inside a sentence reached 1.13 s, so a shorter wait would cut Tony off.
- **Speech hint** (`VOCAB_PROMPT` in `stt.rs`) includes the globe words. A transcript that only repeats three or more hint terms in the hint's order is dropped.

## Future Enhancements
- Multi-word phrases / more enrollment samples for robustness.
- Barge-in (interrupt Rigel mid-sentence).
- Metal-accelerated whisper once upstream fixes the teardown crash.

## Related Features
- [Orb minimize / expand](orb-minimize.md) — why the window no longer
  shrinks for short exchanges.
- [LLM brain](llm-brain.md) — what the transcript is fed into.

## References
- [`docs/architecture/voice-pipeline.md`](../architecture/voice-pipeline.md)
- [`docs/troubleshooting/voice-pipeline.md`](../troubleshooting/voice-pipeline.md)
- [rustpotter](https://github.com/GiviMAD/rustpotter) ·
  [whisper-rs](https://github.com/tazz4843/whisper-rs) ·
  [cpal](https://github.com/RustAudio/cpal)
