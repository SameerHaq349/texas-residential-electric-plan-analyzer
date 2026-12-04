"""Write the daily job's results to Postgres, and read them back as the same models."""

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from models import DeliveryCharges, Plan, PlanForReview

PTC_COLUMNS = (
    "ptc_id",
    "utility",
    "provider",
    "plan_name",
    "term_months",
    "efl_url",
    "enroll_url",
    "renewable_percent",
    "cancellation_fee",
    "ptc_prices",
)
PLAN_COLUMNS = PTC_COLUMNS + ("label", "price_check", "extracted_at")
REVIEW_COLUMNS = PTC_COLUMNS + ("stage", "reasons", "label", "price_check", "kept_in_plans")


def _insert(conn: psycopg.Connection, table: str, columns: tuple[str, ...], model) -> None:
    """Insert one model. Nested parts (dicts and lists) go in as JSONB."""
    data = model.model_dump(mode="json")
    values = [Jsonb(data[c]) if isinstance(data[c], (dict, list)) else data[c] for c in columns]
    placeholders = ", ".join(["%s"] * len(columns))
    conn.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})", values)


def replace_all(
    conn: psycopg.Connection,
    plans: list[Plan],
    for_review: list[PlanForReview],
    utility: str,
    delivery: DeliveryCharges,
) -> None:
    """Write today's results, all or nothing.

    The plans and the delivery charges replace yesterday's. The plans for review are added to the
    ones already there: that table keeps every run's rows.

    Everything happens in one transaction: if any insert fails, the tables stay as they were.
    Postgres stamps each row with the time the transaction started (record_create_timestamp), so
    every row written by one run carries the same time.
    """
    if not plans:
        raise ValueError("No plan passed today. Yesterday's plans are kept.")
    with conn.transaction():
        conn.execute("DELETE FROM plans")
        for plan in plans:
            _insert(conn, "plans", PLAN_COLUMNS, plan)
        for item in for_review:
            _insert(conn, "plans_for_review", REVIEW_COLUMNS, item)
        conn.execute("DELETE FROM delivery_charges WHERE utility = %s", (utility,))
        conn.execute(
            "INSERT INTO delivery_charges (utility, fixed_dollars, per_kwh_cents) VALUES (%s, %s, %s)",
            (utility, delivery.fixed_dollars, delivery.per_kwh_cents),
        )


def load_plans(conn: psycopg.Connection) -> list[Plan]:
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(f"SELECT {', '.join(PLAN_COLUMNS)} FROM plans ORDER BY provider, plan_name, term_months")
        return [Plan.model_validate(row) for row in rows]


def load_stored_plans(conn: psycopg.Connection) -> dict[str, Plan]:
    """The plans stored by an earlier run, by id, for the daily job to fall back on when a label
    cannot be downloaded. A row stored before a field was added to the model no longer fits it and
    is left out: that plan has no fallback until its label is read again."""
    plans = {}
    with conn.cursor(row_factory=dict_row) as cur:
        for row in cur.execute(f"SELECT {', '.join(PLAN_COLUMNS)} FROM plans"):
            try:
                plans[row["ptc_id"]] = Plan.model_validate(row)
            except ValidationError:
                continue
    return plans


def load_plans_for_review(conn: psycopg.Connection) -> list[PlanForReview]:
    """The plans for review from the latest run: the rows stamped with the same time as the plans."""
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            f"""
            SELECT {', '.join(REVIEW_COLUMNS)} FROM plans_for_review
            WHERE record_create_timestamp = (SELECT max(record_create_timestamp) FROM plans)
            ORDER BY provider, plan_name
            """
        )
        return [PlanForReview.model_validate(row) for row in rows]


def load_delivery_charges(conn: psycopg.Connection, utility: str) -> DeliveryCharges | None:
    row = conn.execute(
        "SELECT fixed_dollars, per_kwh_cents FROM delivery_charges WHERE utility = %s", (utility,)
    ).fetchone()
    if row is None:
        return None
    return DeliveryCharges(fixed_dollars=float(row[0]), per_kwh_cents=float(row[1]))
