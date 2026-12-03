# texas-residential-electric-plan-analyzer

Finds the electricity plan that costs a Texas resident the least over their chosen timeframe, based on
their actual Smart Meter Texas usage. v1 covers Oncor, fixed-rate plans only.

A daily pipeline pulls every plan from Power to Choose, reads each plan's Electricity Facts Label (EFL)
with Claude, checks the result against the label's own printed prices, and stores the plans that pass
in Postgres. See [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) for the market background, the
pricing model and the design decisions.

## Layout

| Path | What it is |
|---|---|
| `run_daily.py` | Runs the daily pipeline end to end |
| `pipeline/` | Pipeline steps: `ptc` → `efl_download` (+ `browser`) → `extract` (+ `prompt`, `quotes`) → `tdu` → `validate` → `store` |
| `calculation.py` | All bill math |
| `models.py` | Pydantic models (`ExtractedPlan` is what the LLM fills in; `Plan` is the stored row) |
| `schema.sql` | Postgres tables |
| `api.py` | The API the web page calls: upload usage, pick a timeframe, get plans ranked as JSON |
| `frontend/` | The web page (React, TypeScript, Vite) |
| `usage.py` | Reads a Smart Meter Texas export and picks the billing periods for a timeframe |
| `ranking.py` | Prices every stored plan against the customer's usage and sorts by total cost |
| `evals/` | Hand-labelled labels and a script that measures extraction accuracy field by field |
| `tests/` | pytest suite, including a browser test of the page and API together |
| `Dockerfile`, `Dockerfile.job`, `docker-compose.yml`, `render.yaml` | Containers for the web service and the daily job, and the hosted setup. See [docs/DEPLOY.md](docs/DEPLOY.md) |

## Setup

Requires Python 3.12+, Node 22+ and Postgres.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium   # one-time: the headless browser for labels that are web pages
(cd frontend && npm install)

createdb -U postgres plan_analyzer
psql -U postgres plan_analyzer -f schema.sql
```

Create a `.env` file in the repo root (it is git-ignored) with:

```
DATABASE_URL=postgresql://postgres:PASSWORD@localhost:5432/plan_analyzer
ANTHROPIC_API_KEY=...
```

## Run the pipeline

```sh
python run_daily.py
```

Downloaded EFL PDFs are saved under `data/efls/<date>/` (git-ignored). Each run sends about 150
labels to the Claude API and logs the tokens used and the approximate cost (about $3 a run in
December 2026). A run takes about 10 minutes.

Most labels are PDF links. A few providers link to a web page instead; those are opened in a
headless browser, which takes the PDF the page loads or prints the page to PDF.

## Run the app

```sh
(cd frontend && npm run build)             # build the page once, and again after changing it
uvicorn --factory api:from_env             # the API, which also serves the built page
```

Then open http://127.0.0.1:8000. Upload your Smart Meter Texas monthly billing export (the Excel
file it gives you, or a CSV with the same columns; at least 12 billing periods), pick a start date
and a number of months, and the page ranks every stored plan by what it would cost you. The page
needs plans in the database, so run the pipeline first.

The file is sent to the API, read in memory for that one request, and never saved or logged.
Requests only read stored plans; they never call Claude.

While working on the page, run `uvicorn --factory api:from_env --reload` and, in another terminal,
`npm run dev` in `frontend/`. The dev page at http://localhost:5173 forwards `/api` to the API.

## Tests

```sh
(cd frontend && npm test && npm run build)   # the page's own tests, then build it
pytest                                       # everything else, including the browser test of the built page
```

The database tests wipe their tables, so they use a separate throwaway database. Create it once:

```sh
createdb -U postgres plan_analyzer_test
psql -U postgres plan_analyzer_test -f schema.sql
```

`tests/conftest.py` points the tests at `plan_analyzer_test` on the same server as `DATABASE_URL`
(or at `TEST_DATABASE_URL` if you set it) and refuses to run against the real database.

## Eval: is extraction reading labels correctly?

The pipeline's price check only sees errors that move a label's three printed prices. A wrong credit
threshold, a missed minimum usage fee or an invented processing fee can pass it. `evals/` measures
those directly: 30 labels in `evals/labels/`, each with the correct answer in `evals/truth/`.

```sh
python evals/run_eval.py --check-truth   # free: checks the truth files against the labels' printed prices
python evals/run_eval.py                 # re-extracts all 30 with the API and reports accuracy per field (about $0.70)
```

Run the second one after any change to `pipeline/prompt.py` or the model. The truth files were
written by Claude from each PDF and have not yet been checked by a person.
