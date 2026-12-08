# Texas residential electric plan analyzer

A web app that prices every eligible electricity plan against a Texas shopper's own usage.
Version 1: Oncor, fixed rate, not time-of-use, not prepaid.

## The spec
- `docs/SPEC.md` is the owner's instructions, word for word. It is the primary guide. Read it
  before any non-trivial task. Never reword it.
- Where the spec leaves a choice open, state the choice you would make and let the owner decide.

## Hard rules
- **The `test` branch is the old build, not the guide.** This build starts fresh on purpose and
  follows the spec. The owner allows a look at the old build when it helps with a specific
  problem (2026-12-03). Report what it did as an option; never copy it in as the starting point.
- Work one step of the spec at a time (Steps 1 to 8, in order). At the end of each step: tests
  pass, explain what was built and why in plain words, then stop for review.
- Commit after every change the owner has approved (decided 2026-12-03): one commit per change,
  with a message that says what changed and why. A change not yet approved stays uncommitted.
  Push to GitHub (`origin`, branch `v1`) after every commit (decided 2026-12-04). The repository
  is public, so everything committed is published.
- Never read or print `.env`. Never commit `.env` or any personal usage file.
- Explain every change in plain words. The owner wants to understand each one.
- Keep it simple. No features, config or abstractions the spec does not ask for.

## Where things are
- `docs/CHANGELOG.md`: what changed and when up to 2026-12-03, rebuilt from the session transcript
  because nothing had been committed. Includes every version of the prompt and the models as diffs.
  The same history is in git, one commit per change, each marked as rebuilt.
- Label PDFs for Step 1: `/Users/sameerhaq/Documents/vua/EFLS` (outside the repo).
- `models.py`: the pydantic models and the unit rules for every value. Approved; ask before changing.
- `calculation.py`: all the bill math, including the price check the daily job reuses and
  `price_plan` (one stored plan priced for a shopper, with its disclaimers) for the API.
- `api/`: `usage.py` (reads the Smart Meter Texas report), `main.py` (FastAPI, `POST /calculate`; also
  serves the built page from `ui/dist` when it exists).
- `Dockerfile` + `.dockerignore`: the hosted web service (the API and the page in one image).
- `Dockerfile.daily_job`: the daily job as a hosted scheduled job (the job's code and a windowless
  browser for the label downloads).
- `ui/`: the React page (Vite, TypeScript, AG Grid Community). `src/App.tsx` (the form, the summary,
  the notes), `src/PlanGrid.tsx` + `src/columns.tsx` (the grid and its columns), `src/rows.ts` +
  `src/BillsDetail.tsx` (the row that opens below a clicked plan with each bill), `src/api.ts` (the
  request, and the response types that mirror `models.py`), `src/format.ts` (how values are shown).
- `db/schema.sql`: the three Postgres tables (`plans`, `plans_for_review`, `delivery_charges`).
- `daily_job/`: `ptc.py` (export + filter), `download.py` (labels), `prompt.py` + `extract.py`
  (Claude), `validate.py` (flags; structure checks; label prices against export prices), `store.py`
  (Postgres), `run_daily.py` (runs it all).
- `evals/`: `pdfs/` (the 145 labels), `read_labels.py` + `reader_prompt.py` (three readers fill in
  the model), `readings/` (their answers), `compare.py` (compares them), `expected/` (the evals:
  labels all three agree on, or the owner settled), `settled.json` (the owner's answers where the
  readers differed), `report.md` (where they differ), `run_evals.py` (Step 5: runs the pipeline's
  extraction on every eval and scores it), `runs/` (its saved answers), `results.md` (the scores;
  a run made before a field was added to the model is listed there without scores).
- `analysis/label_facts/`: one JSON per label, typed in by hand from the label.
- `analysis/efl-findings.md`: what the labels contain, and the decisions still open.
- `analysis/validation.csv`: printed vs calculated price for every label.

