# Debug: [Short Symptom]

> A debug session record. Use for any bug you are actively chasing. When fixed, keep this doc and add the fix; it becomes history.
> Status: Investigating | Fixed (verified on real path) | Not reproduced | Blocked
> Date opened: YYYY-MM-DD · Reported by: [name] · Area: [desktop | sidecar | voice | globe | other]

## Symptom
What the user sees, in their words. Include the exact error text if any.

## Reproduction
Steps on the **real failing path** (the Mac app, the real sidecar, the real voice input where it applies).
1. [step]
2. [step]
Reproduced? yes / no. Reproduction command or script: [path]

Reproduction is required before a fix is claimed. A fix counts only after the same steps pass again.

## Environment
- Build / commit: [sha]
- Sidecar version and port: [ ]
- OS and app build: [ ]
- Scratch DB or real DB: [ ] (use a scratch RIGEL_DB for tests, not the user's real DB)

## Evidence Log
Each entry is a fact with its source. Do not write a guess here.
| Time | What was observed | Source (log line, command output, screenshot) |
|------|-------------------|-----------------------------------------------|
| | | |

## Hypotheses
| # | Hypothesis | Test that would confirm or rule it out | Result |
|---|------------|-----------------------------------------|--------|
| H1 | | | confirmed / ruled out |

## Root Cause
Once confirmed, state the cause and the line or module (`file_path:line`).

## Fix
What changed, on which branch and commit. Why this fix and not a wider one.

## Verification
- Before fix: [observed result on real path]
- After fix: [observed result on the same real path]
- Tests run: [names and results], or "not run because ..."
- Verified on: [Mac / Linux container / mocked only]

## Open Items
- [ ] [follow-up, or "none"]
