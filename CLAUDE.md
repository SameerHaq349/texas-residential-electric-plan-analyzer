# Texas electricity plan analyzer

Finds the electricity plan that costs a Texas resident the least over their chosen timeframe,
based on their actual Smart Meter Texas usage. Customer-first. v1: Oncor, fixed-rate only.

**Read `docs/PROJECT_CONTEXT.md` before any non-trivial task.** It has the market background,
the pricing model, what real labels look like, the pipeline design and the decisions log.

## Layout
- `pipeline/`: daily batch job. ptc (PTC export) -> efl_download (+ browser.py, for labels that are
  web pages) -> extract (+ prompt.py, quotes.py) ->
  tdu -> validate -> store. `run_daily.py` runs it all.
- `calculation.py`: all bill math. Real bill (`bill_for_period`, `total_cost`) and label method
  (`label_bill`, used only by validation).
- `models.py`: `ExtractedPlan` is the only schema the LLM sees. `Plan` is the stored row.
- `schema.sql`: Postgres. Rule details live in the `extracted` JSONB column.
- `usage.py` (SMT export -> billing periods), `ranking.py` (price and sort stored plans),
  `api.py` (FastAPI: `/api/status`, `/api/rank`), `frontend/` (React page): the customer side.
- `Dockerfile` (web), `Dockerfile.job` (daily job), `docker-compose.yml`, `render.yaml`,
  `docs/DEPLOY.md`: ready for hosting, not deployed.
- `evals/`: hand-labelled labels (`labels/`, `truth/`) and `run_eval.py`, which measures extraction
  field by field. Run it after changing `pipeline/prompt.py` or the model.
- `tests/`: pytest. DB tests use the throwaway `plan_analyzer_test` database (see `tests/conftest.py`).
  `tests/test_e2e.py` drives the built page in a real browser. `frontend/src/*.test.ts(x)`: Vitest.

## Conventions
- Prices compared in cents per kWh; dollar amounts in dollars.
- `bill_credit_amount`, `min_usage_fee_amount`, `processing_fee_amount` return positive amounts
  (credit is subtracted). `autopay_adjustment` and `term_wide_amount` are signed.
- `months_passed`: 0 = first bill. Credit `from_kwh` is an inclusive minimum. Energy tiers start at 0,
  are contiguous, and the last has `to_kwh = None`.
- The EFL is the authority when internally consistent. PTC names/summaries are hints only.

## Decisions (ask before changing)
- Daily full re-pull, delete + reinsert in one transaction. No carry-forward of old plans, no
  fallback to old TDU values: a missing plan beats a stale one.
- TDU resolution and validation are deterministic code, not LLM calls.
- v1 real-bill assumptions: autopay on, paperless on, claim-required credits claimed, processing
  fee always applied.
- Real bills use the delivery charges each plan's own label prints (Octopus: 6.97¢), not one
  common rate. A label that differs from the common pair gets a warning.
- Green Mountain is excluded (`EXCLUDED_PROVIDERS` in `pipeline/ptc.py`): its label links don't
  open. The page's footer says so; keep the two in step.
- Don't change `models.py`, `schema.sql` or `pipeline/prompt.py` without asking first.

## Working rules
- Use plan mode for anything beyond a small fix; wait for approval before editing.
- Run `pytest` after every change (and `npm test` after frontend changes). Don't report a task done
  while tests fail.
- New behavior gets a test. Use real label examples from PROJECT_CONTEXT.md where possible.
- Explain what changed and why in plain terms. I want to understand every change, not just get it.
- Keep it simple: v1 first. Don't add abstractions, config or features I didn't ask for.
- Never read or print `.env`. Never commit `.env`, `data/`, or any personal usage files.
- Python 3.12+, type hints, snake_case, pydantic v2, psycopg 3, FastAPI.
- Frontend: React + TypeScript (strict), plain CSS, no component library.
- The usage file is never stored or logged, anywhere. The API only reads the database.

## Commands
- Tests: `npm test` and `npm run build` in `frontend/`, then `pytest` (the browser test needs the build)
- Run the pipeline: `python run_daily.py`
- Run the app: `npm run build` in `frontend/`, then `uvicorn --factory api:from_env` (http://127.0.0.1:8000)
- Containers: `docker compose up --build`; `docker compose run --rm job` (one pipeline run, calls Claude)
- Eval: `python evals/run_eval.py --check-truth` (free), `python evals/run_eval.py` (uses the API)
- DB: `psql -U postgres plan_analyzer`
