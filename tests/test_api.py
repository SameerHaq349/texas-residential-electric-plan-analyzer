"""Step 7: a stored plan priced for one shopper, and the API that returns every plan.

The usage is the made-up report in tests/usage_report.py. The plans carry real label values.
"""

from datetime import date, datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from analysis.validate_labels import extraction_from_facts, load_facts
from api.main import app, database, serve_page
from calculation import bills_for_term, check_prices, disclaimers, price_plan
from daily_job.store import replace_all
from models import AveragePrices, BillingPeriod, DeliveryCharges, Plan, Shopper
from tests.usage_report import OTHER_METER, PERIODS, report

ONCOR = "ONCOR ELECTRIC DELIVERY COMPANY"
ONCOR_CURRENT = DeliveryCharges(fixed_dollars=4.06, per_kwh_cents=6.8673)
FACTS = {facts["file"]: facts for facts in load_facts()}
READ_AT = datetime(2026, 12, 4, 15, 16, tzinfo=timezone.utc)  # 9:16 am in Texas on 4 December
START = date(2026, 12, 15)

RELIANT_POWER_ON_7 = "0003.pdf"  # $5.00 base, 5.0296 cents per kWh, 7 months
BUDGET_PRIME_12 = "0029.pdf"  # 11.57 cents per kWh, $125 off a bill of 1,000 kWh or more, 12 months
OCTOPUS_SIMPLE_12 = "0091.pdf"  # 5.3117 cents, $5 autopay credit that needs a card, 2% card fee
INFUSE_ESSENTIAL_36 = "0069.pdf"  # $5 fee when not on autopay, 36 months
SMARTGREEN_9 = "0032.pdf"  # $100 credits on bills 1 and 7 that must be claimed, 9 months
RHYTHM_DIGITAL_CHOICE_6 = "0021.pdf"  # $5 credit for autopay and paperless
JUST_ENERGY_SMART_CHOICE_12 = "0127.pdf"  # $4.99 fee on a bill under 400 kWh
TARA_BUNDLE_3 = "0132.pdf"  # one-time fee of $49.99 on the first bill


def plan(file: str, read_at: datetime = READ_AT) -> Plan:
    facts = FACTS[file]
    label = extraction_from_facts(facts)
    return Plan(
        ptc_id=file,
        utility=ONCOR,
        provider=facts["provider"],
        plan_name=facts["plan"],
        term_months=label.term_months,
        efl_url=f"https://example.com/{file}",
        enroll_url=None,
        renewable_percent=22.5,
        cancellation_fee="150.00",
        ptc_prices=AveragePrices(**label.printed_prices.model_dump()),
        label=label,
        price_check=check_prices(label, ONCOR_CURRENT),
        extracted_at=read_at,
    )


def priced(file: str, start: date = START, read_at: datetime = READ_AT):
    return price_plan(plan(file, read_at), ONCOR_CURRENT, PERIODS, start, Shopper(), READ_AT)


# --- Which billing period each bill uses --------------------------------------------------------


def period(start: str, end: str, kwh: float) -> BillingPeriod:
    return BillingPeriod(start=date.fromisoformat(start), end=date.fromisoformat(end), usage_kwh=kwh)


def test_bill_1_is_the_period_the_start_date_falls_in_a_year_on():
    # 15 December 2026 falls in the period that ran 5 December 2025 to 5 January 2026.
    assert bills_for_term(PERIODS, START, 3) == [
        period("2026-12-05", "2027-01-05", 600),
        period("2027-01-05", "2027-02-05", 700),
        period("2027-02-05", "2027-03-05", 800),
    ]


def test_a_start_on_a_meter_reading_day_begins_the_period_that_starts_that_day():
    assert bills_for_term(PERIODS, date(2026, 12, 5), 1) == [period("2026-12-05", "2027-01-05", 600)]
    assert bills_for_term(PERIODS, date(2026, 12, 4), 1) == [period("2026-11-05", "2026-12-05", 800)]


def test_a_start_inside_the_files_own_dates_uses_the_period_as_it_is():
    assert bills_for_term(PERIODS, date(2026, 10, 20), 2) == [
        period("2026-10-05", "2026-11-05", 900),
        period("2026-11-05", "2026-12-05", 800),  # round to the first period, a year on
    ]


