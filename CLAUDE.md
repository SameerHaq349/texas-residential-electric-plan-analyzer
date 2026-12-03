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
- `calculation.py`: all the bill math. Its classes are Step 1 placeholders until Step 2's models.
- `analysis/label_facts/`: one JSON per label, typed in by hand from the label.
- `analysis/efl-findings.md`: what the labels contain, and the decisions still open.
- `analysis/validation.csv`: printed vs calculated price for every label.

## Commands
- Tests: `uv run pytest`
- Rebuild the printed-vs-calculated table: `uv run python -m analysis.validate_labels`

## Progress
- Step 1 (analyze the labels, write the calculation logic): done, waiting for the owner's review.
  145 of 145 labels match their printed prices.
- Step 2 (pydantic models, then Postgres schema): not started. Starts with a proposal for the
  owner to approve.
