"""The calculation API.

    uv run uvicorn api.main:app

One endpoint, POST /calculate. It takes the shopper's Smart Meter Texas report and the day their
new plan would start, prices every stored plan on that usage, and returns the results for the UI.

The shopper is assumed to be on autopay and paperless billing, to pay by card and to claim every
credit (decided 2026-12-02 to 2026-12-04; see docs/SPEC.md). Each plan's disclaimers say where that
matters. Nothing from the report is stored or logged.

When the page has been built (`npm run build` in ui/ makes ui/dist), the API also serves it, so the
page and /calculate share one address. That is how the hosted service runs. While developing, the
page comes from Vite's own server instead (see ui/vite.config.ts).
"""

import os
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

from api.usage import UsageFileError, read_usage_file
from calculation import price_plan
from daily_job.store import load_delivery_charges, load_plans
from models import CalculationResponse, Shopper

load_dotenv()
app = FastAPI(title="Texas residential electric plan analyzer")

PAGE_DIR = Path(__file__).parent.parent / "ui" / "dist"

# A year of billing periods is about 1 kB. Anything far bigger is not the report.
MAX_FILE_BYTES = 100_000


def database() -> Iterator[psycopg.Connection]:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        yield conn


@app.post("/calculate")
def calculate(
    usage_file: UploadFile,
    start_date: date = Form(),
    conn: psycopg.Connection = Depends(database),
) -> CalculationResponse:
    data = usage_file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(400, "The file is too big to be a Smart Meter Texas monthly report.")
    try:
        utility, periods = read_usage_file(data)
    except UsageFileError as error:
        raise HTTPException(400, str(error)) from None

    plans = [plan for plan in load_plans(conn) if plan.utility == utility]
    delivery = load_delivery_charges(conn, utility)
    if not plans or delivery is None:
        raise HTTPException(503, "No plans are stored yet. The daily job has to run first.")

    latest_run = max(plan.extracted_at for plan in plans)
    shopper = Shopper()
    return CalculationResponse(
        utility=utility,
        delivery_charges=delivery,
        start_date=start_date,
        usage=periods,
        plans=[price_plan(plan, delivery, periods, start_date, shopper, latest_run) for plan in plans],
    )


def serve_page(app: FastAPI, page_dir: Path) -> None:
    """Serve the built page at the site's address, if it has been built. This goes after every API
    route, because it answers any address the routes above it have not claimed."""
    if page_dir.is_dir():
        app.mount("/", StaticFiles(directory=page_dir, html=True), name="page")


serve_page(app, PAGE_DIR)