def test_a_term_longer_than_a_year_goes_round_the_periods_again():
    bills = bills_for_term(PERIODS, START, 24)
    assert [bill.usage_kwh for bill in bills] == [600, 700, 800, 1000, 900, 1900, 2600, 2800, 3500, 2200, 900, 800] * 2
    assert bills[11] == period("2027-11-05", "2027-12-05", 800)
    assert bills[12] == period("2027-12-05", "2028-01-05", 600)
    assert bills[23] == period("2028-11-05", "2028-12-05", 800)
    assert all(earlier.end == later.start for earlier, later in zip(bills, bills[1:]))


# --- One plan priced by hand --------------------------------------------------------------------


def test_reliant_power_on_7_priced_by_hand():
    # Each bill: $5.00 base + $4.06 delivery + kWh x (5.0296 + 6.8673) cents = 9.06 + kWh x 0.118969
    result = priced(RELIANT_POWER_ON_7)
    assert [(bill.usage_kwh, bill.cost_dollars) for bill in result.bills] == [
        (600, 80.44),  # 9.06 + 71.3814
        (700, 92.34),  # 9.06 + 83.2783
        (800, 104.24),  # 9.06 + 95.1752
        (1000, 128.03),  # 9.06 + 118.969
        (900, 116.13),  # 9.06 + 107.0721
        (1900, 235.10),  # 9.06 + 226.0411
        (2600, 318.38),  # 9.06 + 309.3194
    ]
    assert result.total_cost_dollars == 1074.66  # the seven bills added up
    assert result.average_monthly_cost_dollars == 153.52  # 1074.66 / 7
    assert result.average_price_cents == 12.64  # 1074.66 / 8,500 kWh
    assert result.bills[0].bill_number == 1
    assert (result.bills[0].period_start, result.bills[0].period_end) == (date(2026, 12, 5), date(2027, 1, 5))
    assert result.disclaimers == []
    assert result.label_read_on == date(2026, 12, 4)
    assert (result.provider, result.term_months, result.cancellation_fee) == ("Reliant", 7, "150.00")


def test_a_usage_credit_is_earned_only_on_the_bills_that_reach_it():
    # Each bill: $4.06 + kWh x (11.57 + 6.8673) cents, less $125 at 1,000 kWh or more.
    result = priced(BUDGET_PRIME_12)
    costs = [bill.cost_dollars for bill in result.bills]
    assert costs[:4] == [114.68, 133.12, 151.56, 63.43]  # 600, 700, 800, then 1,000 kWh with the credit
    assert result.total_cost_dollars == 2746.50
    assert result.average_price_cents == 14.69  # 2746.50 / 18,700 kWh
    assert result.disclaimers == ["Credit of $125.00 on a bill of 1,000 kWh or more: earned on 6 of your 12 bills."]


def test_the_shopper_is_always_priced_paying_by_card():
    # Octopus, 600 kWh: (4.06 + 600 x (5.3117 + 6.8673) cents - 5.00) x 1.02 = 72.134 x 1.02
    result = priced(OCTOPUS_SIMPLE_12)
    assert result.bills[0].cost_dollars == 73.58
    assert result.disclaimers == [
        "Credit of $5.00 per bill for autopay, already included. It needs a credit or debit card on autopay.",
        "Card fee of 2% on every bill, already included: the prices assume you pay by card.",
    ]


# --- Disclaimers ----------------------------------------------------------------------------------


def test_each_nuance_has_its_disclaimer():
    assert priced(INFUSE_ESSENTIAL_36).disclaimers == [
        "Fee of $5.00 per bill if you are not on autopay. Not included: the prices assume autopay.",
        "Your 12 months of usage are repeated to cover the 36 bills of this term.",
    ]
    assert priced(SMARTGREEN_9).disclaimers == [
        "One-time credit of $100.00 on bill 1, already included. You have to ask the provider for it; "
        "the prices assume you do.",
        "One-time credit of $100.00 on bill 7, already included. You have to ask the provider for it; "
        "the prices assume you do.",
    ]
    assert "Credit of $5.00 per bill for autopay and paperless billing, already included." in priced(
        RHYTHM_DIGITAL_CHOICE_6
    ).disclaimers
    assert "One-time fee of $49.99 on bill 1, already included." in priced(TARA_BUNDLE_3).disclaimers


def test_a_minimum_usage_fee_says_how_many_bills_pay_it():
    label = plan(JUST_ENERGY_SMART_CHOICE_12).label
    today = date(2026, 12, 4)
    notes = disclaimers(label, [350, 399, 400, 900], today, today)
    assert "Fee of $4.99 on a bill under 400 kWh: charged on 2 of your 4 bills." in notes


