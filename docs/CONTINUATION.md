# Rigel: Continuation

Read this first at the start of every Rigel session. Newest entry on top.

---

## Repo housekeeping: vault-path fix and memory pointer merged; Mac sync rule added (2026-12-27 local / 2026-12-28 UTC)

Cloud session (`claude/loving-franklin-xxrh1z`) with Tony's Mac attached. Docs and git housekeeping only; no app code changed.

**Done**
- PR #10 merged (`06fd05c`): `CLAUDE.md` points at `~/tonys-neural-vault-v2` (old vault read-only), the PRD's vault-home line is updated, and the repo copy of `.claude/skills/capture-to-raw/` is removed (the global copy is used). These were the approved but uncommitted changes from worktree `blissful-mayer-cf852f`. `CLAUDE.md` and the PRD are byte-identical to that worktree's versions.
- PR #12 merged (`32e1cf6`): the "Project memory" pointer at the top of `CLAUDE.md` (→ `~/tonys-neural-vault-v2/Projects/rigel/rigel - memory.md`), plus a blank line after it so it renders as its own paragraph. This is the same line as the 2026-12-19 `stash@{0}`, which had since been dropped (its commit `8247378` is unreachable on the Mac; nothing was lost).
- New global skill `sync-local-after-push`: after any push or merge to a repo's default branch, the session brings the Mac clone up to date in the same turn. It fast-forwards when the default branch is checked out and clean, asks first if `CLAUDE.md`/`.claude/`/git-config files would change, and otherwise moves only the branch pointer. It never pulls, stashes, checks out or resets. Repo `~/Codehome/sync-local-after-push` (`1a5c4a7`), linked into `~/.claude/skills/`, and named in `~/.claude/CLAUDE.md` ("Sync the Mac after a push"). Tested: without the skill, an agent only fetched and left a clean clone behind. With it, an agent handled the config-files, dirty-feature-branch and main-in-a-worktree cases correctly (role-play sub-agents).
- Mac clone `~/Codehome/rigel` synced with that procedure: `50878fd` → `32e1cf6` (ff-only, on `main`, clean). Verified on the Mac: `main` = `32e1cf6`, no tracked changes, `CLAUDE.md` has the v2 paths and the memory line, and the repo skill copy is gone.
- Mac clean-up (2026-12-19): 14 merged local branches deleted (`git branch -d`); worktrees `rigel-approvals`, `brain-rigel-settings-window-b7eaaa`, `elastic-aryabhata-e73318` and `execution-layer-priority-831ade` removed; an empty stale lock `.git/refs/heads/feature/stt-vocabulary.lock` (from 2026-11-23) removed. PRs #3, #6, #7, #8 and #9 merged that day.