## Commands
- Tests: `uv run pytest` (needs `.env` with `DATABASE_URL`; uses a throwaway schema in the `_test` database)
- Rebuild the printed-vs-calculated table: `uv run python -m analysis.validate_labels`
- Run the daily job: `uv run python -m daily_job.run_daily` (calls the Anthropic API for every label and
  replaces the rows in Postgres; do not run it without the owner's say)
- Build the evals: `uv run python -m evals.read_labels` (calls the API, costs money; only asks for
  answers not already saved), then `uv run python -m evals.compare` (free; writes the evals and report)
- Score the extraction against the evals: `uv run python -m evals.run_evals claude-haiku-5-5 medium`
  (calls the API, about $0.13 a run; add `run=2` to repeat). With no arguments it only re-scores
  what is saved. Run it before changing the model, the effort or the prompt.
- One-time browser install for label downloads: `uv run playwright install chromium`
- Run the API: `uv run uvicorn api.main:app` (reads the plans from Postgres; calls nothing outside)
- Run the page: in `ui/`, `npm install` once, then `npm run dev` and open http://localhost:5173. The
  API has to be running on port 8000; the page's dev server passes `/calculate` on to it.
- UI tests: in `ui/`, `npm test`. Type-check and build: `npm run build`.
- The hosted service, on this machine: `docker build -t plan-analyzer .`, then
  `docker run -p 8000:8000 -e DATABASE_URL plan-analyzer` with `DATABASE_URL` set in the shell.
- The daily job's image: `docker build -f Dockerfile.daily_job -t plan-analyzer-daily-job .`. Running
  it runs the daily job against whatever database it is given; do not run it without the owner's say.

## Decisions so far (full text at the bottom of `docs/SPEC.md`)
- A label whose wording and arithmetic disagree fails the price check and goes to a review table.
- A label whose three printed prices are not the ones the export lists goes to the review table.
- A label that never mentions delivery charges has none added. We do what the label says.
- An unhandled case is flagged for a person; then the model, calculation and prompt are extended
  and every test, eval and validation is re-run. The extraction flags a label with `flagged`,
  `flag_reason` and `unhandled_rules`; a flagged label goes to review and is not priced.
- The aim: everything as deterministic and constrained as possible; every nuance handled in a
  structured way (a field, a calculation rule, a check in code). One issue at a time.
- An eval is a saved PDF in `evals/pdfs/` paired with its model. Evals run only against those saved
  PDFs; a live run of the daily job is never compared with them.
- Evals compare only the concrete fields (numbers, yes/no, delivery treatment, flagged, any
  unhandled rule). Free text is not graded, so there is no fourth agent. The agents are for
  building the evals only (Step 4); the daily job reads each label once.
- Label delivery numbers are for checking the label only; bills use one current Oncor rate.
- A credit that must be claimed is taken as claimed as soon as the label allows; its bill number
  is the earliest bill it can land on.
- An autopay credit records three conditions (`card_required`, `first_bill_without_autopay`,
  `paperless_required`); the bill calculation applies them. Added for Octopus, and for Energy Texas
  and Rhythm.
- Shopper defaults: on autopay, on paperless, credits claimed. Disclaimers in the UI where that
  changes a plan.
- English listings only. No label date. Cancellation fee and renewable % come from the export.
- Label downloads send the client name `Mozilla/5.0 (texas-residential-electric-plan-analyzer)`.
- Green Mountain is excluded: its label links do not work.
- Oncor's current rate is the delivery pair on the most labels; it needs 80% of them and at least 5.
- The utility whose section of a label is read comes from the plan's export row, never hard-coded.
- A plan whose label cannot be downloaded keeps its stored version if that still passes the checks
  against today's export row (2026-12-04). It keeps the date its label was read, and is also listed
  in `plans_for_review` with the download error. No limit on how many days. Kept labels do not
  count towards Oncor's current rate.
- Every table has `record_create_timestamp` (when the row was inserted; every run inserts all rows
  again). `plans_for_review.kept_in_plans` is true when the plan is also in `plans` from an earlier
  day's reading of its label.
- `plans_for_review` is never emptied (2026-12-04): each run adds its rows. The latest run's rows
  are the ones with the same `record_create_timestamp` as the rows in `plans`. `plans` and
  `delivery_charges` hold the latest run only.
- The API (2026-12-04): the utility comes from the meter id in the shopper's usage file, not an
  address; a file that is not an Oncor meter's is refused with a message saying version 1 is Oncor
  only. A plan's bills are whole billing periods from the file: bill 1 is the period the start
  date falls in, moved forward by whole years, and an N-month term is N bills. The shopper is
  always priced paying by card. Disclaimers are written by code with fixed wording.
- No wording check in version 1 (decided 2026-12-04): checking each rule's `label_wording` against
  the PDF's text was built, then taken out the same day. It can be added later; the code is in
  commit `633e21d`.
- Octopus Octo Simple 14 stays in review (its English listing links to the Spanish label), and
  `kept_in_plans` stays as it is (decided 2026-12-04).
- Hosting (2026-12-04; the spec does not cover it): the app is for anyone to use. Database on Neon's
  free plan; the API and the page as one Render web service (free while testing, the paid always-on
  plan before the link is shared); the daily job as a Render cron job, with one trial run first and
  the owner's computer as the fallback. No call limit and no own web address in version 1. Only the
  owner creates accounts and enters secrets; Claude never sees them.
- Where it runs (2026-12-05): the site is https://texas-residential-electric-plan-analyzer.onrender.com/
  (a Render web service on the paid always-on plan, built from `Dockerfile`, branch `v1`). The daily
  job is a Render cron job (built from `Dockerfile.daily_job`) that runs at 11:00 UTC every day and
  writes to the Neon database. A push to `v1` may rebuild both. The owner's local `.env` and local
  database are for development and tests only.

## Open, waiting for the owner
- Recording a person's review decision is left out of version 1 (decided 2026-12-04): review is
  manual, and a handled edge case stops appearing in `plans_for_review` by itself.

## Progress
- Step 1 (analyze the labels, write the calculation logic): done. 144 of 145 labels match their
  printed prices; Spark Sure Saver 12 is the one held for review.
- Step 2 (pydantic models, then Postgres schema): done. Models approved; the three tables exist in the
  `plan_analyzer` database (empty until the first real run of the daily job).
- Step 3 (extraction pipeline): built and tested with the API faked; one real label has gone
  through extraction and the price check. 144 of today's 145 labels download. Under review with
  the owner (see the open items above).
- Step 4 (evals): all 145 labels read by three readers (Fable 5.2, Opus 5.5, Sonnet 5.5) for $13.55.
  The Octopus autopay rule got two fields on the autopay credit; the 15 labels with an autopay
  credit were read again ($2.04) and all readers agree on them. 140 labels agree on every concrete
  field; the owner settled the other 5 (`evals/settled.json`). All 145 are evals in
  `evals/expected/`, none flagged. The calculation reproduces the printed prices of 144; Spark Sure
  Saver 12 is the known exception. No reader differs from another, or from the Step 1 values, on
  any number.
- Step 5 (run the extraction against the evals): done. The pipeline uses Haiku 5.5 at medium effort.
  With the final prompt it got all 145 evals right in three runs in a row ($0.13 a run). Four
  prompt gaps were found and fixed on the way (`evals/results.md` keeps every run). Sonnet 5.5 got
  144 of 145 with the first prompt for $1.65; Opus 5.5 was not needed.
- 2026-12-04, `paperless_required` added to the autopay credit: the 15 labels with an autopay
  credit were read again by the three readers ($1.97), all agree (true on the ten Energy Texas and
  Rhythm labels). Haiku 5.5 then got 145, 145 and 144 of 145 ($0.37); the miss was Budget Power
  Prime 12 (0029) flagged once, not an Energy Texas or Rhythm label.
- Step 6 (first full run of the daily job, 2026-12-03 evening): 145 plans in the export, 121 stored,
  24 for review, in 20 minutes. 20 of the 24 were Reliant, Direct Energy, Cirro and Discount Power,
  whose sites were down for maintenance during the run; the job needs running again when they are
  back. The other 4: Octopus Octo Simple 14 (link opens the Spanish label), GoodEnergy 24 (label
  prices differ from the export's), Spark Sure Saver 12 (price check), Energy Texas No Bull 12
  (flagged by the extraction).
- 2026-12-04, prompt: a sentence that sums up the price and names fewer charges than the label's
  list is not a reason to flag (Budget Power Prime 12). Haiku 5.5 then got 145 of 145 in three runs
  in a row ($0.37). Prompt id `1136225e`.
- Second full run of the daily job (2026-12-04 morning, after the two changes above): 145 plans in
  the export, 140 stored, 5 for review, in about 15 minutes. All 20 plans from the four sites that
  were down are stored, and so are all ten Energy Texas and Rhythm plans (none flagged). The 5 for
  review: Spark Sure Saver 12 (price check); GoodEnergy 24, SmartGreen 9 and SmartGreen 24 (label
  prices differ from the export's); Octopus Octo Simple 14 (the link does not open a label). No
  download failed for a stored plan, so the keep-the-stored-plan rule has not yet been used for real.
- Step 7 (the calculation API): built. `POST /calculate` takes the usage file and a start date and
  returns every stored plan priced on that usage (each bill, total, monthly average, price per
  kWh, disclaimers). 128 tests pass, including Reliant Power On 7 priced by hand. Checked once
  against the real database and the owner's own file: 140 plans in 0.3 seconds. Under review.
- Step 8 (the UI): built. One row per plan in a sortable, filterable grid. Clicking a plan opens a
  row below it with each bill of the term (the owner asked for this on 2026-12-04).
  A "Things to know" column holds each plan's disclaimers; notes above the grid give the
  assumptions and say Green Mountain is not included. 20 UI tests pass, and the page was used in a browser against the real API with the owner's file
  (140 plans). Choices made by Claude, open to change: AG Grid Community; opens sorted by monthly
  average, lowest first; provider and plan name stay in view when scrolling sideways.
- Hosting, step 1 of 5 (2026-12-04): the API serves the built page, and a `Dockerfile` builds the
  one web service. 130 Python tests pass. The image was built and run on the owner's machine: the
  page loads and a calculation with the owner's file returns 140 plans. Under review. Next: the
  Neon database, the Render service, the daily job as a cron job, then the schedule.
- Hosting, step 2 of 5 (2026-12-05): the Neon database (AWS US East 2, Ohio) has the three tables
  and a copy of the latest local run (140 plans, 5 for review, the delivery rate). The web service's
  Docker image, run on the owner's machine against Neon, returned the same 140 priced plans as the
  local database. The local `.env` still points at the local database; the Neon address is in no
  file. Neon's tool (`npx neon@latest`) is signed in on the owner's machine. Next: the Render
  service, in Ohio.
- Hosting, step 3 of 5 (2026-12-05): the Render web service is live on the free plan at
  https://texas-residential-electric-plan-analyzer.onrender.com/ (the page at `/`, the API at
  `/calculate`). Checked with a made-up report: page, calculation (140 plans, same answers as
  local), the not-Oncor refusal, HTTPS. Render compresses the script, so no compression was added.
  The service has `DATABASE_URL` only. Next: the daily job as a Render cron job, then the schedule.
  Before the link is shared: move the service to the paid always-on plan.
- Hosting, step 4 of 5, first part (2026-12-05): `Dockerfile.daily_job` built and tested on the
  owner's machine with no Anthropic call and no database write. In the container, 128 of the day's
  146 label links downloaded; the 18 failures also fail outside it (AP Gas & Electric refusing,
  the Just Energy / Tara / Amigo label sites down, Octopus Octo Simple 14). It used 471 MB of a
  512 MB limit, so the hosted job needs a larger size. Still to do: the owner creates the Render
  cron job; one trial run with the owner's say; then the schedule.
- Hosting, step 4 of 5, the trial run (2026-12-05 evening): the Render cron job ran once, started
  by the owner, in 38 minutes: 146 plans in the export, 143 stored on Neon, 20 review rows. Render
  downloaded the same 128 labels as the owner's machine that day and failed on the same 18, so no
  site refused Render in particular. The keep-the-stored-plan rule was used for real for the first
  time: 17 plans kept from the 2026-12-04 reading. The other 3 for review: Octopus Octo Simple 14,
  GoodEnergy 24, Spark Sure Saver 12. Left: the owner sets the real schedule, and moves the web
  service to the paid plan before sharing the link.
- Hosting, step 5 of 5 (2026-12-05 evening): the owner turned the daily schedule on (11:00 UTC) and
  moved the web service to the paid plan. First scheduled run due 2026-12-06 morning; not yet
  confirmed.
- 2026-12-06, the first scheduled run: ran by itself at 5:00 am Central, results written 5:41 am.
  146 in the export, 143 stored (121 read that morning, 22 kept), 25 review rows. Kept: the same 17
  as the evening before, plus Reliant's 5 (their links opened a page that was not a label during
  the run; a Reliant label downloaded normally from the owner's machine four hours later). If
  Reliant fails again at that hour, propose a later run time. AP Gas & Electric still answers 403
  and the Just Energy / Tara / Amigo label sites are still down.

