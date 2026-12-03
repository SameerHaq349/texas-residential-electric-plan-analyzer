"""End-to-end run with the network and the LLM faked out; TDU, validation and the DB write are real.
Uses the throwaway test database (see conftest.py)."""

import os

import psycopg
import pytest

import run_daily
from models import EnergyChargeTier, ExtractedPlan, ValidationValues, TDUValuesSource, Validated
from pipeline.efl_download import DownloadedEfl
from pipeline.extract import ExtractedEfl
from pipeline.failures import PlanFailure
from pipeline.ptc import PtcPlan

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

# 10¢ energy + Oncor TDU
PRICES = ValidationValues(kwh_500=17.7, kwh_1000=17.3, kwh_2000=17.1)


def ptc(name: str) -> PtcPlan:
    return PtcPlan(provider_name="REP", plan_name=name, utility="ONCOR ELECTRIC DELIVERY COMPANY",
                   term_months=12, renewable_percentage=None, efl_url=name, export_prices=PRICES)


def extracted(source: TDUValuesSource, rate_cents: float = 10.0) -> ExtractedPlan:
    listed = source == TDUValuesSource.LISTED
    return ExtractedPlan(
        base_charge_dollars=0.0, tdu_values_source=source,
        tdu_base_charge_dollars=4.06 if listed else None,
        tdu_usage_charge_cents=6.8673 if listed else None,
        energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=rate_cents)],
        printed_prices=PRICES,
    )


@pytest.fixture
def conn():
    with psycopg.connect(URL) as c:
        c.execute("TRUNCATE plans, extraction_failures")
        c.commit()
        yield c


def test_full_run(conn, monkeypatch):
    names = [f"listed{i}" for i in range(5)] + ["omitted", "misread", "no_pdf"]
    monkeypatch.setattr(run_daily, "get_plans", lambda: [ptc(n) for n in names])

    def fake_download(plans, save_dir=None):
        ok = [DownloadedEfl(plan=p, pdf=b"%PDF") for p in plans if p.plan_name != "no_pdf"]
        bad = [PlanFailure(plan=p, step="download", reasons=["not a PDF"]) for p in plans if p.plan_name == "no_pdf"]
        return ok, bad

    def fake_extract(efls):
        out = []
        for e in efls:
            if e.plan.plan_name == "omitted":
                x = extracted(TDUValuesSource.OMITTED)
            elif e.plan.plan_name == "misread":
                x = extracted(TDUValuesSource.LISTED, rate_cents=12.0)
            else:
                x = extracted(TDUValuesSource.LISTED)
            out.append(ExtractedEfl(plan=e.plan, extracted=x))
        return out, []

    monkeypatch.setattr(run_daily, "download_efls", fake_download)
    monkeypatch.setattr(run_daily, "extract_all", fake_extract)

    report = run_daily.run(conn)

    assert report.in_export == 8
    assert report.passed == 6            # 5 listed + omitted (filled from the reference)
    assert report.failed_by_step == {"download": 1, "validate": 1}
    assert report.tdu_reference == (4.06, 6.8673)

    stored = {r[0]: r[1] for r in conn.execute("SELECT plan_name, tdu_usage_charge_cents FROM plans")}
    assert set(stored) == {f"listed{i}" for i in range(5)} | {"omitted"}
    assert float(stored["omitted"]) == 6.8673
    assert conn.execute("SELECT count(*) FROM extraction_failures").fetchone()[0] == 2


def test_tdu_failures_and_flagged_plans_reach_the_database(conn, monkeypatch):
    # Only 2 listed labels: too few to set a TDU reference, so the omitted plan fails at step 4.
    names = ["listed0", "listed1", "omitted"]
    monkeypatch.setattr(run_daily, "get_plans", lambda: [ptc(n) for n in names])
    monkeypatch.setattr(run_daily, "download_efls",
                        lambda plans, save_dir=None: ([DownloadedEfl(plan=p, pdf=b"%PDF") for p in plans], []))

    def fake_extract(efls):
        out = []
        for e in efls:
            source = TDUValuesSource.OMITTED if e.plan.plan_name == "omitted" else TDUValuesSource.LISTED
            problems = ["2% fee: quote not found"] if e.plan.plan_name == "listed1" else []
            out.append(ExtractedEfl(plan=e.plan, extracted=extracted(source), quote_problems=problems))
        return out, []

    monkeypatch.setattr(run_daily, "extract_all", fake_extract)

    report = run_daily.run(conn)

    assert (report.passed, report.flagged) == (1, 1)
    assert report.failed_by_step == {"tdu": 1}
    assert report.tdu_reference is None
    statuses = dict(conn.execute("SELECT plan_name, validation_status FROM plans"))
    assert statuses == {"listed0": "passed", "listed1": "pass_flagged"}
    reasons = conn.execute("SELECT validation->'reasons' FROM plans WHERE plan_name = 'listed1'").fetchone()[0]
    assert reasons == ["2% fee: quote not found"]
    assert conn.execute("SELECT plan_name, step FROM extraction_failures").fetchall() == [("omitted", "tdu")]
