"""Runs against a real Postgres: the throwaway plan_analyzer_test database (see conftest.py), or
whatever TEST_DATABASE_URL points at. Never the real database: these tests wipe the tables.
"""

import os
from datetime import datetime, timezone

import psycopg
import pytest

from models import (
    EnergyChargeTier, ExtractedPlan, ValidationValues, Plan, TDUValuesSource, Validated, Validation,
)
from pipeline.failures import PlanFailure
from pipeline.ptc import PtcPlan
from pipeline.store import replace_plans

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

PRICES = ValidationValues(kwh_500=17.7, kwh_1000=17.3, kwh_2000=17.1)


@pytest.fixture
def conn():
    with psycopg.connect(URL) as c:
        c.execute("TRUNCATE plans, extraction_failures")
        c.commit()
        yield c


def stored(name: str) -> Plan:
    return Plan(
        provider_name="REP", plan_name=name, utility="ONCOR ELECTRIC DELIVERY COMPANY", efl_url="x",
        term_months=12, renewable_percentage=None,
        extracted=ExtractedPlan(
            base_charge_dollars=0.0, tdu_values_source=TDUValuesSource.LISTED,
            tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
            energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=10.0)], printed_prices=PRICES,
        ),
        tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
        validation=Validation(validated=Validated.PASSED, export_values=PRICES,
                              extracted_values=PRICES, calculated_values=PRICES),
        extracted_at=datetime.now(timezone.utc),
    )


def failure(name: str) -> PlanFailure:
    plan = PtcPlan(provider_name="REP", plan_name=name, utility="ONCOR ELECTRIC DELIVERY COMPANY",
                   term_months=12, renewable_percentage=None, efl_url="x", export_prices=PRICES)
    return PlanFailure(plan=plan, step="extract", reasons=["something"])


def names(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT plan_name FROM plans ORDER BY plan_name")]


def test_replaces_yesterdays_plans(conn):
    replace_plans(conn, [stored("old")], [])
    replace_plans(conn, [stored("new1"), stored("new2")], [failure("broken")])
    assert names(conn) == ["new1", "new2"]
    assert conn.execute("SELECT step FROM extraction_failures").fetchall() == [("extract",)]


def test_round_trips_through_jsonb(conn):
    replace_plans(conn, [stored("a")], [])
    extracted = conn.execute("SELECT extracted FROM plans").fetchone()[0]
    assert ExtractedPlan.model_validate(extracted).energy_charge_tiers[0].rate_cents == 10.0


def test_error_rolls_back_to_yesterday(conn):
    replace_plans(conn, [stored("old")], [])
    with pytest.raises(psycopg.errors.UniqueViolation):
        replace_plans(conn, [stored("dup"), stored("dup")], [])
    assert names(conn) == ["old"]


def test_zero_plans_leaves_table_alone(conn):
    replace_plans(conn, [stored("old")], [])
    with pytest.raises(RuntimeError):
        replace_plans(conn, [], [failure("everything broke")])
    assert names(conn) == ["old"]
