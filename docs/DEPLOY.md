# Deploying

Nothing is deployed yet. This is the checklist for the day it is. The containers below have been
built and run on a laptop (December 2026); the Render steps have not been tried.

## What runs where

| Piece | What it is | File |
|---|---|---|
| Database | Postgres with the two tables in `schema.sql` | `schema.sql` |
| Web service | The API (`api.py`), which also serves the built React page | `Dockerfile` |
| Daily job | `python run_daily.py`, with Chromium for labels that are web pages | `Dockerfile.job` |

`docker-compose.yml` runs all three locally. `render.yaml` describes them for Render.

## Try the containers locally

```sh
docker compose up --build          # database + page at http://127.0.0.1:8000 (no plans yet)
docker compose run --rm job        # one run of the daily job: about 11 minutes and $3
```

## Secrets

| Name | Used by | Where it lives |
|---|---|---|
| `ANTHROPIC_API_KEY` | the daily job only | the host's secret settings |
| `DATABASE_URL` | job (read and write), web service (read only) | the host's secret settings |

Neither is in an image: `.dockerignore` keeps `.env` and `data/` out.

## Steps (Render)

1. Create the account and add billing. Rough monthly cost: database about $6, web service $7, the
   job a few dollars, plus about $95 of Claude usage at $3.10 a run. Check Render's pricing page.
2. Get the code to Render, one of:
   - push the repo to GitHub and create a Blueprint from `render.yaml`; or
   - build the two images here, push them to a container registry, and point each service at its
     image (`runtime: image`). This needs no commit.
3. Load the tables once: `psql "<external database URL>" -f schema.sql`.
4. Create a read-only user for the web service, so only the job can change plans:
   ```sql
   CREATE ROLE plan_api LOGIN PASSWORD '<a long random password>';
   GRANT CONNECT ON DATABASE plan_analyzer TO plan_api;
   GRANT USAGE ON SCHEMA public TO plan_api;
   GRANT SELECT ON plans, extraction_failures TO plan_api;
   ```
   Set the web service's `DATABASE_URL` to this user's URL.
5. Enter `ANTHROPIC_API_KEY` on the job. Run the job once by hand and read its log: it ends with
   "Run complete: N plans in export -> ... passed, ... flagged, ... failed".
6. Open the web service's address, upload a usage file, and check the ranking against a local run.
7. Turn on the job's schedule and Render's failure notifications. A failed run exits with code 1
   and leaves the previous day's plans in place.

## Before telling anyone the address

- The web service must sit behind the host's proxy (it does on Render). `Dockerfile` starts it
  with `--proxy-headers` so the per-address rate limit sees the visitor's address, not the proxy's.
  Check with two different connections that one hitting the limit does not block the other.
- The rate limit is counted in memory, per web instance. Keep one instance, or move the counter to
  a shared store before adding a second.
- Confirm HTTPS is forced (Render does this by default).
- Consider a Content-Security-Policy header. The page loads only its own script and stylesheet.

## What is not set up

- No domain name.
- No monitoring beyond the host's own logs and failure emails.
- `extraction_failures` grows by a few rows a day and is never pruned.
