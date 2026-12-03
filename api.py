"""The API behind the web page: upload your Smart Meter Texas usage, pick a timeframe, get every
stored plan priced and ranked by total cost.

    uvicorn --factory api:from_env --reload      (the React dev server forwards /api here)

Privacy rule: the usage file is read from the request in memory and is never saved or logged.
Nothing here writes to the database or calls Claude; requests only read what the daily job stored.
"""

import io
import os
import zipfile
from datetime import date, datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from ranking import RankedPlan, describe_rules, load_plans, rank
from usage import BillingPeriod, UsageError, parse_smt_file, periods_for_timeframe

MAX_MONTHS = 60                    # the longest contract term on Power to Choose
MAX_UPLOAD_BYTES = 1_000_000       # a real export is about 20 KB
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + 10_000   # the file plus the form's other fields
MAX_UNPACKED_BYTES = 20_000_000    # an .xlsx is a zip; a tiny one can claim to unpack to gigabytes
RANK_RATE_LIMIT = "20/minute"      # per IP address
UI_DIR = Path(__file__).parent / "frontend" / "dist"


class Status(BaseModel):
    plan_count: int
    updated: datetime | None
    max_months: int


class BillOut(BaseModel):
    start: date
    end: date
    kwh: float
    cost: float


class RuleOut(BaseModel):
    text: str
    quote: str | None


class PlanOut(BaseModel):
    provider_name: str
    plan_name: str
    term_months: int
    total_cost: float
    cost_per_month: float
    cents_per_kwh: float | None
    bills: list[BillOut]
    warnings: list[str]
    rules: list[RuleOut]
    cancellation_fee: str | None
    renewable_percentage: float | None
    label_date: date | None
    efl_url: str | None


class TduRate(BaseModel):
    base_dollars: float
    usage_cents: float


class RankOut(BaseModel):
    start: date
    months: int
    total_kwh: float
    updated: datetime
    tdu_rate: TduRate | None     # the delivery charges most labels print; each plan is billed at its own
    not_verified: int            # plans in today's Power to Choose list that are not shown
    ranked: list[PlanOut]        # term covers the timeframe; cheapest first
    shorter: list[PlanOut]       # term shorter than the timeframe; priced over their own term


def plan_out(r: RankedPlan) -> PlanOut:
    plan = r.plan
    return PlanOut(
        provider_name=plan.provider_name, plan_name=plan.plan_name, term_months=plan.term_months,
        total_cost=r.total_cost, cost_per_month=r.cost_per_month, cents_per_kwh=r.cents_per_kwh,
        bills=[BillOut(start=b.period.start, end=b.period.end, kwh=b.period.kwh, cost=b.cost) for b in r.bills],
        warnings=r.warnings,
        rules=[RuleOut(text=text, quote=quote) for text, quote in describe_rules(plan)],
        cancellation_fee=plan.extracted.cancellation_fee,
        renewable_percentage=plan.renewable_percentage,
        label_date=plan.extracted.issue_date,
        # The link comes from a public export. Only pass on real web links.
        efl_url=plan.efl_url if plan.efl_url.startswith(("http://", "https://")) else None,
    )


def unpacked_size_ok(data: bytes) -> bool:
    """False if the upload is a zip (as every .xlsx is) that would unpack to more than a usage
    export ever could."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return sum(item.file_size for item in archive.infolist()) <= MAX_UNPACKED_BYTES
    except zipfile.BadZipFile:
        return True  # not a zip, or a broken one: the usage reader says what is wrong with it


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def create_app(database_url: str, ui_dir: Path | None = None, rank_rate_limit: str = RANK_RATE_LIMIT) -> FastAPI:
    app = FastAPI(title="Texas electricity plan analyzer", docs_url=None, redoc_url=None, openapi_url=None)
    limiter = Limiter(key_func=get_remote_address)
    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    def too_many_requests(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return error(429, "Too many requests. Wait a minute and try again.")

    @app.middleware("http")
    async def limit_request_size(request: Request, call_next):
        # Checked before the body is read, so an oversized upload is never held in memory or
        # spooled to disk. A request with no stated length is refused for the same reason.
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdigit():
                return error(411, "The request must state its length.")
            if int(length) > MAX_REQUEST_BYTES:
                return error(413, "That file is too large to be a usage export.")
        return await call_next(request)

    @app.get("/api/status")
    def status() -> Status:
        with psycopg.connect(database_url) as conn:
            plan_count, updated = conn.execute("SELECT count(*), max(extracted_at) FROM plans").fetchone()
        return Status(plan_count=plan_count, updated=updated, max_months=MAX_MONTHS)

    @app.post("/api/rank", response_model=RankOut)
    @limiter.limit(rank_rate_limit)
    def rank_plans(
        request: Request,  # used by the rate limiter
        start: str = Form(""),
        months: str = Form(""),
        usage: UploadFile | None = File(None),
    ):
        try:
            start_date = date.fromisoformat(start)
            month_count = int(months)
        except ValueError:
            return error(400, "Enter a start date and a number of months.")
        if not 1 <= month_count <= MAX_MONTHS:
            return error(400, f"The timeframe must be between 1 and {MAX_MONTHS} months.")

        if usage is None or not usage.filename:
            return error(400, "Choose your Smart Meter Texas usage file.")
        data = usage.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES or not unpacked_size_ok(data):
            return error(413, "That file is too large to be a usage export.")
        try:
            periods: list[BillingPeriod] = periods_for_timeframe(parse_smt_file(data), start_date, month_count)
        except UsageError as e:
            return error(400, str(e))

        with psycopg.connect(database_url) as conn:
            plans = load_plans(conn)
            # extraction_failures keeps every run's failures. Count only the run that produced the
            # plans being shown: its failures are written after its plans' extracted_at.
            not_verified = conn.execute(
                "SELECT count(*) FROM extraction_failures "
                "WHERE attempted_at >= (SELECT max(extracted_at) FROM plans)"
            ).fetchone()[0]
        if not plans:
            return error(503, "There are no plans to rank yet. Try again after the next daily update.")

        ranking = rank(plans, periods)
        reference = ranking.tdu_reference
        return RankOut(
            start=start_date, months=month_count, total_kwh=sum(p.kwh for p in periods),
            updated=max(p.extracted_at for p in plans),
            tdu_rate=TduRate(base_dollars=reference[0], usage_cents=reference[1]) if reference else None,
            not_verified=not_verified,
            ranked=[plan_out(r) for r in ranking.ranked],
            shorter=[plan_out(r) for r in ranking.shorter],
        )

    if ui_dir is not None and ui_dir.is_dir():
        # The built React page, served from the same address as the API.
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")

    return app


def from_env() -> FastAPI:
    load_dotenv()
    return create_app(os.environ["DATABASE_URL"], ui_dir=UI_DIR)
