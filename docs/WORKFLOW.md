# Documentation Workflow

Every piece of work in Rigel starts with a document made from the right template. The document is kept up to date as the details are worked out, and it is the record of what was decided and verified.

## Step 1: Pick the template

| You are doing... | Template | Lives in |
|------------------|----------|----------|
| Deciding what to build and why | [TEMPLATE-PRD.md](TEMPLATE-PRD.md) | `docs/prd/` |
| Learning something before choosing an approach | [TEMPLATE-RESEARCH.md](TEMPLATE-RESEARCH.md) | `docs/research/` |
| Chasing a bug or unexpected behavior | [TEMPLATE-DEBUG.md](TEMPLATE-DEBUG.md) | `docs/debug/` |
| Building a user-facing feature | [TEMPLATE-FEATURE.md](TEMPLATE-FEATURE.md) | `docs/features/` |
| Designing any new screen or UI | [TEMPLATE-MOCKUP.md](TEMPLATE-MOCKUP.md) | `docs/mockups/` + vault `Mockups/` |
| Writing or changing a prompt or persona | [TEMPLATE-PROMPT.md](TEMPLATE-PROMPT.md) | `docs/prompts/` |

Other templates in `docs/` cover API endpoints, components, architecture, database schema, command intents, setup, and troubleshooting. Use them as they are listed in [README.md](README.md).

## Step 2: Create the document before the work

1. Copy the template to its location with a descriptive name, for example `docs/debug/voice-stop-word.md`.
2. Fill the header (status, date, owner) and the sections you know now.
3. Put `[TBD]` in sections you do not know yet. Do not delete them.
4. Only then start the work.

## Step 3: Keep it current

- Update the document as facts arrive. Record evidence, not guesses.
- Change the status line when it changes.
- Log decisions in the decision log table, with the date and who decided.

## Step 4: Close it out

- PRD: status becomes Approved, then Shipped, with a link to the feature doc.
- Debug: fixed only after the same real-path reproduction passes again. Record both results.
- Mockup: record Tony's answer the same day in the vault decision log.
- Research: link the document it feeds into.

## Which template when more than one fits

1. If nothing is built yet, start with the PRD. A research doc can come before it.
2. A bug in existing behavior is a Debug doc, even if the fix changes a feature.
3. A new screen always needs a Mockup first, then a PRD or Feature doc.

## Open question

Whether small fixes (a one-line typo, a version bump) also need a document is still open. Until Tony decides, use a Debug doc for any bug that needed investigation, and skip documents for trivial edits.