def test_a_plan_kept_from_an_earlier_day_says_when_its_label_was_read():
    earlier = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)
    result = priced(RELIANT_POWER_ON_7, read_at=earlier)
    assert result.label_read_on == date(2026, 12, 3)
    assert result.disclaimers == [
        "The plan's label could not be downloaded on the latest update; these values are from the label "
        "read on 2026-12-03."
    ]


# --- The endpoint ---------------------------------------------------------------------------------


@pytest.fixture
def client(db):
    app.dependency_overrides[database] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def post(client, data: bytes, start: str = "2026-12-15"):
    return client.post("/calculate", files={"usage_file": ("report.csv", data, "text/csv")}, data={"start_date": start})


def test_the_api_returns_every_stored_plan_priced_on_the_shoppers_usage(db, client):
    stored = [plan(file) for file in (RELIANT_POWER_ON_7, BUDGET_PRIME_12, OCTOPUS_SIMPLE_12)]
    replace_all(db, stored, [], ONCOR, ONCOR_CURRENT)

    response = post(client, report())
    assert response.status_code == 200
    body = response.json()
    assert body["utility"] == ONCOR
    assert body["delivery_charges"] == {"fixed_dollars": 4.06, "per_kwh_cents": 6.8673}
    assert body["start_date"] == "2026-12-15"
    assert len(body["usage"]) == 12
    assert body["usage"][0] == {"start": "2025-11-05", "end": "2025-12-05", "usage_kwh": 800.0}

    by_id = {result["ptc_id"]: result for result in body["plans"]}
    assert sorted(by_id) == [RELIANT_POWER_ON_7, BUDGET_PRIME_12, OCTOPUS_SIMPLE_12]
    # The same numbers as the plan priced by hand above.
    reliant = by_id[RELIANT_POWER_ON_7]
    assert reliant["total_cost_dollars"] == 1074.66
    assert reliant["average_monthly_cost_dollars"] == 153.52
    assert reliant["average_price_cents"] == 12.64
    assert reliant["bills"][0] == {
        "bill_number": 1,
        "period_start": "2026-12-05",
        "period_end": "2027-01-05",
        "usage_kwh": 600.0,
        "cost_dollars": 80.44,
    }
    assert by_id[BUDGET_PRIME_12]["total_cost_dollars"] == 2746.50
    assert by_id[BUDGET_PRIME_12]["disclaimers"] == [
        "Credit of $125.00 on a bill of 1,000 kWh or more: earned on 6 of your 12 bills."
    ]


def test_the_api_refuses_a_file_it_cannot_use_with_a_plain_message(db, client):
    replace_all(db, [plan(RELIANT_POWER_ON_7)], [], ONCOR, ONCOR_CURRENT)

    not_oncor = post(client, report(meter=OTHER_METER))
    assert not_oncor.status_code == 400
    assert not_oncor.json()["detail"].startswith("This version only covers homes served by Oncor.")

    not_a_report = post(client, b"hello")
    assert not_a_report.status_code == 400
    assert "not a Smart Meter Texas" in not_a_report.json()["detail"]

    assert post(client, report(), start="next week").status_code == 422  # the start date is not a date
    assert post(client, b"x" * 200_000).status_code == 400  # far too big to be the report


def test_the_api_says_so_when_no_plans_are_stored(client):
    response = post(client, report())
    assert response.status_code == 503
    assert response.json()["detail"] == "No plans are stored yet. The daily job has to run first."


# --- the built page, served by the API ------------------------------------------------------------


def site_with_one_route() -> FastAPI:
    site = FastAPI()

    @site.post("/calculate")
    def calculate():
        return {"reached": "the API"}

    return site


def test_the_built_page_is_served_and_the_api_still_answers(tmp_path):
    (tmp_path / "index.html").write_text("<title>the page</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "page.js").write_text("// the page's code")
    site = site_with_one_route()
    serve_page(site, tmp_path)
    client = TestClient(site)

    assert client.get("/").text == "<title>the page</title>"
    assert client.get("/assets/page.js").text == "// the page's code"
    assert client.post("/calculate").json() == {"reached": "the API"}
    assert client.get("/no-such-file").status_code == 404


def test_nothing_is_served_when_the_page_has_not_been_built(tmp_path):
    site = site_with_one_route()
    serve_page(site, tmp_path / "not-built")
    client = TestClient(site)

    assert client.get("/").status_code == 404
    assert client.post("/calculate").json() == {"reached": "the API"}
