# Texas residential electric plan analyzer

A web app that prices every eligible electricity plan against a Texas shopper's own usage.
Version 1: Oncor, fixed rate, not time-of-use, not prepaid.

## The spec
- `docs/SPEC.md` is the owner's instructions, word for word. It is the primary guide. Read it
  before any non-trivial task. Never reword it.
- Where the spec leaves a choice open, state the choice you would make and let the owner decide.

## Hard rules
- **Never look at the `test` branch.** Not its code, models, prompt, notes or eval files. This
  build starts fresh on purpose. What labels contain is worked out from the labels themselves.
- Work one step of the spec at a time (Steps 1 to 8, in order). At the end of each step: tests
  pass, explain what was built and why in plain words, then stop for review.
- Commit only when told to.
- Never read or print `.env`. Never commit `.env` or any personal usage file.
- Explain every change in plain words. The owner wants to understand each one.
- Keep it simple. No features, config or abstractions the spec does not ask for.

## Where things are
- Label PDFs for Step 1: `/Users/sameerhaq/Documents/vua/EFLS` (outside the repo).
- `analysis/`: Step 1 working files (what each label says, printed vs calculated prices).

## Progress
- Step 1 (analyze the labels, write the calculation logic): in progress.