**Open / next**
1. Close draft PR #13 (`chore/vault-path-fix`): it changes the same four files as PR #10, now merged.
2. GitHub branches merged and safe to delete: `chore/project-memory-pointer` (PR #12) and `claude/loving-franklin-xxrh1z` (after this PR). Cloud sessions can't delete branches (the proxy refuses), so delete them from the PR page or a Terminal.
3. Mac worktrees still to decide:
   - `blissful-mayer-cf852f`: its changes are now in `main` via PR #10, so it can be removed.
   - `rigel-glossary-technical-terms-b6db54`: Sep drafts that `main` has replaced; can be removed.
   - `upbeat-fermat-94be5b`: untracked `.cheese/` notes; keep `.cheese/specs/brain-offline-banner.md`, which still needs Tony's sign-off.
   - `p2-new-chat-mute-findings-fd61aa`: P4 Presentation, honest approval claims and mute-cancel; built but uncommitted (15 files), with 3 commits not in `main`. Needs a PR or a decision.
   - Locked `p2-cure` (Cowork path, unreachable): branch `feature/rigel-view-screens-p2` has 1 commit not in `main`.
4. Other local branches with commits not in `main`: `claude/execution-whitelist-app-closing-b9d930` (1 docs commit).
5. Mac `.git/config` keeps stale `[branch ...]` sections for deleted branches (the sandbox blocks git from editing it). Harmless; to clean up, run `git config --remove-section branch.<name>` in a Terminal.
6. `~/Codehome/rigel/desktop/node_modules` is missing on the Mac (missing since before 2026-12-19). Run `npm install` there before running desktop tests or a build.

**How to verify:** `git -C ~/Codehome/rigel rev-parse main` should match GitHub's `main`; `readlink ~/.claude/skills/sync-local-after-push` should print `~/Codehome/sync-local-after-push`; `grep -n "Sync the Mac after a push" ~/.claude/CLAUDE.md`.

---

## Rigel's orb on the globe, with click to talk (2026-12-25, not yet run on the Mac)
## Voice: smoother back-and-forth (2026-12-25, on top of PR 16 at 898ac3f, not pushed)

- DONE: small talk without the tool instructions, model kept loaded 30 minutes, a spoken "One moment." after 3.5 s, a local-model timing log, globe words in the speech hint. Details and measurements: `docs/features/voice-pipeline.md`, "Keeping a Conversation Moving".
- DONE: raw JSON and tool-call text no longer reach the user, and a result claimed after every tool call failed is replaced with a plain failure (`sidecar/tests/test_plain_replies.py`, real examples).
- VERIFIED (Linux container): `cargo test --lib voice::` 35 passed, 6 ignored; desktop vitest 166 passed; `vite build` passes; sidecar 435 passed, 62 failed, all 62 because `toolbox_approvals` is not installed there (the same 62 fail without this work).
- NOT FIXED: requests that need a tool are as slow as before with the local model.
- NOT VERIFIED: how much faster small talk is with the real model, and whether the longer speech hint helps or leaks into transcripts.
- NEXT: read `brain-timing.log` after a few tool requests. If most of the time goes on reading, shorten the tool instructions. Follow-ups without the wake phrase need Tony's OK on a mockup first.

## Voice: fast routes and a stop word (2026-12-25, branch claude/project-thread-ryppf7, PR 16, from main 50878fd)

Tony asked to see the orb while the globe window is in front, and to talk to Rigel from there. He approved the mockup (`orb-on-globe-v1.html`, vault `Projects/rigel/Mockups/`) with one change: a click on the orb listens without the wake phrase. Built on top of PR #17 and the exit fix below.

**Done**
- `globeOrb.js`, `GlobeOrb.jsx`, `capabilities/globe-orb.json` (new): a 130 px see-through window (`globe-orb`), a child of the globe's. The main window sends it Rigel's state; it sends back clicks and whether the globe is in front. Dragging it settles it in the nearest corner, which is remembered.
- `App.jsx`: a click arms one listen-once, and only that transcript is taken as a request. Any other listen-once with no approval waiting is still dropped (the 2026-11-22 bug). A click while Rigel talks cuts the reply short and listens; a click on a listen started by a click stops it.
- An approval brings Rigel's window in front, and the globe stops floating above everything until it's answered.
- Rigel's minimized orb hides while the globe's orb shows. `exit_log.rs` closes the orb with the globe, or it would keep the app running.

**Verified (cloud container):** 154 desktop tests. In a cut-down Tauri app on Linux with the real UI, a stub globe page and a stub `voice_listen_once`: the orb shows, changes with the voice state, a click asks for a listen and leaves the globe in front, a drag settles in the corner and is remembered, it moves with the globe, and closes with it. The macOS code is type-checked only. On Linux the orb's window came out 200 px, not 130.

**Not verified, check on the Mac:** the orb over a full-screen globe; one click (not two) starts listening and the globe stays in front; real microphone, click to reply; the wake phrase with the globe in front; dragging; switching between the two windows.
- DONE: `desktop/src/voiceRoutes.js`. Whole-sentence routes run before the brain, in `sendChat` (`api.js`), for typed and spoken input: stop ("stop", "wait", "be quiet", "that's enough", optional "Rigel,"), time, date. These turns never reach the sidecar, so they are not in the saved chat history.
- DONE: stop word. Settings > Voice records it in three takes (mockup `docs/mockups/voice/stop-word-enroll-v1.html`, approved by Tony 2026-12-25), saved as `~/.rigel/stopword.rpw`. `listener.rs` runs a second rustpotter detector only while Rigel speaks; a hit calls `tts::cut_speech` and starts no recording. A running listener picks up a new or cleared stop word by itself. With none trained, the listener behaves as before.
- VERIFIED (Linux container, not the Mac): the desktop crate compiles and `cargo test --lib voice::` passes (35, 6 ignored); desktop vitest 165 of 166 pass, and the one failure (`press_ToolBoxLive.test.jsx`, "a failing or throwing open command", untouched by this branch) passed when that file was rerun. It fails now and then; the likely cause, not confirmed, is the test sending its message before the view has started listening; `vite build` passes. No test covers the detector hearing a real stop word.
- SEEN ONCE: 1 of 156 desktop tests failed in one run and passed in the next 17; the output was not kept, so the test is unknown.
- FIXED after Tony's first try on the Mac (2026-12-25): recording the stop word or wake word kept failing, with a bare "⚠". The recording commands ran on the main thread, so the dialog froze and never showed "say it now" (Tony: "I never saw the prompts"); they are now `command(async)`. Native errors are plain strings, and the dialog read `.message`; it now uses `errorText()`. The wake word is also paused while a phrase is being recorded.
- DONE: playback of the recorded takes in Settings > Voice (mockup `hear-recordings-v1`, approved by Tony 2026-12-25; spec in the vault). Not run on the Mac, so no take has been heard through real speakers yet, and nothing has shown that playing "stop" leaves the listener alone.
- NOT VERIFIED: that fix on the Mac, and the stop word itself.
- NEXT, on the Mac: (1) build and install the branch; (2) record a stop word; (3) say it during a long reply, and check it cuts off; (4) let Rigel talk without interrupting, and check it never cuts itself off; (5) the mid-sentence pause check in `docs/features/voice-pipeline.md`.
- The end-of-speech wait is still 1.2 s. Shortening it was an idea, not agreed.

---

## Short globe follow-ups answered in code (2026-12-25, not yet run on the Mac)

On the Mac these went to the local model: slow, sometimes wrong, and once raw tool text. Sidecar only, on top of the two entries' patches below.

**Done** (`globe_intents.py`)
- "What about Paris?", "and Paris?": repeats the last globe request that named a place, of any kind, for the new place. If it wasn't written as a name and the globe doesn't know it ("what about lunch"), it goes to the model.
- "Show me that one", "that flight", "follow it": the one result there is. With several, Rigel asks which and takes a bare "DAL60", "Delta 60" or "the first one" as the answer. "The nearest one" and "the second one" work directly.
- "Yes" only confirms the place Rigel asked about in the turn before. Otherwise, in a globe conversation, Rigel says it hasn't asked anything, unless the model's last reply asked or offered something ("if you'd like", "let me know"): then "yes" goes to the brain with its tools. "No" to a place Rigel asked about asks for a better one.

**Verified (cloud container):** `test_globe_follow_ups.py` through `respond_with_tools`, with a stub globe and a stub model that must not be called.

---

## Globe requests misheard in the combined test (2026-12-25, not yet run on the Mac)

Five requests from Tony's voice test went to the model, and one was answered with a flight left over from an earlier search (FFT2899, when he had asked about Accra). On top of PR #17, sidecar only.

**Done**
- A place that can't be found is said so, with no card, and "those" no longer means the results before it. A misheard capital is matched by its consonants ("a craw ganna", "Accra Gana": Accra, Ghana), only when the globe doesn't know the place or the words can't be one (`capitals.py`).
- "Try again" repeats the last request that named a place; "try again, Lagos" repeats it there.
- "Track in 728 AM" is N728AM only when that is the one flight in the last results ending that way. Otherwise Rigel asks which flight.
- "Tell me the aircraft in God's Eye View" turns the flights layer on.
- The model can't look up a flight that wasn't named in the message, unless the message points back ("that one") or it found the flight in the same turn.

- Added after a retest on the Mac: the globe's place search finds something for almost any name ("Accra Gana" gave Via Acciaioli in Comacchio, Italy). So a capital with its country, close to the right spelling, is corrected before every lookup, the model's included. If the place found shares no word with the name, Rigel gives no results and says what it found; "yes" accepts it, "try again" and a place replaces it.

**Verified (cloud container):** the exact phrases from the log, in tests with a stub globe (`test_globe_misheard.py`), using the globe's own sentences as read from the Mac. 504 sidecar tests pass; 62 fail for lack of ToolBox's `toolbox_approvals`, as before.

**Not verified:** by voice or against the live globe. A name that matches a real place elsewhere is still taken: "Bombay" is a town in New York to the globe. The free place search refuses quick bursts of lookups for a while ("The tool failed; try again later").

---

## Street level, cockpit and full zoom on the globe (2026-12-25, in review)

Branch `claude/project-thread-3zokrm`, from main at 50878fd (rigel PRs #14 and #15 are merged). Covers what Tony's voice test missed.

**Done**
- Street level, cockpit view, "zoom in as far as you can go", and the misheard wordings from the Mac's log are matched in `sidecar/globe_intents.py`. Phrases and limits: `docs/features/gods-eye-view.md`.
- `sidecar/street_level.py` (new) finds the nearest free street-level photo.
- An open globe window now gets each view as a message (`globe_show_view` in `globe_link.rs`), not a link. Both the sidecar and the desktop app changed, so the app must be rebuilt.
- A globe request can no longer leave a menu-click approval behind (`brain.respond_with_tools`).

**Verified (cloud container)**
- Real photo lookups: Atlanta, Paris, Times Square, Denver, Tokyo, London and San Francisco each had one within 200 m; the mid-Atlantic had none.
- Tony's phrases through the real bridge, then the resulting views in the real globe app in headless Chromium with one stand-in plane: street level, leaving it, cockpit, leaving it, street level from the cockpit, whole earth.
- Rigel's own window code in a cut-down Tauri app on Linux: a new window opens on the photo, and an open one moves by message.
- Tests: sidecar 436 passed, 62 failed, all `ModuleNotFoundError: toolbox_approvals` (lives in the ToolBox repo); desktop vitest 142 passed; `vite build` passes.

**Not verified**
- Anything on the Mac, by voice, or with a real live plane. Place lookup and quakes were stand-ins or blocked here.

**Next**
1. On the Mac: rebuild from this branch, quit `/Applications/Rigel.app`, and repeat Tony's phrases by voice.
2. Tony hasn't answered: should "show me flights over X" move an open globe when the globe isn't named? Left as it was.
3. The cockpit shows the globe's instruments and two panels. Hiding the panels would need a change to God's Eye View.

---

## Why Rigel "closed by itself", and a log line for every exit (2026-12-25, in review)

**Found** in the Mac's system log (`log show`, process `app`, subsystem `com.apple.AppKit`): no stop from 23:33 to 02:28 local was a crash.
- 23:53, 00:03 and 02:28: `terminate:` alone, which is the Quit menu item or Cmd+Q. At 23:53 the globe window was open; at 02:28 it had closed 2.6 s before. Who pressed it isn't recorded.
- 23:33, 00:07 and 02:05: "Handling Quit AppleEvent", so another program (or the Dock) asked Rigel to quit. The sender isn't recorded.
- Rigel can't have clicked its own Quit without an approval, and closing the globe window doesn't end the app.

**Done**
- `exit_log.rs` (new): with the globe window in front, Quit and Cmd+Q close only the globe; a second one quits Rigel. `Rigel.log` records "Rigel started", each window closing, and "Rigel exiting: <reason>". A log that ends without that line means the process was killed or crashed.
- `vitest.setup.js`: the 5 `openGlobeWindow` tests failed on Node 26 because Node's own empty `localStorage` hides jsdom's.

**Verified (cloud container):** in a cut-down Tauri app on Linux, closing the globe leaves the app running and closing the last window logs the reason. The macOS code is type-checked only. Desktop tests: 140 passed on Node 22 and on Node 26.5.0, where 5 had failed.

**Not verified:** Cmd+Q and the new menu on the Mac.

---

## Rigel can use all of God's Eye View, and "show those on the globe" works (2026-12-24, merged 2026-12-25)

Branch `claude/project-thread-3zokrm`, stacked on `feature/gods-eye-view-floating-windows` (PR #14). Tony approved mockup v2 (`gods-eye-view-floating-windows-v2.html`, in the vault's `Projects/rigel/Mockups/`): result cards beside the globe, for any result with a location.

**Done**
- `sidecar/gods_eye.py`: reads the globe's tool list live (`catalog()`), so all of its read-only tools are offered in place of a fixed five. On 2026-12-24 that was 32 usable tools (33 listed; `panel_request` is for the globe's own panel) and 39 layer ids. A tool that isn't read-only is not offered.
- The last result that has a location is remembered in memory, from the globe or from ToolBox. New Chat clears it, and so does a sidecar restart.
- "Show me those on the globe" works without the LLM (`brain._GODS_EYE_SHOW_LAST`). The globe opens on the area with the right layer on, the results are listed on a card, and aircraft no longer in the live feed are named.
- `tool_brain.py`: `gods_eye_tools`, `gods_eye_call`, `gods_eye_show_last`, `gods_eye_open`. They work when ToolBox is off or down.
- Desktop: `GlobeCard.jsx` (cards in chat); the globe window opens beside Rigel, remembers its position and moves when asked for a new view (`src-tauri/src/globe_link.rs`, limited to `http://localhost:4173` and the `gods-eye` window).
- Fixed: errors from the bridge were read as successes. The installed `mcp` library names the field `is_error`; the code read `isError`.

**Verified (cloud container)**
- Whole flow through `/api/rigel/chat` against the real globe app and bridge, with a scripted model and three stubbed flights (OpenSky is blocked there): search, one flight dropped from the feed, "Can you show me those airlines on the God's Eye View globe?", then the same request with the globe unreachable.
- The returned link moved the real globe page to Atlanta in headless Chromium. The cards were checked in Rigel's real UI in the browser.
- Desktop vitest 138 passed; `vite build` passes. Sidecar: 62 failed, 388 passed. All 62 fail with `ModuleNotFoundError: toolbox_approvals` (it lives in the ToolBox repo), and they failed the same way before this work.
- Rust: `globe_link.rs` compiles and its tests pass in a cut-down crate without the voice code.

**Fixed after the first run on the Mac (2026-12-24)**
- "What's flying over Atlanta" returned 0 aircraft. The name was found correctly, but the globe searches inside a place's boundary, and Atlanta's city limits reach about 20 km and leave out its airport. `gods_eye.call_tool` now searches aircraft and ships within at least 80 km of a small place given by name, and the summary says so. Larger places, coordinates and boxes are unchanged.
- "Show me those on the globe" with nothing to show now answers directly instead of going to the model. An empty search also replaces the result before it, so "those" can't mean older results.
- A model that asks to open "God's Eye View" with `open_app` now opens the globe window, with no approval card.
- Live check of the cause on the Mac's globe: "Atlanta" gave 1 aircraft at the same moment that 80 km around it gave 7. The fix itself is tested with stand-in data and still needs a rerun on the Mac.

**Common globe requests now work without the model (2026-12-24)**
- Why: on the Mac, llama3.1:8b answered "what's flying over Atlanta" 0 of 5 times and qwen3.5:9b 1 of 5.
- `sidecar/globe_intents.py` recognizes flights, ships, satellites, hazards, layers, moving to a place and more. Phrases, limits and what still needs the model: `docs/features/gods-eye-view.md`. Only the sidecar changed; the desktop app needs no rebuild.
- Checked: nine requests in a row through `/api/rigel/chat` and the real bridge with the model blocked, 0.2 to 1 s each (stand-in flights and place lookup). Every call matches the globe's own input schemas.
- On the Mac's globe, ships and traffic fail and active fires and air quality ask for a key.
- Second Mac test: these worked through chat in about 0.4 to 2.5 s. Fixed after it: "track CAL5345" (any listed callsign now works). The ISS time was right: the globe gave 13:30:16 UTC, which is 8:30 AM Eastern.

**Fifth fix (2026-12-25): "Through voice command it is not opening GEV"**
- Found in the code: "Open GEV", "God's I view" and "open the God's Eye View globe" matched nothing and went to the local model. Those names and likely mishearings now open it (`brain._GLOBE_SAID`).
- A globe window that fails to open now says so in the chat; before, the error only reached the hidden console.
- `Rigel.log` now records the globe window loading, moving or failing ("globe window ...").
- On the Mac, most of Tony's requests went to the installed `/Applications/Rigel.app`, not this branch. Quit it before testing here, or both listen.
- Checked on Linux with a cut-down app (Rigel's own window code, permissions and the real globe): the window opens on the bare view and the app keeps running.
- **Not confirmed on the Mac:** that the window opens on this branch. The branch's app had stopped at some point after its only request, reason unknown.

**Fourth fix (2026-12-25): what Tony found on the first real try**
- **Two voices.** Rigel's window now opens the globe's own bare view (`?embed=1`, set in `godsEyeWindow.js`), which hides the globe's voice button, panels and HUD. God's Eye View itself is unchanged. What spoke during Tony's test isn't proven: the globe's log had nothing for that day. If a second voice is still heard, look outside this window.
- **Too busy.** Same change. Pressing V inside the globe window brings its controls back until it reloads; the voice button stays hidden. The "Data attribution" link always stays.
- **ToolBox.** "You show me their positions." went to llama3.1:8b, which looked for the globe's tools in ToolBox and then claimed to be waiting for an approval; `approvals.log` shows none was opened. Now: follow-ups like that, and "I want to see / put / open the globe and show me ... over <place>", are matched in code; a request only about the globe gives the model no ToolBox; a globe tool called through ToolBox runs directly; and an invented "waiting for approval" is replaced.
- Checked here: the bare view on the real globe app in headless Chromium (one attribution link left, a new link moves it without a reload), sidecar and desktop tests. Not yet run on the Mac.

**Third fix (2026-12-25): "near" a small place**
- "Quakes near Tokyo" said 0 while there was a 4.8 about 40 km away: the globe returns Tokyo as a single point. Searches by place name now reach at least 300 km for quakes, 1,000 km for storms and 80 km for aircraft, ships and fires (`gods_eye.MIN_RADIUS_KM`), and Rigel says how far it looked. Checked: searching 300 km around Tokyo by coordinates found that quake on the Mac's globe. Rerun on the Mac at 178d022: "quakes near Tokyo" now finds it.

**Reported from the Mac by the thread running it there (sidecar at 178d022, app build at 92c908e)**
- Full sidecar suite: 404 passed, 0 failed, including the 62 that can't run in the cloud.
- `tauri dev` finished building this branch. That it includes `globe_link.rs` is inferred from `lib.rs` and the file times.
- Requests through chat got the right replies and open-globe commands. Nobody has confirmed what the window showed.

**Not verified**
1. Tony seeing the globe window open beside Rigel, move, and the cards look right.
2. A real model choosing the globe tools. Local models mostly failed, and Claude is at its usage limit until 2027-01-01.

**Limits:** ToolBox results over 8,000 characters are cut before they reach this code, so they can't be shown afterwards. The globe has no tool for filtering by airline, weather replay or camera tours.

**Next:** Tony decides whether to add markers on the globe as well as cards; `gods_eye.view_for` is the place to add them (the globe takes up to 24). Merge PR #14 first, then this one.

---

## God's Eye View floating windows: slice 1 (2026-12-22, in progress)

**Latest (2026-12-22, about 02:30): Rigel can use God's Eye View on its own.** Committed to the feature branch for a draft PR; do not merge until the two NOT VERIFIED items below are checked.
- Tony confirmed the view's buttons work in the app, then asked for Rigel to know about it.
- Fixed phrases, no LLM (`brain._gods_eye_answer`): "open God's Eye View", "quakes near <place>". The desktop opens the window on an `open_globe` command.
- AI brain (`tool_brain.py`): `gods_eye_call` (five read-only tools) and `gods_eye_open`. They are only offered when ToolBox is reachable, because `tool_brain.respond` pings it first.
- A timeout is reported as slow, not offline. The view rechecks the globe every 10 s.
- VERIFIED: "open God's Eye View" through the real `/chat` returned `open_globe`; a live "quakes near California" answer from the bridge with the new code.
- NOT VERIFIED: the window opening from a spoken or typed request, and the AI brain choosing these tools live. Ollama (qwen3.5:9b, port 12434) timed out after 60 s with the Mac at 17 of 18 GB swap; Claude is at its usage limit until 2027-01-01. Both are covered only by tests with a scripted model.
- Under that load, desktop tests hit time limits; they pass once it eases. Not a code fault.

- Mockup v1 approved by Tony (2026-12-22). Mockup, register and decision log are in the vault (`Projects/rigel/Mockups/gods-eye-view-floating-windows-v1.html`). PRD: `Projects/rigel/Rigel - God's Eye View Floating Windows PRD.md`.
- Decisions: Rigel calls God's Eye View **straight through its stdio bridge**, not ToolBox (so ToolBox approvals do not cover these calls). Globe window plus result cards. Result cards: one generic card for every tool (decision (a), set by the coordinator).
- Branch: `feature/gods-eye-view-floating-windows`.
- DONE: `sidecar/gods_eye.py`. `health()` checks `http://localhost:4173`. `call_tool()` starts `node server/mcp/stdio.js --api-base ...` over MCP stdio for one call, and returns `{ok, tool, data, summary, error}`. Offline returns `Globe offline ... Restart: launchctl kickstart -k gui/$(id -u)/com.fritz.gods-eye-view`. `to_card()` builds the one generic card (status complete / truncated / offline / error).
- DONE: `sidecar/tests/test_gods_eye.py`, 9 tests, passing (`./.venv/bin/python -m pytest sidecar/tests/test_gods_eye.py -q`). The offline path is covered; parsing uses fake MCP results.
- VERIFIED on the real path (2026-12-22): live `get_earthquakes` through the bridge returned a real summary and JSON body, and the offline path gave the offline error. The offline card was checked by calling the function, not in the app.
- Observed, not fixed: the bridge resolved the place name "Japan" to **Japan, Missouri** (`get_earthquakes` summary). Place geocoding is a bridge limit; pass a bbox or lat/lon for accuracy.
- DONE (slice 2):
  - Sidecar routes in `sidecar/app.py`: `GET /api/rigel/gods-eye/health` and `POST /api/rigel/gods-eye/call` (body `{tool, arguments}`, returns `{card}`). A blank tool name is a 400.
  - Desktop: `desktop/src/components/GodsEyeView.jsx` is a new view, "God's Eye View", in the view dropdown (`App.jsx` VIEWS, routed in `ViewArea.jsx`). It shows health, an "Open globe" button, and one sample query that renders the generic card.
  - `desktop/src/godsEyeWindow.js` opens the globe at localhost:4173 in its own Tauri `WebviewWindow` (label `gods-eye`, always on top). It does nothing outside Tauri.
  - `desktop/src-tauri/capabilities/default.json` adds `core:webview:allow-create-webview-window` and `core:window:allow-set-focus`.
- VERIFIED: sidecar routes through FastAPI TestClient (health 200; call 200 with a real card; blank tool 400). `npx vite build` passes. Desktop vitest 129 passed. Sidecar pytest 209 passed (includes the 9 new tests).
- VERIFIED: `cargo check` in `desktop/src-tauri` passes (3m55s). Its build script validates the capability file, so the new identifiers are accepted by the installed Tauri version. Warnings are the existing ones in `src/voice/model.rs` and similar, not from this change.
- The app was run with `npm run tauri dev`, and Tony confirmed the view's buttons work.
- Installed desktop deps with `npm ci` in `desktop/` (gitignored `node_modules`). `npm` reported `fsevents` needs approval under the allow-scripts gate; left as is.
- Next steps: (1) Tony says or types "open God's Eye View" and confirms the window opens; (2) test the AI brain's tools with a real model once the Mac has memory free; (3) then mark the PR ready and merge.

---

## Brain-down fix merged to main (2026-12-19)

- MERGED: PR #5 (`fix/brain-fallback-notice`) merged to `main` as `b26ceff` on 2026-12-14. Commits: `ec7aed6` (brain-down notice in place of the stub reply) and `a6e531b` (every Anthropic SDK error, including `WorkloadIdentityError`, wrapped in `LLMError` at all four Claude call sites). `main` head is now `f857a73` (cook skill removed from the project and gitignored).
- Still open:
  1. Rigel is not answering: the Anthropic key is at its usage limit until 2027-01-01. Raise the limit at console.anthropic.com or switch the provider to Ollama.
  2. Live check: the 2026-12-14 entry below records it VERIFIED LIVE through the launchd sidecar (`com.rigel.sidecar`, run from `~/Codehome/rigel`), which needs no app rebuild.
  3. Rough edge: with no key, the spoken notice is long and reads out a credentials file path. Shorten it.
  4. Deferred: a UI brain-status indicator. Needs a mockup first.
- Later the same day: PR #3 (STT vocabulary), PR #6 (design-system note) and PR #8 (ToolBox approval channel) merged to main; `feature/rigel-live-embed` opened as a PR.

---

## Design system extracted from the desktop app (2026-12-18; merged to main via PR #6 on 2026-12-19)

- DONE: created the "Rigel design system" artifact (private to Tony): https://claude.ai/artifact/MwqEqAMNLjfQBAn1Nd5nmn. Built from `desktop/src/styles.css` and `desktop/src/components/*.jsx` at `f857a73`. No repo code changed.
- Contents: brand-book README (principles: one star `ice-blue`, glass on space, glows not shadows, colour means state, mono for the machine voice); tokens (32 colours in one "Deep space" theme, 14 text styles on system fonts, 10 spacing steps, 8 radii, 6 glows, 2 blurs); 9 component cards (Orb, Brandline, IconButton, ChatConsole, ToolSteps, CommandApproval, ToolBoxApproval, BrainChip, SettingsPanel); the app icon; a cover.
- Naming: the colour token is `ice-blue`, not `ice`, because the code's `--ice` is an `r,g,b` triple (`120, 200, 255`) and a colour token of the same name would be overridden by it.
- Previews are STATIC: component markup styled by a copy of `styles.css` (html/body/starfield rules removed), not the React components. No JS bundle; live previews would need the desktop package's build, with Tony's go-ahead.
- Not included as cards: RunningApps, HistoryPanel, ResizeControl, VoicePicker, ViewArea (styles are in the copied stylesheet). One-off values (orb gradients, star positions, white/black fills) are not tokens; listed in the artifact README's "Not synced".
- VERIFIED: cover and five previews rendered in headless Chromium in the sandbox; text contrast checked (`text-dim` 6.5:1, `text` 16.7:1 on `bg`). NOT verified: the artifact page itself in the browser.
- Next steps: (1) Tony reviews the artifact; (2) decide whether to build live previews or add the missing cards; (3) when `styles.css` changes, re-sync the artifact (its `tokens.json` `meta` records source paths and ref).

---

## Mockups and screenshots swept into the vault (2026-12-14; vault-path fix committed 2026-12-19)

- Vault only (`~/tonys-neural-vault-v2/Projects/rigel/`); no code changed. Session note: `Sessions/2026/12/2026-12-14 - Rigel mockups and screenshots swept into the vault.md`.
- Added to `Mockups/`: `toolbox-view-m2-v1` … `v8-layout`, `mockup-v11-settings`, `mockup-v12-enrollment` (byte-identical to `docs/mockups/`), and the 18 `.verify-screenshots/` PNGs as 1600 px JPEGs in `Mockups/screenshots/`. The "vault copies of mockups v4 to v8 and decision-log entries" item in the M2 entries (branch `feature/rigel-live-embed`) is DONE, and `.verify-screenshots/` can now be deleted.
- `Rigel Mockups.md` has registers for all of them plus the brain-offline banner; the decision log (`00 - Raw/2026-11-18 - Rigel Mockup Decision Log.md`) has backfilled M2 and speaker-verification entries and the banner entry, which the banner session had written to the archived vault.
- Verified: `cmp` on every copy; all register and PRD links resolve to files.
- Cause of the drift: `CLAUDE.md` and the repo's `.claude/skills/capture-to-raw/SKILL.md` named `~/tonys-neural-vault/Rigel` (archived since 2026-12-07), so the banner notes landed there. FIXED (Tony approved): both now point at `~/tonys-neural-vault-v2` (`Projects/rigel/`, `Sessions/YYYY/MM/`, `00 - Raw/`, `Projects/rigel/Mockups/`) and say the old vault is read-only; the PRD mirror's "Vault home" line too. Left uncommitted in worktree `blissful-mayer-cf852f` on 2026-12-14; committed to `main` from there on 2026-12-19.
- Global `~/.claude/skills/capture-to-raw/SKILL.md` FIXED too (Tony approved, 2026-12-14; lives outside git, so nothing to commit): every project's new notes go to `~/tonys-neural-vault-v2/00 - Raw/` with `project:` set to the `projects.toml` key; the old vault is marked read-only. Verified with `cmp` and a grep on disk.
- Repo copy `.claude/skills/capture-to-raw/` REMOVED (Tony approved, 2026-12-14; committed 2026-12-19), per the global rule that global skills are never copied into a project (same as the cook copy). Rigel sessions now load only the global skill.

---

## Brain-down notice instead of silent stub fallback (2026-12-14): MERGED and LIVE

- CAUSE (reproduced live on `POST /api/rigel/chat`): the Anthropic key hit its account usage limit (400, "regain access on 2027-01-01"). Both the tool brain and `claude_respond` failed, and `brain._respond_via_provider` fell back to `_stub_respond`, so every turn said "Nothing to act on there". The warnings went to `logs/sidecar.log`, not `Rigel.log`.
- FIX 1 (`ec7aed6`): `_respond_via_provider` keeps the `LLMError`; `_error_message` takes the API's one-line message from `err.__cause__.body` (otherwise strips the "Claude …:" log label); `_brain_down_notice` replies "My Claude brain is offline: <message>. I can still open and close apps and handle files." Ollama gets a fixed sentence (no URL read aloud). Stub command detection still runs, with the notice in front.
- FIX 2 (`a6e531b`): with no Keychain/env key the SDK falls back to `~/.config/anthropic/credentials/default.json` and raises `WorkloadIdentityError` (an `AnthropicError`, not `APIError`/`TypeError`), which escaped and failed the turn. All four Claude call sites (`claude_respond`, `claude_app_action`, `claude_json`, `tool_brain._claude_loop`) now end with `except anthropic.AnthropicError` → `LLMError`. Rough edge: that SDK message is long and includes a file path when spoken.
- SHIPPED: PR #5 merged to `main` (`b26ceff`); `main` merged into `feature/rigel-live-embed` (`70aaf37`, pushed). The only conflict was this file (both sides' entries kept, newest first).
- TESTS: `sidecar/tests/test_brain_fallback.py` (7). Suite on the merged `feature/rigel-live-embed`: 115 passed; ruff clean on the changed files. Reviewed with `/age` (3 lows, 2 fixed by `/cure`).
- VERIFIED LIVE: the sidecar is a launchd agent (`com.rigel.sidecar`: `.venv/bin/python -m sidecar` run from `~/Codehome/rigel`, logs to `logs/sidecar.log`), not part of Rigel.app, so no app rebuild was needed. Restarted with `launchctl kickstart -k gui/$(id -u)/com.rigel.sidecar`; the original message now gets the offline notice on port 5140.
- Next: raise the API limit at console.anthropic.com (or wait for 2027-01-01) or switch the provider to Ollama to get Rigel answering again. Follow-up (needs a mockup): a brain-status indicator in the UI fed by the chat response's `toolbox.state`/`detail`, which the desktop app currently ignores.

---

## ToolBox approval channel (2026-12-06, branch `feature/toolbox-approvals`; merged to main via PR #8 on 2026-12-19)

- WHY: ToolBox no longer forwards approvals as MCP elicitation (it raised NoBackChannelError under MCP 2026-07-28). It pushes them to the calling app over an SSE channel authenticated by an app token. Contract: ToolBox `docs/APPROVALS.md`.
- DONE (uncommitted): `sidecar/approval_channel.py` (ApprovalListener lifecycle, card/answer/presented/resolved glue); `approvals.py` (channel approvals with a responder, ToolBox verdict decides the status, `close_from_toolbox`, `recently_closed`, `_keyword_decision` now wraps `toolbox_approvals.parse_yes_no` with a local fallback, "read it"); `toolbox_client.py` (Bearer token header; `_on_elicit` and `elicitation_callback` removed); `keychain.py` (`toolbox_app_token`, service `rigel-toolbox-app-token`, env `RIGEL_TOOLBOX_TOKEN`); `app.py` (lifespan starts the channel, `/presented`, `grant_minutes`, `approvals` in `/toolbox/status`, `closed` in `/toolbox/approvals`); desktop card (exact text, countdown, Allow 5/10 min, notices) and Settings line.
- VERIFIED: sidecar suite 104 -> 167 passed; vitest 9 -> 15 passed; esbuild parses the edited JSX. On the wire: the sidecar's MCP client sends `Authorization: Bearer <token>`, clientInfo `rigel`, `capabilities: {}`.
- NOT VERIFIED: a real approval end to end against a running ToolBox + the Tauri app (needs a token minted and Rigel restarted). Not built in a browser; the Allow 5/10 buttons and notice reuse the existing card styles and were not looked at on screen.
- NEXT: (1) merge ToolBox's approval-channel branch; (2) `pip install -e ~/Codehome/ToolBox/clients/python` in `~/Codehome/rigel/.venv` (it currently points at the ToolBox worktree); (3) mint + store the token (docs/features/toolbox.md, "ToolBox approvals"); (4) restart Rigel and run a gated `fs.delete` by click, by voice, and answered on the dashboard.

---

## Toolbox view embed VERIFIED in the app + "Open in ToolBox" links (2026-11-26, ~01:10)

**Branch:** `feature/rigel-live-embed` · committed at the end of this session (see git log).

- VERIFIED IN THE TAURI APP (dev build, `cargo run` in desktop/src-tauri with Vite on 1425): Toolbox view shows
  ToolBox's `/live` in the frame (`.verify-screenshots/live-embed-b.png`). ToolBox's /live sends
  `frame-ancestors tauri://localhost http://localhost:1425 http://127.0.0.1:1425`. A page-overflow bug (scrollbars
  in the frame) was fixed in ToolBox's dashboard.html the same night.
- NEW: "Open in ToolBox" links from the framed Live view. The page posts `{type: "toolbox:open", path}`; ToolBoxLive
  accepts it only from its own frame window and ToolBox's origin, only a plain path (no //, backslash, whitespace,
  control chars, >300), and calls the Rust command `toolbox_open` (`src-tauri/src/toolbox_link.rs`, registered in
  lib.rs), which re-checks: http only, host 127.0.0.1 / localhost / toolbox, numeric port, plain path; then
  `/usr/bin/open`. Rust unit tests pass on the Mac (`cargo test --lib toolbox_link`); JS tests pass.
- Tests: `npx vitest run` 7 files / 116 tests (includes Press tests `press_ToolBoxLive.test.jsx`).
- NOT VERIFIED: clicking "Open in ToolBox" in the real app (the dev instance had no sidecar running, so no apps
  were connected); a release build (`tauri build`) with the new CSP.
- Note: two dev Rigel instances were running (an older `target/debug/app` from an earlier session, pid 4654, and
  the new one). Quit the older one.

## Toolbox view becomes an embed of ToolBox's Live view (live-view-v8 AC8) BUILT, not verified in the app (2026-11-26)

**Branch:** `feature/rigel-live-embed` (from `feature/rigel-toolbox-view` at `4bb5ec3`) · **Not committed.**

- Why: ToolBox PRD-live-view-hud D22/D23, R21 and spec `ToolBox/.cheese/specs/live-view-v8.md` AC8. ToolBox serves one Live view at `GET /live`; every app embeds it, so Rigel's own map goes.
- BUILT:
  - `desktop/src/components/ToolBoxLive.jsx` (new): `<iframe title="ToolBox Live view" src="<base>/live" sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox">` filling the view (no top navigation, so the framed page can't navigate Rigel's window). `<base>` is the sidecar's ToolBox URL (`/api/rigel/toolbox/status` `.url`: `toolbox_config.url`, else `~/.toolbox/service.json`, else `http://127.0.0.1:8795`); `http://127.0.0.1:8795` until the first status arrives or when ToolBox is disabled. Not `http://toolbox`: port 80 there is a 302 to `http://toolbox:8795/live`, and CSP checks redirect targets. Before showing the frame it probes `<base>/status` with `fetch(..., {mode: "no-cors"})`, 3 s timeout (an opaque reply = up, a network error/timeout = down). Down: "ToolBox isn't running", `toolbox serve`, a Retry button, and an automatic retry every 10 s. While the first probe runs it shows "Connecting to ToolBox at ...". It keeps probing every 10 s while the frame is shown: if ToolBox stops, the message replaces the frame; when it comes back, a new frame loads (fresh page).
  - `ViewArea.jsx`: renders `ToolBoxLive` (section gets `view-area--embed`). `App.jsx`: passes `toolbox={{ url }}` only; the header 2D/3D toggle is gone (the Live view has its own). `styles.css`: `.view-area--embed`, `.tb-live-frame`, `.tb-live-msg`, `.tb-live-retry`.
  - `src-tauri/tauri.conf.json`: `csp` was `null`; now `{"frame-src": "'self' http://toolbox http://toolbox:8795 http://127.0.0.1:8795 http://localhost:8795"}` (ToolBox's port 8795 is fixed in the CSP; a different port needs a CSP change) plus `dangerousDisableAssetCspModification: true`. Only frame-src is set, so everything else (sidecar fetches, the probe, scripts, styles) is as unrestricted as before; the flag stops Tauri adding nonce-only `script-src`/`style-src`, which would otherwise be created and could block the bundle.
  - Now unused but left in place (deleting is blocked): `ToolBoxMap.jsx`, `ToolBoxScene.jsx`, `ToolBoxModeToggle.jsx`, `toolboxFlat.js`, `toolboxScene.js`, `toolboxView.js`. Their tests still run. Delete them (and their tests) when Tony agrees. `three` is no longer in the bundle (main JS 277 kB, was 759 kB).
- Embed origins CONFIRMED: dev `http://localhost:1425` (vite port 1425, devUrl), built macOS app `tauri://localhost`. These two must be in ToolBox's `embed_origins` (`:1420` is AgenticOS, not Rigel).
- Popups: Rigel has no opener/shell plugin and no `on_new_window` handler (Tauri 2.11.5), so links opened from the frame with `target=_blank` don't go to the system browser. What WKWebView/Tauri does by default with such a popup (ignore it or open a bare window) is NOT verified. Sending them to the browser needs `tauri-plugin-opener` plus an `on_new_window` handler in `src-tauri/src/lib.rs` (Rust change, not done).
- Tests: `src/__tests__/ToolBoxLive.test.jsx` (10, new: frame src/title/sandbox, default URL, not-running message + Retry, Retry re-probes, auto-retry every 10 s, up -> down -> up while framed with fake timers, probe uses no-cors on /status, ViewArea shows the embed). `npx vitest run`: 6 files, 70 tests pass. `npx vite build --outDir /tmp/rigel-build-live2` passes.
- NOT VERIFIED: the real embed in the Tauri app (ToolBox's `/live` doesn't exist yet); the CSP change in a real Tauri build (no Rust build here); whether WKWebView treats `http://` frames from `tauri://localhost` as mixed content (127.0.0.1 is trustworthy, `http://toolbox` may not be); the down/up message in the app; what a `target=_blank` link from the frame does in Tauri.
- Next: (1) when ToolBox `/live` is up with `http://localhost:1425` and `tauri://localhost` in `embed_origins`, run `npm run tauri dev`, open Toolbox view, screenshot; stop ToolBox and check the message and the 10 s retry; (2) do the same in a release build; (3) ask Tony before deleting the unused map files.

## Toolbox view M2: Rigel and other agent pinned in 2D (v8.3) BUILT and verified (2026-11-25, 03:05)

**Branch:** `feature/rigel-toolbox-view` · **Not committed.**

- Tony: wants the Rigel / other-agent boxes back; chose "pinned at the edge", 2D only (3D stays servers only: "That is the look I requested"). Mockup v8.3 approved ("Yes, build it"); same file `docs/mockups/toolbox-view-m2-v8-layout.html`.
- BUILT: `ToolBoxMap.jsx` exports `PINNED_AGENTS` and `agentLinkEnd(index, zoom)`. The boxes sit at x 30, y 200 / 340 in the 1000×600 viewBox and don't spin, tilt or zoom. Their links are drawn first (under everything) and end at the hub edge for the current zoom; the boxes are drawn last (on top). `styles.css`: `.tb-agent` and `.tb-agent--other` have a solid dark fill (#0a1428) so they stay readable over the rings.
- Tests: 4 new (boxes present at fixed positions, drawn after the servers, still after zoom with links on the hub edge, absent in 3D). `npx vitest run`: 5 files, 60 tests pass. `vite build` passes.
- VERIFIED IN THE TAURI APP: `.verify-screenshots/v83-a-2d.png` (1.0×) and `v83-b-zoom.png` (2.1×). Rigel window confirmed frontmost by `osascript` before input; an earlier attempt hit the Claude app instead (window order), so check frontmost first.
- The open question from the entry below (bring the agents back) is answered.

## Toolbox view M2: 2D spin, tilt, zoom + layout fix BUILT and verified in the app (2026-11-25, 02:55)

**Branch:** `feature/rigel-toolbox-view` · **Not committed.** Commit when Tony asks; push from the Mac.

- Tony approved mockup v8.2 (`docs/mockups/toolbox-view-m2-v8-layout.html`): "Approve, build it".
- BUILT (uncommitted):
  - `desktop/src/toolboxFlat.js` (new): 2D geometry. `ringAngles`, `flatPoint` (spin, tilt squashes vertically, zoom scales around the hub), `clampFlatTilt` (20° to 90°, default 90° = straight down), `clampFlatZoom` / `flatWheelZoom` (0.5× to 2.1×, scroll down zooms out, as in 3D).
  - `desktop/src/components/ToolBoxMap.jsx`: 2D is now a `FlatMap` that turns on its own (`IDLE_SPIN`, pauses while dragging), drag left/right spins, drag up/down tilts, the wheel zooms. Rings are ellipses; labels stay upright. Layout is a grid: map column (map, then `.tb-bar` with hint and readout) and the Servers column. `placeOnRings` removed (replaced by `ringAngles`). **The Rigel and "other agent" boxes are gone from 2D**, matching the approved v8.2 mockup (they would collide with the zoomed rings). Exports `HINT_2D`, `HINT_3D`, `flatReadout`.
  - `desktop/src/components/ToolBoxScene.jsx`: no more floating hint/readout; it renders the map box plus the same `.tb-bar` (readout via ref). Takes a `hint` prop.
  - `desktop/src/styles.css`: `.tb-map-wrap` grid, `.tb-map-col`, `.tb-map` (62vh, no text selection on drag), `.tb-bar*`; `.tb-side` no longer absolute; `.tb-scene` fills `.tb-map`; old `.tb-scene-readout` / `.tb-scene-hint` removed.
  - Tests: `src/__tests__/toolboxFlat.test.js` (9, new); `ToolBoxMap.test.jsx` gets 6 new tests (bar under the map, Servers in its own column, idle spin, drag tilt, wheel zoom limits, 3D bar). The Rigel-box assertion was replaced. jsdom has no PointerEvent, so the drag test stubs one on MouseEvent.
- VERIFIED: `npx vitest run`: 5 files, 56 tests pass (connected Linux VM). `npx vite build --outDir /tmp/<new dir>` passes (bundle 759 kB, the same three.js size warning).
- VERIFIED IN THE TAURI APP (screenshots `.verify-screenshots/v82-a` to `v82-d`): 2D shows 14 servers with the Servers panel beside the map and the bar under it, no overlaps; idle spin moved the map within 4 s; a real mouse drag down and scroll gave "2D · Tilt 60° · Zoom 1.7×" with oval rings; 3D renders with its hint and readout in the bar, and agentic-dev, gmail and claude-code-usage are no longer covered.
- NOT VERIFIED: the remembered 2D/3D choice after reload; the WebGL fallback in the app; other window sizes. Label crowding at 0.5× zoom is still open. 2D tilt/zoom reset when switching modes (not persisted; not asked for).
- (answered 03:05: yes, pinned at the left edge in 2D; see the entry above)
- Still to do: vault copies of mockups v4 to v8 and decision-log entries; delete `.verify-screenshots/` (untracked, don't commit).

## Toolbox view M2: mockup v8 / v8.1, layout approved (2026-11-25, 02:50)

- New mockup `docs/mockups/toolbox-view-m2-v8-layout.html` (uncommitted). It supersedes v7 for 2D. 2D is the flat SVG map; it **turns on its own** (idle spin, same rate as 3D, pauses while dragging), and drag left/right spins it. 3D is unchanged from v5. three.js now loads only when 3D is opened, so 2D works where the CDN is blocked.
- Tony's answers this session:
  - **Layout fix APPROVED:** the Servers panel gets its own column beside the map; the hint and tilt/zoom readout go in a bar under the map. Nothing sits on the map.
  - **Defaults CONFIRMED:** a down server is a red node with its error line; cold is a grey node; no pulse on tool use in v1; 3D shows servers only.
  - **2D motion:** "doesn't rotate" meant "turn on its own" (not drag). Added to v8.1.
  - **Auto-spin approved** (02:46): "The auto-spin is exactly what I want and what it used to be!"
  - Tony then asked for **tilt and resize in 2D too**. Built in mockup v8.2 (same file): 2D stays a flat SVG (no shaded spheres); drag up or down tilts it from 90° (straight down, the default) to 20°, so the rings become ovals and the labels stay upright; the scroll wheel zooms 0.5× to 2.1× (same direction as 3D); readout "2D · Tilt N° · Zoom N×". Verified in headless Chrome with unpkg blocked: tilt 90° to 40° to 60°, zoom clamps at 0.5× and 2.1×, no errors. **v8.2 is awaiting Tony's approval.**
- Debug note: the first v8 drew nothing in the Claude preview panel because the panel blocks the unpkg three.js import, which broke the whole module. Reproduced in headless Chrome by blocking unpkg; fixed by the lazy 3D import. The real app bundles three, so this only affected the mockup.
- VERIFIED (headless Chrome in the cloud workspace, unpkg blocked and unblocked): 2D draws 14 nodes; idle spin 4° to 31° in 4 s; it holds still while the mouse is held; a drag spins it; 3D renders when three loads; the fallback "3D unavailable here, showing 2D." shows when it doesn't. Also seen on Tony's screen: his preview showed "2D · flat · 342°".
- NOT DONE: no app code changed this session. Vault copy of the mockups and the decision log are still to do.
- Next: (1) get Tony's approval of v8.2; (2) build 2D idle spin, drag spin, tilt and zoom in `ToolBoxMap.jsx` plus tests; (3) build the layout fix (grid: map column with a bar under it, Servers column); (4) verify in the Tauri app with screenshots; (5) check the remembered 2D/3D choice and the WebGL fallback in the app.

## Toolbox view M2: handoff to a new session (2026-11-25, 02:35)

**Read `docs/handoff-toolbox-view-m2.md` first.** It has the full state, the mockup decisions, the verified list, and the next steps.

- Branch `feature/rigel-toolbox-view`; everything since `1b5621b` is uncommitted. Commit only when Tony asks; push from the Mac.
- Approved: 3D look (v4), 3D tilt and zoom (v5). Awaiting approval: 2D flat spin (v7). Superseded: v6.
- Open: the Servers panel and hint/readout overlap in the app; label crowding when zoomed out; the defaults for down servers and tool-use pulse.
- Verified in the Tauri app: 2D flat map, 3D render, tilt, zoom, spin, and the clipping fix. Not verified: 2D spin (not built yet), the remembered choice after reload, and the WebGL fallback in the app.

## Toolbox view M2: 3D tilt and zoom (2026-11-25, 02:20)

**Branch:** `feature/rigel-toolbox-view` · **Not committed.** Commit when Tony asks.

- Tony approved the tilt and zoom mockup: "Use this mockup. This is more like what I expect." Saved: `docs/mockups/toolbox-view-m2-v5-tilt.html`.
- Decisions (Tony): drag up or down tilts (flat about 85° to edge-on about 5°; up tilts toward flat); drag left or right spins; scroll wheel zooms (about 0.5× whole map to about 2.1× close up); readout bottom right shows tilt and zoom; default tilt 27°. No reset button.
- BUILT (uncommitted): `desktop/src/toolboxScene.js` (tilt and zoom limits, camera position, wheel zoom); `desktop/src/components/ToolBoxScene.jsx` (the orbit stays flat, the camera moves; drag and wheel handlers; readout and hint); `desktop/src/styles.css` (`.tb-scene-readout`, `.tb-scene-hint`); `desktop/src/__tests__/toolboxScene.test.js` (7 tests).
- VERIFIED: `npx vitest run` in `desktop/`: 4 files, 41 tests pass (Linux VM). `npx vite build --outDir /tmp/rigel-build-check` passes.
- FIXED: rollup's Linux binary was missing from `node_modules` (only the macOS binary was installed). `npm install` restored it. The lockfile was fine.
- NOT VERIFIED: tilt, zoom and the readout in a real browser with WebGL. Test on the Mac with `npm run dev`.
- Vault copy of the v4 and v5 mockups and the decision log are still to do.

## Toolbox view M2: 3D rebuilt with WebGL (three.js) (2026-11-25)

**Branch:** `feature/rigel-toolbox-view` · **Not committed.** Commit when Tony asks.

- Tony approved the 3D look: "That looks amazing." Mockup saved: `docs/mockups/toolbox-view-m2-v4-webgl.html` (uncommitted; the vault copy is still to do, as the vault is not reachable from this session).
- Tony chose WebGL (three.js) over CSS 3D. The old SVG orbit (`orbitPoint`, `orbitNodes`, `depthScale`, `TILT`, `PERSPECTIVE`) is removed; it never looked three-dimensional.
- BUILT (uncommitted):
  - `desktop/package.json` + `package-lock.json`: `three` ^0.170.0 (lock diff is only the three entries).
  - `desktop/src/toolboxView.js`: `supports3D()` now checks for a WebGL context (was CSS 3D); `ringFor` moved here, shared by both views.
  - `desktop/src/toolboxScene.js` (new): `scenePositions(rows)`, ring radii, tilt.
  - `desktop/src/components/ToolBoxScene.jsx` (new): three.js scene. One renderer per mount; nodes rebuilt only when server data or hub state changes; labels are HTML over the canvas; drag to spin; idle spin; disposes on unmount; calls `onFail` if WebGL won't start.
  - `desktop/src/components/ToolBoxMap.jsx`: 3D uses the scene; 2D SVG is unchanged. A WebGL failure shows "3D unavailable here, showing 2D.".
  - `desktop/src/styles.css`: `.tb-scene*` rules.
  - `desktop/src/__tests__/ToolBoxMap.test.jsx`: SVG orbit tests replaced. New: shared scene positions, WebGL check, 3D fallback, 3D draws labels (renderer stubbed via `vi.mock("three")`), 2D never builds the scene.
- VERIFIED: `npx vitest run` in `desktop/`: 3 files, 34 tests pass (run in the connected Linux VM, not on the Mac host). `npx vite build --outDir /tmp/rigel-build-check` passes.
- NOT VERIFIED: the 3D scene in a real browser/WebGL context; the 2D view in the running app with the 14 live servers; the 2D/3D toggle live. jsdom has no WebGL, so the scene is only proven to mount with a stubbed renderer.
- NOTE: `vite build` into `desktop/dist` fails here (cannot delete old files without delete permission). Use `--outDir` outside the repo, or build on the Mac.
- NOTE: the JS bundle is now ~757 kB (three.js). Vite warns above 500 kB. Consider lazy-loading `ToolBoxScene` (`React.lazy`) later.
- Decisions taken (Tony did not confirm them): 3D shows servers only (no Rigel / other-agent boxes, as in mockup v4); 2D stays the flat SVG (the choice in the earlier question was not answered; default kept); down server = red node + error line; cold = neutral grey; no pulse on tool use in v1.
- Next steps: (1) run `npm install` and `npm test` on the Mac; (2) run `npm run dev`, open the Toolbox view, and check 3D in a real window (drag, toggle, labels, error line for `image-tools`, fallback); (3) decide whether Rigel and the other agent should appear in 3D; (4) save the vault mockup copy and a decision-log entry; (5) commit and push from the Mac when Tony asks.

## Toolbox view M2: built, NOT verified, live data blocked (2026-11-23 03:40)

**Branch:** `feature/rigel-toolbox-view` (from `ec50782`, the View Screens P2 branch; NOT from the speaker-verification HEAD) · **Not committed.** Commit when Tony asks.

- Mockup v2 approved by Tony: `docs/mockups/toolbox-view-m2-v2.html` (uncommitted). Earlier v1: `docs/mockups/toolbox-view-m2-v1.html`.
- Decisions (Tony): ToolBox at the centre of the map, Rigel and other agents at the edge; 2D | 3D toggle in the header; 2D opens first and the choice is remembered (localStorage `rigel.toolboxView`); 3D falls back to 2D with "3D unavailable here, showing 2D." when CSS 3D transforms are missing; 3D style is orbit with drag to rotate; read-only; current state only.
- Defaults I took, not yet confirmed by Tony: a down server stays a red node with its error line; no pulse on tool use in v1.
- BUILT (uncommitted): `desktop/src/toolboxView.js` (stateTone, supports3D, readStoredMode, storeMode, resolveMode); `desktop/src/components/ToolBoxMap.jsx`; `desktop/src/components/ToolBoxModeToggle.jsx`; `ViewArea.jsx` Toolbox branch now renders the map; `App.jsx` holds the mode and shows the toggle when the Toolbox view is active; `styles.css` `.tb-*` rules; `src/__tests__/ToolBoxMap.test.jsx` (state tones, mode fallback, remembered mode, map labels, error line, empty state, toggle).
- VERIFIED ON MAC (2026-11-23 03:21): `npm test` 19 of 19 pass (3 files); `npx vite build` passes. One test first failed on Node's built-in localStorage; fixed with an in-memory stub in `ToolBoxMap.test.jsx`.
- NOT YET VERIFIED LIVE: the map in the running app (2D/3D toggle, fallback) and the sidecar tests on the Mac (`./.venv/bin/python -m pytest -q sidecar/tests`).
- (Earlier note, superseded for tests:) the sandbox is Linux and `node_modules` has macOS binaries, so Vitest and `vite build` could not run here. Nothing in the desktop code has been run. Run `npm test` and `npx vite build` in `desktop/` on the Mac.
- 2026-11-23 03:30 DATA IN: Tony's ToolBox `/status` sample: 14 servers; each has `tools`, `state`, `last_error`. Every server was `cold` (ToolBox's idle label, starts on demand) with no errors. Tony's decision: show `cold` as its own neutral grey label, not red; red only for an error.
- BUILT: `sidecar/toolbox_client.py` `server_rows()` passes ToolBox's labels through and maps `last_error` to `error`; `status()` returns `server_rows`. Tests: `sidecar/tests/test_toolbox_status.py` (4). Map shows any server's error line; `cold` test added to `ToolBoxMap.test.jsx`.
- Sidecar tests on Mac before this change: 81 passed. Desktop: 19 passed.
- 2026-11-23 03:40 Tony's layout choice: two rings by state (running inner, cold and others outer). Mockup v3 saved and verified on disk: `docs/mockups/toolbox-view-m2-v3.html` (real 14 server names and counts, 132 tools; the running states and the one error are illustrative). v3 needs Tony's approval before the map code changes.
- 2026-11-23 03:45 v3 approved by Tony ("I like!"). Built via /cook by hand (the cook scripts need the Mac environment): spec `.cheese/specs/m2-toolbox-view.md` (approved); handoff `.cheese/cook/m2-toolbox-view.md` (next: age). Code: `ToolBoxMap.jsx` now places running/starting/stopping on the inner ring, others outer; side panel summary; hover title per server. Tests: ring and summary tests added.
- VERIFIED ON MAC (2026-11-23 03:33): `npm test` 25 of 25 pass (3 files); `npx vite build` passes; sidecar `pytest sidecar/tests` 85 passed.
- NOT YET: a browser check of the two-ring map with the 14 live servers (`npm run dev`, `http://localhost:1425/`, Toolbox view, 2D and 3D). Not committed.
- Tests on Mac after the adapter: sidecar and desktop both passed (Tony, 03:27).
- (layout issue now decided, see above) OPEN LAYOUT ISSUE: 14 servers on the one 2D ring will overlap their labels. The mockup had 7. Needs a layout decision (two rings, a list beside the map, or a scroll) before the 2D view is final.
- (superseded) BLOCKED: live server data. `App.jsx` reads `toolboxStatus.server_rows`, which the sidecar does not send yet. `sidecar/toolbox_client.py` `status()` only keeps the server count and total tools. Needed: a sample of ToolBox `/status` (`curl -s http://127.0.0.1:8795/status` on the Mac, redacted), then write the adapter that turns it into `server_rows: [{name, state, tools, error?}]`. The ToolBox source folder (`~/Codehome/ToolBox`) is not readable from this session (access denied by the auto-mode classifier).
- Git: this session needed delete permission on `/Users/tonyseneadza/Codehome/rigel` (granted by Tony, 2026-11-23 03:35). Stale lock files from earlier failed commands remain under `.git/` (`stale-*`); they can be deleted now. A stash from the speaker-verification branch was dropped after its checkpoint was reapplied here.
- Not done: vault copy of the mockups and a decision-log entry (`~/tonys-neural-vault/Rigel` is not reachable from this session).
- Next steps: (1) Tony runs `npm test` and `npx vite build` on the Mac; (2) Tony supplies the `/status` sample; (3) write the `server_rows` adapter and its sidecar test; (4) confirm the two defaults above; (5) verify on the Mac with ToolBox running and one server stopped, toggle 2D/3D, and force the 3D fallback; (6) commit when Tony asks.

---

## Speaker verification: embedding pipeline verified (2026-11-23 03:00)

- VERIFIED ON MAC: `voice/fbank.rs` matches the Wespeaker reference frontend (max abs diff 0.00013 on Tony's 4.5 s sample). Test: `cargo test voice::fbank::reference -- --ignored`.
- VERIFIED ON MAC: `voice/embedding.rs` (`SpeakerEncoder`) loads the pinned model (checksum checked first) and returns 192 numbers matching `tools/speaker_ref_check.py` (max abs diff 0.000007). Test: `cargo test voice::embedding -- --ignored`.
- Model: Wespeaker `voxceleb_ECAPA512_LM.onnx`, licence CC-BY-4.0. Attribution kept in `voice/model.rs`. Downloaded to `~/Library/Application Support/com.tonyseneadza.rigel/models/`.
- Not done: no matching logic yet wired to the listener; no enrollment flow; no threshold tuning (`DEFAULT_THRESHOLD = 0.5` still placeholder).
- Open: sidecar-to-listener profile transport. Threshold tuning needs enrolled clips plus TV-audio clips.
- Next steps: (1) decide profile transport; (2) enrollment: record 3 clips with the v12 flow, compute embeddings, store in `voice_profiles`; (3) tune threshold on your own clips and TV clips; (4) gate the listener.

---

## Speaker verification: groundwork committed, ort added (2026-11-23 02:00)

- COMMITTED `a832e9b` on `feature/speaker-verification`: voice_profiles table + helpers + tests, `speaker.rs` + six tests, mockups v11/v12, spec draft, this doc. Not pushed by the sandbox: run `git push -u origin feature/speaker-verification` on the Mac after clearing `.git/HEAD.lock` (left by an interrupted commit).
- Tony's `cargo test` (Mac): 19 passed, 0 failed, 4 ignored (live audio/TTS). The 4 dead-code warnings on `speaker.rs` are expected until the listener calls it.
- ADDED, UNCOMMITTED: `ort = "=2.0.0-rc.13"` in `desktop/src-tauri/Cargo.toml` (newest published line; 2.0 is still a release candidate, so the exact pin is intentional). Tony ran `cargo build` and `cargo test` on the Mac: all passed (2026-11-23 02:04).
- NOT DONE, blocked: model loader. Needs the ECAPA-TDNN ONNX file and its SHA-256, which the sandbox cannot download or verify. Do not write a checksum from memory.
- OPEN: sidecar-to-listener profile transport design (confirm before wiring).
- Next steps: (1) Tony supplies or approves the model source and checksum; (2) Tony builds on Mac and reports; (3) write loader + tests; (4) wire `is_enrolled_voice` into the listener only after threshold tuning plan is agreed.

---

## Speaker verification: build started (2026-11-23 01:50, branch `feature/speaker-verification` off main)

- Approved by Tony: mockups v11 (settings) and v12 (enrollment) in `docs/mockups/`, decisions in `docs/specs/speaker-verification-and-settings-DRAFT.md`. Model download OK (ECAPA-TDNN ONNX, about 83 MB, first run).
- DONE (uncommitted): `sidecar/db.py` `voice_profiles` table (new table only, no backup needed) with `save_voice_profile`, `get_voice_profile`, `delete_voice_profile`. Tests `sidecar/tests/test_db_voice_profile.py`: 8 pass, plus the 6 conversation tests (14 total).
- DONE (uncommitted): `desktop/src-tauri/src/voice/speaker.rs`: cosine, best score over enrolled vectors, `is_enrolled_voice` (fails closed with no profile). `DEFAULT_THRESHOLD = 0.5` is a PLACEHOLDER until tuned. Six unit tests. Registered in `voice/mod.rs`. NOT compiled here: run `cargo test` on the Mac.
- Note: `stt.rs` on this branch was restored to `main` (the vocabulary change lives on `feature/stt-vocabulary`, commit 0ec87f9).
- Chose to proceed with the plan as written (sidecar sends the profile to the listener). Not yet built.
- NEXT (needs the Mac for Rust builds): (1) model loader in `desktop/src-tauri` via ONNX Runtime with checksum check; (2) embedding + match against the stored profile; (3) gate the listener and approvals on the match (drop non-matching transcripts before wake word or approval); (4) enrollment UI (v12) and settings UI (v11); (5) measure false accept/reject on Tony's recorded clips, including TV, then set the default threshold.
- Open design question for step 1: the profile lives in the sidecar DB, but matching runs in the Rust listener. Plan: sidecar serves the profile to the listener at start-up and after enrollment. Confirm before building.

## Speech-to-text: vocabulary hint + term fixes (2026-11-23; committed as `0ec87f9`, merged to main via PR #3 on 2026-12-19)

- `desktop/src-tauri/src/voice/stt.rs`: Whisper initial prompt (`VOCAB_PROMPT`: Rigel, ToolBox, Codehome, Obsidian, scratch.txt, Tony Seneadza) and `fix_terms()`: exact whole-word fixes for observed mishearings ("Rigio", "Rigero", "rogeridol", "scratch.tit"). Unit tests added to the existing `tests` module.
- 2026-12-19: `fix_terms` and its two tests compiled and passed standalone in the cloud sandbox (rustc, no whisper-rs). The full crate is NOT built and the live mic is NOT tested: run `cargo test` in `desktop/src-tauri` on the Mac, then try the live mic.
- Git on this machine is blocked by stale lock files (`.git/index.lock`, `.git/HEAD.lock`). A leftover `.git/stale-index-lock-0600` was moved aside by hand. On the Mac, with no git running, delete the lock files, then create `feature/stt-vocabulary` from `origin/main` and commit this change.

## Voice approval fix: grunts must never approve (2026-11-23, branch `fix/voice-approval-noise`)

**Branch:** `fix/voice-approval-noise` (from `ec50782`) · **Not committed yet**. Commit when Tony asks.

**What happened (live, 00:24 local):** Tony asked "Use the toolbox to delete the scratch.txt file in my Rigio folder." The approval card then listened without a wake word and got four transcripts: "♪ Scenes from a house ♪ Eh.", "Here we go. Ugh.", "Goodbye, wow.", and "Mm-hmm" (no-speech probability 0.55). Tony was only grunting, but the last one was treated as "approved by voice" and scratch.txt was deleted. Tony did not click or say yes. The card never showed "click to answer".

**Cause (inferred; the log doesn't record the classifier's output):** `interpret()` in `sidecar/approvals.py` sends any unclear answer to the language model. Approvals use the same `llm_config` as the brain (saved brain: Ollama `minimax-h3-prompt-enhancer`, which the handoff describes as not a tool-use model). That model said "approve" for a grunt.

**Fix (in `sidecar/approvals.py`):**
- `_is_filler()`: grunts and hums ("mm", "hmm", "uh huh", "ugh", "huh") never reach the model and return `unclear`.
- A model "approve" is accepted only when the answer starts with a clear yes word (`_clear_yes_start`), with no negation and no hedge. Otherwise it is downgraded to `unclear`.
- Keyword "approve" and "decline" logic is unchanged. A long, clear yes still goes to the model, as before.

**Verified:**
- `sidecar/tests/test_approvals.py`: 56 pass on the Linux VM (pytest installed into `~/pytest-lib`, stdlib-only code). 14 of the new or changed tests fail on the old `HEAD` code, so they do catch this bug.
- Not run: the rest of the sidecar test suite (FastAPI and anthropic not installed here). Run `.venv/bin/python -m pytest` on the Mac before committing.
- **Not verified live.** Needs a retest with the TV muted.

**Known gaps (not fixed):**
1. A keyword yes from TV dialogue can still approve. Fixing this means gating listen-once transcripts on the speech-to-text no-speech probability in the Rust listener. That is a separate change.
2. `.claude/skills/approval-gate-validation` describes a Rust layout (`src/approval/gates.toml`, `engine.rs`) that doesn't exist in Rigel. The skill needs rewriting for the Python sidecar.
3. Speech-to-text hears "Rigel" as "Rigio" and "Rigero". Voice-pipeline work.
4. The speech threshold can stay high for minutes after a loud noise (rms spike near 00:14 raised it from 0.003 to about 0.03).

**Update 2026-11-23 00:45 local:**
- The second deletion at 00:41 was approved by Tony's click on Approve. The first request timed out without approval, which is correct. The earlier 00:24 deletion was a voice approval from a grunt, which the fix addresses.
- Added approval audit logging: `sidecar/approvals.py` logs every open, heard transcript (with its keyword decision), approval, decline and expiry with how it was answered. The sidecar writes it to `~/Library/Logs/com.tonyseneadza.rigel/approvals.log` (set up in `sidecar/app.py`). Verified with a temp file. Clicks are logged by the answer endpoint path, not yet checked live.
- Retry cap decided by Tony (00:55): three empty listens in total, then "click to answer". Changed `MAX_RELISTENS` from 3 to 2 in `desktop/src/App.jsx` (the first listen plus two re-listens). NOT tested: `vite build` and Vitest need the Mac.
- Log tip: the Python sidecar is not started by the Tauri app, so the approval audit file is the only place its decisions show up.

**Next steps:**
1. Review `git diff` on `fix/voice-approval-noise`, then run the sidecar suite on the Mac.
2. Retest with the TV muted. Create a disposable file, then ask for its deletion. Say nothing, or say "no" to decline. Expect follow-up questions, no approval, and the file kept. Watch for the bars and "click to answer", and note the result in this file.
3. Decide with Tony on gap 1 before anyone relies on voice approvals for deletes.

## ToolBox follow-up fixes + PR (2026-11-22)

**Branch:** `feature/rigel-view-screens-p2` (pushed) · **Draft PR:** https://github.com/tseneadza/rigel/pull/2 (persona + View Screens P1/P2 + these fixes; review before merging)

Found by testing "use ToolBox to delete scratch.txt in my rigel folder" in the native app:
- `a217a87` Guessed paths: every brain (including Claude Sonnet 5) targeted `~/rigel-files/` (Rigel's sandbox, seen in chat history). Fixed: `places_note()` in `tool_brain.py` (home, `~/Codehome/rigel`, sandbox), find-before-acting rule, `_missing_target` guard (no delete/move/rename for a path that doesn't exist), reply guard against "widen the allowed roots", honest reply when an outcome is repeated from history without a tool call. Tests: `sidecar/tests/test_paths.py`.
- `f3ba2fb` Rigel heard itself: a click-approved card left listen-once recording; it captured Rigel's reply. Fixed: `voice_cancel_listen_once`, drop a recording when TTS starts, transcripts carry `listen_once`, stray ones dropped.
- `dc666ae` Listening indicator: the card's bars follow the real `recording` state; after a stray sound it listens again up to 3 times, then shows "click to answer". **Not yet verified live.**

Verified live (Rigel.log): click approve and decline, spoken "Yes, approved.", click during the question (listen cancelled before it starts), click while recording (`recording dropped (listen-once cancelled)`), right file found and deleted.

Gates: 81 pytest tests, 9 Vitest tests, Vite build, and `cargo check` all clean.

Next session, start here:
1. Verify `dc666ae` with the mic. When a card appears, the bars should show only after Rigel stops speaking. Make a small sound and stay quiet: it should listen again, and after 3 empty tries show "click to answer".
2. Brain setting: Tony's saved brain is Ollama `dutchit/minimax-h3-prompt-enhancer` (a prompt rewriter, not a tool-use model; it runs no tools). Recommend Claude (key in the Keychain as `rigel-anthropic-key`).
3. Rigel's Claude model list is outdated (`claude-opus-5`, `claude-sonnet-5`, `claude-haiku-4-5`); the key can reach Opus 5.5, Sonnet 5.5, Haiku 5.5 and Fable 5.2.
4. Review and merge PR #2; then continue View Screens (open P2 items below).
5. Noise floor: the voice log often shows `noise_floor=0.00000` (seen 2026-11-22 before the restart), so the speech threshold sits at its 0.003 floor and room noise ends a listen early. Worth a look with voice-pipeline-integrity.

---

## P2 checkpoint: sidecar + history (2026-11-20)

Done (not committed yet; branch `feature/rigel-view-screens-p2`):
- `sidecar/db.py`: `conversations` table; `turns.conversation_id` added with a backfill into one default conversation; backup before the first ALTER when turns exist; helpers `start_new_conversation`, `active_conversation_id`, `list_conversations`, `conversation_turns`, `conversation_history`.
- `sidecar/app.py`: `GET/POST /api/rigel/settings/mic-wake-word` (`{enabled}` under key `mic_wake_word_enabled`, default on); `GET /api/rigel/conversations`; `POST /api/rigel/conversations/new`; `GET /api/rigel/conversations/{id}/turns`. `/chat` now passes the active conversation's earlier turns to the brain.
- History to the model (Tony's answer 1, 2026-11-20): `history` threaded through `brain.respond_with_tools`, `tool_brain.respond` (Claude and Ollama loops), and `llm_providers.claude_respond` / `ollama_respond` via `with_history`.
- `desktop/src/api.js`: client functions for mute and conversations.
- `docs/mockups/mockup-v10-new-chat.html` copied from the vault (approved).

Tests: `sidecar/tests/test_db_conversations.py`, 6 tests pass when run with a stub pytest import in the Linux VM. Pytest itself, and the LLM paths, have NOT run; FastAPI and anthropic are not installed in the VM. Run `.venv/bin/python -m pytest` on the Mac.

Not done yet:
- Desktop UI BUILT (not run): `components/ConversationControls.jsx` (mute with slash, "+" New Chat, History), `components/HistoryPanel.jsx` (read-only past chats), wired into `App.jsx`, styles appended to `styles.css`, tests in `src/__tests__/ConversationControls.test.jsx`. The Vite build and vitest could NOT run in the Linux VM (node_modules from the Mac; rollup native binary missing). Run `npx vite build` and `npm test` on the Mac.
- Rust mute BUILT (not compiled): `voice/mod.rs` `WAKE_WORD_MUTED` flag + `voice_set_wake_word_muted` command + unit test; `voice/listener.rs` skips wake-word matching when muted, after the listen-once path so approvals still work; `lib.rs` registers the command; `src/voice.js` `setWakeWordMuted`; App syncs it on launch and on toggle. Run `cargo test` in `desktop/src-tauri` on the Mac (no cargo in the Linux VM). Known gap: a recording already started before muting still finishes and is sent.
- Gates on the Mac: `npx vite build`, `npm test`, pytest.
- Commit. Git lock files from an earlier commit still need the delete approval.

## P2 ready to cook (2026-11-18)

- Spec approved: `.cheese/specs/p2-new-chat-mute.md` (status `approved`). New Chat mockup v10 approved by Tony; copy in the vault at `01 - Projects/Rigel/Mockups/mockup-v10-new-chat.html`. Decisions logged in the vault's decision log under 00 - Raw.
- Conversation storage: a `conversations` table. Voice-pipeline-integrity and intent-definition-integrity apply to mute.
- Branch `feature/rigel-view-screens-p2` created from `ad142d7`. Uncommitted work carried over: the Vitest setup, `docs/CONTINUATION.md`, `desktop/package*.json`, `desktop/vite.config.js`, and the `.cheese/` spec. Decide whether to commit these on P2 or on P1 first.
- `/cook` did not start: the Claude session that set this up has no `cook` skill registered. It is installed on the Mac at `~/.claude/skills/cook`, so run `/cook .cheese/specs/p2-new-chat-mute.md` from a Claude Code session on the Mac in `~/Codehome/rigel`. Outer loop: after each halt at round 6, run `/cook --resume <slug>`, up to 50 rounds total.

## Frontend tests: Vitest added (2026-11-18)

- Added Vitest 3 (needed for Vite 7; the AgenticOS setup uses Vitest 1, which targets Vite 5), jsdom 24, @testing-library/react 16, jest-dom 6, user-event 14. Same setup as AgenticOS `gui/desktop` otherwise.
- `desktop/vite.config.js` has a `test` block (jsdom, globals, `vitest.setup.js`). `npm test` runs `vitest run` in `desktop/`.
- First test: `src/__tests__/BrainChip.test.jsx` (6 tests): the `describeBrain` labels and the chip's checking, ready and unavailable states. All pass. `npx vite build` passes.
- Not committed. Commit when Tony asks.
- Still open for P2: New Chat mockup (none yet), then the P2 spec under `.cheese/specs/` and the outer-loop `/cook` run.

## /cook setup: outer loop, 50 rounds (2026-11-18)

- Decision: run `/cook` per phase with an outer loop capped at 50 Press rounds in total. Cook halts after 6 rounds (`halt: press-round-limit`), so each halt is followed by `/cook --resume <slug>` until the phase is green or the 50-round total is reached.
- The skill's own caps are unchanged. Per-finding correction cap: 2. Per-gate fix rounds: 2. Auto-mode Cure passes: 2.
- Done means all gates green, a clean `/age` review, and every PRD FR verified on the real path. The browser check against the approved mockup is a manual step.
- Not yet decided, needed before P2 starts: (1) a New Chat mockup (v8 covers mute only, M6); (2) adding Vitest for frontend tests (new dev dependency).
- Next: once both are answered, write `.cheese/specs/p2-new-chat-mute.md` with one acceptance criterion per FR, branch `feature/rigel-view-screens-p2` from `ad142d7`, then run the outer loop.

## P1 fix: docked orb placement (resolved)

- Added `positionCorner="docked"` (App.jsx passes it for non-chat views). CSS: `.rigel-orb[data-position="docked"]` at bottom 14px, right 18px. Brain chip stacked above it at `bottom: 190px` (M1 layout).
- Measured in the browser (Toolbox view): orb y 195–356, header ends at y 66, so no overlap. Chip y 155–180, above the orb. Hovering the orb shows the chip.
- `vite build` passes. Not committed.
- Still open: FR-31 (fallback state) and FR-32 (click chip → Settings) are deferred; M1 vs FR-9 (docked only for non-chat views) is still to confirm with Tony.
## P1 change: brain chip shows on orb hover (mockup v9 approved)

- `desktop/src/styles.css`: the brain chip is hidden (opacity 0, 0.2s fade) until `.rigel-orb` is hovered. Rule: `.stage:not(:has(.rigel-orb:hover)) .brain-chip`.
- `vite build` passes. In the browser, the chip showed on orb hover and hid when the pointer left (computed opacity 1 and 0).
- Still open: the docked orb sits at the top right, over the header (see the P1 verification note above). Layout fix needs Tony's OK.
- Not committed. Commit on `feature/rigel-view-screens` only when Tony asks.

## P1 verification (View Screens, feature/rigel-view-screens)

- Ran sidecar + Vite dev server on the Mac, checked http://localhost:1425/ in Chrome.
- Header view dropdown works: Agent Chat / Toolbox / Presentation. Switching shows the ViewArea placeholders. Console: no errors.
- Brain chip renders bottom-right with "Ollama · dutchit/minimax-h3-prompt-enhancer:latest · Local".
- BUG: docked orb (Toolbox, Presentation) sits at the top-right, overlapping the header. Cause: `.rigel-orb[data-position="bottom-right"]` uses `bottom: 160px`, which was tuned for the full-height resting layout. In docked mode `.stage` is ~277 px tall, so the offset lands at the top. Fix idea: a docked-specific bottom offset (about 14 px, aligned with the brain chip) and the chip stacked above the orb, per mockup M1. Needs Tony's OK on the layout before changing.
- Open: M1 shows the docked orb in Agent Chat, but FR-9 says docked only for non-chat views (P1 follows FR-9). FR-31 and FR-32 are not implemented.
- Verify: take a screenshot at 1140x581, select Toolbox, and check that `.rigel-orb` bottom edge is above the footer and not over the header.

## 2026-11-17: Persona + default voice

**Branch:** `claude/nifty-dirac-09rv78` · **Commit:** `329a41c` (not pushed)

### Done
- **Persona, first cut:** `sidecar/persona.md`. Colleague + mentor; mostly
  dry/witty with warmth, adaptive; challenges firmly until given a reason,
  then commits to Tony's call; wit off on errors and when Tony is
  frustrated; addresses him as Tony (default) / Boss (casual) / Sir
  (deadpan, approvals) / Sire (mock grandeur). Personality applies in
  conversation only; app handlers stay functional. Accepted as a first cut;
  refinements later.
- **Default voice:** Samantha + "warm" ffmpeg filter (`WARM_FILTER` in
  `desktop/src-tauri/src/voice/tts.rs`), chosen from
  `docs/mockups/voice/h2-warm.wav`. Falls back to plain `say` without
  ffmpeg. 12 unit tests + 2 live tests pass (speaks; interrupt stops audio).
  Documented in `docs/features/voice-pipeline.md`.

### Decided
- `persona.md` in the repo is the **master**; the Rigel second brain gets a
  **mirror**; the Settings window can **override** locally.
- Voice can't be an Ultron/James Spader imitation. Rigel's voice is an
  original one. Tony picked a female voice (Samantha, warm).

### Next up (in order)
1. **Wire persona into the sidecar:** load `sidecar/persona.md` in place of
   the hard-coded identity opening of `SYSTEM_PROMPT` in
   `sidecar/llm_providers.py`; keep the command-detection rules and
   `TOOLBOX_SYSTEM` (tool_brain.py) as separate blocks. Do NOT apply it to
   app-handler prompts (`sidecar/handlers/*.py`).
2. Mirror `persona.md` into the Rigel second brain.
3. Settings override for the persona (stored in Rigel's DB, file = default).
4. Settings toggle for the warm voice filter (currently always on, all voices).
5. Optional voice upgrade: download Ava (Premium) / Zoe (Premium) in
   System Settings → Accessibility → Spoken Content and re-sample with the
   warm chain.

### Loose ends
- Uncommitted on the branch, **not from this session:** `sidecar/brain.py`,
  `docs/features/app-handlers.md`, `docs/architecture/app-handlers.md`.
  Check what these are before committing anything else.
- Untracked voice samples in `docs/mockups/voice/` (only `h2-warm.wav` is
  committed); safe to delete.
- The `voice-pipeline-integrity` skill references files that don't exist in
  this repo (`stt_config.toml`, `rigel-voice-test` bin, `VOICE_CONFIG.md`);
  worth rewriting to match the real `src/voice/` layout.

