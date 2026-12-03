"""The API, against the throwaway test database (see conftest.py)."""

import io
import logging
import os
import zipfile
from datetime import date

import psycopg
import pytest
from fastapi.testclient import TestClient

from api import MAX_UPLOAD_BYTES, create_app
from models import TermWideTransaction, Validated, ValidationValues
from pipeline.failures import PlanFailure
from pipeline.ptc import PtcPlan
from pipeline.store import replace_plans
from tests.test_ranking import stored
from tests.test_usage import YEAR, smt, xlsx

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

SCRIPT_NAME = "<script>alert(1)</script>"  # plan names come from a public export


@pytest.fixture
def client():
    with psycopg.connect(URL) as conn:
        conn.execute("TRUNCATE plans, extraction_failures")
        conn.commit()
        replace_plans(conn, [
            stored("Cheap 12", rate_cents=9.0), stored("Dear 12", rate_cents=14.0),
            stored("Short 3", rate_cents=8.0, term=3), stored(SCRIPT_NAME, rate_cents=20.0),
        ], [])
    return TestClient(create_app(URL))


def post(client, usage: str | bytes | None = smt(), start: str = "2027-01-01", months: str = "12",
         filename: str = "usage.csv"):
    files = None
    if usage is not None:
        files = {"usage": (filename, usage.encode() if isinstance(usage, str) else usage)}
    return client.post("/api/rank", data={"start": start, "months": months}, files=files)


def names(plans: list[dict]) -> list[str]:
    return [p["plan_name"] for p in plans]


def test_status_says_how_many_plans_there_are(client):
    status = client.get("/api/status").json()
    assert status["plan_count"] == 4
    assert status["max_months"] == 60
    assert status["updated"] is not None


def test_ranks_cheapest_first_and_lists_short_plans_separately(client):
    response = post(client)
    assert response.status_code == 200
    body = response.json()
    assert names(body["ranked"]) == ["Cheap 12", "Dear 12", SCRIPT_NAME]
    assert names(body["shorter"]) == ["Short 3"]
    assert (body["start"], body["months"], body["total_kwh"]) == ("2027-01-01", 12, 13495)
    assert body["tdu_rate"] is None  # four labels are too few to say which delivery charges most labels print

    cheapest = body["ranked"][0]
    # 13,495 kWh in the sample year: 12 x $4.06 + 13,495 x (9 + 6.8673)¢
    assert cheapest["total_cost"] == pytest.approx(2190.01, abs=0.005)
    assert cheapest["cost_per_month"] == pytest.approx(2190.01 / 12, abs=0.005)
    assert cheapest["cents_per_kwh"] == pytest.approx(2190.01 / 13495 * 100, abs=0.001)
    assert len(cheapest["bills"]) == 12
    # The first bill is last year's first period starting on or after January 1.
    assert cheapest["bills"][0] == {"start": "2026-01-20", "end": "2026-02-17", "kwh": 1105,
                                    "cost": pytest.approx(4.06 + 1105 * 0.158673)}
    assert {"text": "Energy charge: 9¢ per kWh", "quote": None} in cheapest["rules"]
    assert cheapest["efl_url"] == "https://x/efl.pdf"
    assert len(body["shorter"][0]["bills"]) == 3


def test_todays_delivery_rate_is_reported_when_enough_labels_agree(client):
    with psycopg.connect(URL) as conn:
        replace_plans(conn, [stored(f"Plan {i}") for i in range(5)], [])
    assert post(client).json()["tdu_rate"] == {"base_dollars": 4.06, "usage_cents": 6.8673}


def test_excel_export_named_csv_gives_the_same_ranking(client):
    # Smart Meter Texas exports are Excel workbooks even when the file is called .csv.
    response = post(client, usage=xlsx())
    assert response.status_code == 200
    assert response.json()["ranked"][0]["total_cost"] == pytest.approx(2190.01, abs=0.005)


def test_plan_names_travel_as_json_text_for_the_page_to_escape(client):
    response = post(client)
    assert response.headers["content-type"] == "application/json"
    assert response.json()["ranked"][2]["plan_name"] == SCRIPT_NAME


def test_each_plan_carries_its_warnings_and_the_details_shown_beside_the_price(client):
    flagged = stored(
        "Flagged 12", status=Validated.PASS_FLAGGED, reasons=["export prices differ from the label"],
        cancellation_fee="$150 per ESIID", issue_date=date(2026, 11, 12),
        term_wide_transaction=[TermWideTransaction(amount_dollars=-100.0, months_passed=1, claim_required=True)],
    ).model_copy(update={"renewable_percentage": 24.0})
    with psycopg.connect(URL) as conn:
        replace_plans(conn, [flagged], [])
    plan = post(client).json()["ranked"][0]
    assert plan["warnings"] == [
        "Check the label before choosing: export prices differ from the label",
        "The total includes $100.00 in credits you have to claim yourself.",
    ]
    assert (plan["cancellation_fee"], plan["renewable_percentage"], plan["label_date"]) == ("$150 per ESIID", 24.0, "2026-11-12")
    assert {"text": "One-time credit: $100.00 on bill 2, only if you claim it", "quote": None} in plan["rules"]


