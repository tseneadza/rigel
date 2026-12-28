# Feature: App control primitives (typing, shortcuts, clicks, scroll)

Status: built on `feature/app-control-primitives`, tested with fake osascript only. Not run on a Mac. Plan runner, plan card and any approval change are NOT built; they wait for Tony (feature note in the vault: "Rigel App Control by Voice - Feature").

## What is added
| Spoken request | Action | What runs on macOS |
|---|---|---|
| "type milk, eggs in TextEdit" / "type hello" (front app) | `type_text` | focus app, confirm it is frontmost, `keystroke` |
| "press command s", "press enter", "press cmd shift z" | `press_keys` | same, `keystroke` or `key code` with modifiers |
| "click the Save button in TextEdit" | `click_button` | `click button "Save" of front window` |
| "scroll down 4" | `scroll` | N arrow-key presses (`key code 125` etc.), capped at 30 |

## Rules
- Every one needs an approval card. `executor.is_whitelisted` returns False for these actions, whatever the whitelist says.
- Each action focuses the app and checks it is frontmost before sending keys; otherwise it returns an error and sends nothing.
- Text up to 500 characters. Key names limited to one character or a named key.
- Scroll is arrow-key steps, not a true wheel scroll. Arrows move the cursor in text fields.
- Needs Accessibility and Automation permission for Rigel on macOS.

## Code
- `sidecar/handlers/app_controls.py`: script builders and runners.
- `sidecar/executor.py`: preview, gate, dispatch (`APP_CONTROL_ACTIONS`).
- `sidecar/app_control_intents.py`: phrases to commands, no model. Hooked in `brain.respond` before the provider.
- `desktop/src/components/CommandApproval.jsx`: readable card text (needs desktop rebuild).
- Tests: `sidecar/tests/test_app_controls.py` (23).
