"""Step 6 of the daily job: replace yesterday's plans with today's, in one transaction."""

import logging

import psycopg
from psycopg.types.json import Jsonb

from models import Plan
from pipeline.failures import PlanFailure

log = logging.getLogger(__name__)

INSERT_PLAN = """
    INSERT INTO plans (
        provider_name, plan_name, utility, efl_url, term_months, renewable_percentage,
        tdu_base_charge_dollars, tdu_usage_charge_cents, validation_status,
        extracted, export_prices, validation, extracted_at
    ) VALUES (
        %(provider_name)s, %(plan_name)s, %(utility)s, %(efl_url)s, %(term_months)s,
        %(renewable_percentage)s, %(tdu_base_charge_dollars)s, %(tdu_usage_charge_cents)s,
        %(validation_status)s, %(extracted)s, %(export_prices)s, %(validation)s, %(extracted_at)s
    )
"""

INSERT_FAILURE = """
    INSERT INTO extraction_failures (provider_name, plan_name, utility, efl_url, step, raw_output, reasons)
    VALUES (%(provider_name)s, %(plan_name)s, %(utility)s, %(efl_url)s, %(step)s, %(raw_output)s, %(reasons)s)
"""


def plan_row(p: Plan) -> dict:
    return {
        "provider_name": p.provider_name,
        "plan_name": p.plan_name,
        "utility": p.utility,
        "efl_url": p.efl_url,
        "term_months": p.term_months,
        "renewable_percentage": p.renewable_percentage,
        "tdu_base_charge_dollars": p.tdu_base_charge_dollars,
        "tdu_usage_charge_cents": p.tdu_usage_charge_cents,
        "validation_status": p.validation.validated.value,
        "extracted": Jsonb(p.extracted.model_dump(mode="json")),
        "export_prices": Jsonb(p.validation.export_values.model_dump(mode="json")),
        "validation": Jsonb(p.validation.model_dump(mode="json")),
        "extracted_at": p.extracted_at,
    }


def failure_row(f: PlanFailure) -> dict:
    return {
        "provider_name": f.plan.provider_name,
        "plan_name": f.plan.plan_name,
        "utility": f.plan.utility,
        "efl_url": f.plan.efl_url,
        "step": f.step,
        "raw_output": Jsonb(f.raw_output) if f.raw_output is not None else None,
        "reasons": Jsonb(f.reasons),
    }


def replace_plans(conn: psycopg.Connection, plans: list[Plan], failures: list[PlanFailure]) -> None:
    """Delete all plans and insert today's, plus today's failures. All or nothing.

    If anything raises, the transaction rolls back and yesterday's plans stay as they were.
    """
    if not plans:
        # Every plan failed somewhere (bad API key, site change...). Don't wipe the table.
        raise RuntimeError("No plans passed today; leaving yesterday's plans in place")

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("DELETE FROM plans")
            cur.executemany(INSERT_PLAN, [plan_row(p) for p in plans])
            if failures:
                cur.executemany(INSERT_FAILURE, [failure_row(f) for f in failures])

    log.info("Stored %d plans and %d failures", len(plans), len(failures))
