"""Write the daily job's results to Postgres, and read them back as the same models."""

from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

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
REVIEW_COLUMNS = PTC_COLUMNS + ("stage", "reasons", "label", "price_check")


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
    """Replace yesterday's results with today's, all or nothing.

    Everything happens in one transaction: if any insert fails, yesterday's rows stay as they were.
    """
    if not plans:
        raise ValueError("No plan passed today. Yesterday's plans are kept.")
    with conn.transaction():
        conn.execute("DELETE FROM plans")
        conn.execute("DELETE FROM plans_for_review")
        for plan in plans:
            _insert(conn, "plans", PLAN_COLUMNS, plan)
        for item in for_review:
            _insert(conn, "plans_for_review", REVIEW_COLUMNS, item)
        conn.execute(
            """
            INSERT INTO delivery_charges (utility, fixed_dollars, per_kwh_cents, updated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (utility) DO UPDATE
            SET fixed_dollars = EXCLUDED.fixed_dollars,
                per_kwh_cents = EXCLUDED.per_kwh_cents,
                updated_at = EXCLUDED.updated_at
            """,
            (utility, delivery.fixed_dollars, delivery.per_kwh_cents, datetime.now(timezone.utc)),
        )


def load_plans(conn: psycopg.Connection) -> list[Plan]:
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(f"SELECT {', '.join(PLAN_COLUMNS)} FROM plans ORDER BY provider, plan_name, term_months")
        return [Plan.model_validate(row) for row in rows]


def load_plans_for_review(conn: psycopg.Connection) -> list[PlanForReview]:
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(f"SELECT {', '.join(REVIEW_COLUMNS)} FROM plans_for_review ORDER BY provider, plan_name")
        return [PlanForReview.model_validate(row) for row in rows]


def load_delivery_charges(conn: psycopg.Connection, utility: str) -> DeliveryCharges | None:
    row = conn.execute(
        "SELECT fixed_dollars, per_kwh_cents FROM delivery_charges WHERE utility = %s", (utility,)
    ).fetchone()
    if row is None:
        return None
    return DeliveryCharges(fixed_dollars=float(row[0]), per_kwh_cents=float(row[1]))
