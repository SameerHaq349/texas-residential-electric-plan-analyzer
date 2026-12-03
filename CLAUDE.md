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
- `models.py`: the pydantic models and the unit rules for every value. Approved; ask before changing.
- `calculation.py`: all the bill math, including the price check the daily job reuses.
- `db/schema.sql`: the three Postgres tables (`plans`, `plans_for_review`, `delivery_charges`).
- `daily_job/`: `ptc.py` (export + filter), `download.py` (labels), `prompt.py` + `extract.py`
  (Claude), `validate.py` (structure checks), `store.py` (Postgres), `run_daily.py` (runs it all).
- `analysis/label_facts/`: one JSON per label, typed in by hand from the label.
- `analysis/efl-findings.md`: what the labels contain, and the decisions still open.
- `analysis/validation.csv`: printed vs calculated price for every label.

## Commands
- Tests: `uv run pytest` (needs `.env` with `DATABASE_URL`; uses a throwaway schema in the `_test` database)
- Rebuild the printed-vs-calculated table: `uv run python -m analysis.validate_labels`
- Run the daily job: `uv run python -m daily_job.run_daily` (calls the Anthropic API for every label and
  replaces the rows in Postgres; do not run it without the owner's say)
- One-time browser install for label downloads: `uv run playwright install chromium`

## Decisions so far (full text at the bottom of `docs/SPEC.md`)
- A label whose wording and arithmetic disagree fails the price check and goes to a review table.
- Label delivery numbers are for checking the label only; bills use one current Oncor rate.
- Shopper defaults: on autopay, credits claimed. Disclaimers in the UI where that changes a plan.
- English listings only. No label date. Cancellation fee and renewable % come from the export.

## Open, waiting for the owner
- Label links the site refuses (HTTP 401/403): today the job records a download failure for review
  and does not retry. About 24 of 150 plans are affected. Until the owner decides otherwise, do not
  change how the job identifies itself to get past a refusal.

## Progress
- Step 1 (analyze the labels, write the calculation logic): done. 144 of 145 labels match their
  printed prices; Spark Sure Saver 12 is the one held for review.
- Step 2 (pydantic models, then Postgres schema): models approved, schema and storage code written
  and tested. The tables are not yet created in the real `plan_analyzer` database: it still holds
  tables from the earlier build, and dropping them needs the owner's OK.
- Step 3 (extraction pipeline): built and tested with the API faked; one real label has gone
  through extraction and the price check. Waiting for the owner's review.
