"""The daily job: Power to Choose -> EFLs -> extraction -> TDU -> validation -> Postgres.

    python run_daily.py
"""

import logging
import os
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from pydantic import BaseModel

from models import Validated
from pipeline.efl_download import download_efls
from pipeline.extract import extract_all
from pipeline.ptc import get_plans
from pipeline.store import replace_plans
from pipeline.tdu import TduPair, resolve_tdu
from pipeline.validate import validate_all

log = logging.getLogger("run_daily")

EFL_DIR = Path("data/efls")


class RunReport(BaseModel):
    in_export: int
    passed: int
    flagged: int
    failed_by_step: dict[str, int]
    tdu_reference: TduPair | None


def run(conn: psycopg.Connection, efl_dir: Path | None = None) -> RunReport:
    run_at = datetime.now(timezone.utc)

    plans = get_plans()                                          # 1. raises if zero plans
    downloaded, download_failures = download_efls(plans, save_dir=efl_dir)   # 2.
    extracted, extract_failures = extract_all(downloaded)        # 3.
    resolved, tdu_failures, reference = resolve_tdu(extracted)   # 4.
    stored, validate_failures = validate_all(resolved, run_at)   # 5.

    failures = download_failures + extract_failures + tdu_failures + validate_failures
    replace_plans(conn, stored, failures)                        # 6. raises if zero passed

    statuses = Counter(p.validation.validated for p in stored)
    return RunReport(
        in_export=len(plans),
        passed=statuses[Validated.PASSED],
        flagged=statuses[Validated.PASS_FLAGGED],
        failed_by_step=dict(Counter(f.step for f in failures)),
        tdu_reference=reference,
    )


def log_report(r: RunReport) -> None:                            # 7.
    failed = sum(r.failed_by_step.values())
    log.info("Run complete: %d plans in export -> %d passed, %d flagged, %d failed",
             r.in_export, r.passed, r.flagged, failed)
    for step, count in r.failed_by_step.items():
        log.info("  failed at %s: %d", step, count)
    if r.tdu_reference:
        log.info("  TDU reference: $%.2f/month + %.4f¢/kWh", *r.tdu_reference)
    else:
        log.info("  TDU reference: none today")


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
            report = run(conn, efl_dir=EFL_DIR / date.today().isoformat())
    except Exception:
        log.exception("Run failed; plans table left as it was")
        return 1
    log_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