def test_only_web_links_are_passed_on_as_label_links(client):
    with psycopg.connect(URL) as conn:
        replace_plans(conn, [stored("Odd link 12").model_copy(update={"efl_url": "javascript:alert(1)"})], [])
    assert post(client).json()["ranked"][0]["efl_url"] is None


@pytest.mark.parametrize("kwargs, message", [
    (dict(usage=None), "Choose your Smart Meter Texas usage file."),
    (dict(usage="Date,Usage\n1,2\n"), "This doesn't look like a Smart Meter Texas monthly billing export."),
    (dict(usage=b"\xff\xfe\x00\x81"), "The file isn't an Excel or CSV export."),
    (dict(usage=smt(YEAR[:11])), "The file has 11 billing periods; 12 are needed"),
    (dict(months="0"), "The timeframe must be between 1 and 60 months."),
    (dict(months="61"), "The timeframe must be between 1 and 60 months."),
    (dict(months="abc"), "Enter a start date and a number of months."),
    (dict(start="soon"), "Enter a start date and a number of months."),
])
def test_bad_input_is_refused_with_the_reason(client, kwargs, message):
    response = post(client, **kwargs)
    assert response.status_code == 400
    assert response.json()["error"].startswith(message)


def failure(name: str) -> PlanFailure:
    plan = PtcPlan(provider_name="REP", plan_name=name, utility="ONCOR ELECTRIC DELIVERY COMPANY", term_months=12,
                   renewable_percentage=None, efl_url="https://x/efl.pdf", export_prices=ValidationValues())
    return PlanFailure(plan=plan, step="download", reasons=["timed out"])


def test_only_the_latest_runs_failures_are_counted_as_not_shown(client):
    # The failures table keeps every run's failures; old runs must not be added to today's count.
    with psycopg.connect(URL) as conn:
        replace_plans(conn, [stored("Monday 12")], [failure("A"), failure("B"), failure("C")])
        replace_plans(conn, [stored("Tuesday 12")], [failure("A")])
        assert conn.execute("SELECT count(*) FROM extraction_failures").fetchone()[0] == 4
    assert post(client).json()["not_verified"] == 1


def test_empty_database_is_reported_not_ranked(client):
    with psycopg.connect(URL) as conn:
        conn.execute("TRUNCATE plans")
        conn.commit()
    assert client.get("/api/status").json() == {"plan_count": 0, "updated": None, "max_months": 60}
    response = post(client)
    assert response.status_code == 503
    assert "no plans to rank yet" in response.json()["error"]


# Limits, because the API is public.

def test_file_over_the_size_limit_is_refused(client):
    response = post(client, usage=b"x" * (MAX_UPLOAD_BYTES + 1))
    assert response.status_code == 413
    assert response.json()["error"] == "That file is too large to be a usage export."


def test_oversized_request_is_refused_before_its_body_is_read(client):
    # Not a form at all: if the body were read and parsed, the answer would be "choose a file" (400).
    response = client.post("/api/rank", content=b"x" * (MAX_UPLOAD_BYTES + 20_000), headers={"Content-Type": "text/plain"})
    assert response.status_code == 413


def test_small_excel_file_that_unpacks_to_something_huge_is_refused(client):
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * 30_000_000)
    assert len(packed.getvalue()) < 100_000  # 30 MB of zeros packs to a few KB
    response = post(client, usage=packed.getvalue(), filename="usage.xlsx")
    assert response.status_code == 413


def test_request_that_does_not_state_its_length_is_refused(client):
    def chunks():
        yield b"some bytes of unknown total length"

    response = client.post("/api/rank", content=chunks())
    assert response.status_code == 411


def test_too_many_requests_from_one_address_are_refused():
    client = TestClient(create_app(URL, rank_rate_limit="2/minute"))
    assert [post(client, months="0").status_code for _ in range(3)] == [400, 400, 429]
    assert client.get("/api/status").status_code == 200  # only ranking is limited


# The privacy rule: usage is never logged or stored.

def test_usage_never_appears_in_the_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    marked = [(YEAR[0][0], YEAR[0][1], 7654.321)] + YEAR[1:]
    assert post(client, usage=smt(marked)).status_code == 200
    assert post(client, usage=xlsx(marked)).status_code == 200
    assert post(client, usage=smt([(YEAR[0][0], YEAR[0][1], "kwh-76x54")] + YEAR[1:])).status_code == 400
    assert caplog.records, "nothing was captured, so this test would prove nothing"
    assert "7654" not in caplog.text and "76x54" not in caplog.text


def test_ranking_writes_nothing_to_the_database(client):
    def snapshot():
        with psycopg.connect(URL) as conn:
            tables = conn.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'").fetchone()
            return tables, conn.execute("SELECT count(*) FROM plans").fetchone(), \
                conn.execute("SELECT count(*) FROM extraction_failures").fetchone()

    before = snapshot()
    assert post(client).status_code == 200
    assert snapshot() == before


# The built page is served from the same address.

def test_serves_the_built_page_alongside_the_api(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>Plan analyzer</title>")
    client = TestClient(create_app(URL, ui_dir=tmp_path))
    assert "Plan analyzer" in client.get("/").text
    assert client.get("/api/status").status_code == 200
