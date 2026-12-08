"""The models go into Postgres and come back identical."""

from datetime import datetime, timezone

import pytest

from analysis.validate_labels import extraction_from_facts, load_facts
from calculation import check_prices
from daily_job.store import load_delivery_charges, load_plans, load_plans_for_review, replace_all
from models import AveragePrices, DeliveryCharges, Plan, PlanForReview, PtcRow, ReviewStage

ONCOR = "ONCOR ELECTRIC DELIVERY COMPANY"
ONCOR_CURRENT = DeliveryCharges(fixed_dollars=4.06, per_kwh_cents=6.8673)
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def ptc_row(facts: dict) -> PtcRow:
    printed = facts["printed_avg_price_cents"]
    return PtcRow(
        ptc_id=facts["file"],
        utility=ONCOR,
        provider=facts["provider"],
        plan_name=facts["plan"],
        term_months=facts["term_months"],
        efl_url=f"https://example.com/{facts['file']}",
        enroll_url=None,
        renewable_percent=22.5,
        cancellation_fee="20.00 per month remaining",
        ptc_prices=AveragePrices(kwh_500=printed["500"], kwh_1000=printed["1000"], kwh_2000=printed["2000"]),
    )


def plan(facts: dict) -> Plan:
    label = extraction_from_facts(facts)
    return Plan(
        **ptc_row(facts).model_dump(), label=label, price_check=check_prices(label, ONCOR_CURRENT), extracted_at=NOW
    )


def test_every_step_1_label_goes_in_and_comes_back_identical(db):
    plans = [plan(f) for f in load_facts()]
    replace_all(db, plans, [], ONCOR, ONCOR_CURRENT)
    assert sorted(load_plans(db), key=lambda p: p.ptc_id) == sorted(plans, key=lambda p: p.ptc_id)


def test_review_items_and_delivery_charges_come_back_identical(db):
    facts = load_facts()
    spark = next(f for f in facts if f["file"] == "0028.pdf")
    label = extraction_from_facts(spark)
    check = check_prices(label, ONCOR_CURRENT)
    failed_check = PlanForReview(
        **ptc_row(spark).model_dump(),
        stage=ReviewStage.VALIDATION,
        reasons=["At 1000 kWh the label prints 7.8 but the extracted values give 17.76."],
        label=label,
        price_check=check,
        kept_in_plans=False,
    )
    failed_download = PlanForReview(
        **ptc_row(facts[0]).model_dump(),
        stage=ReviewStage.DOWNLOAD,
        reasons=["The link did not return a PDF.", "the label read on 2026-12-02 is kept"],
        label=None,
        price_check=None,
        kept_in_plans=True,
    )
    replace_all(db, [plan(facts[1])], [failed_check, failed_download], ONCOR, ONCOR_CURRENT)

    assert sorted(load_plans_for_review(db), key=lambda p: p.ptc_id) == [failed_download, failed_check]
    assert load_delivery_charges(db, ONCOR) == ONCOR_CURRENT
    assert load_delivery_charges(db, "SOME OTHER UTILITY") is None


def test_a_new_run_replaces_the_previous_one(db):
    facts = load_facts()
    replace_all(db, [plan(f) for f in facts[:5]], [], ONCOR, ONCOR_CURRENT)
    replace_all(db, [plan(f) for f in facts[5:8]], [], ONCOR, DeliveryCharges(fixed_dollars=4.23, per_kwh_cents=7.0))
    assert {p.ptc_id for p in load_plans(db)} == {f["file"] for f in facts[5:8]}
    assert load_delivery_charges(db, ONCOR) == DeliveryCharges(fixed_dollars=4.23, per_kwh_cents=7.0)


def test_the_review_table_keeps_every_runs_rows(db):
    facts = load_facts()

    def held(facts, reason):
        return PlanForReview(
            **ptc_row(facts).model_dump(),
            stage=ReviewStage.DOWNLOAD,
            reasons=[reason],
            label=None,
            price_check=None,
            kept_in_plans=False,
        )

    replace_all(db, [plan(facts[2])], [held(facts[0], "day one"), held(facts[1], "day one")], ONCOR, ONCOR_CURRENT)
    replace_all(db, [plan(facts[2])], [held(facts[0], "day two")], ONCOR, ONCOR_CURRENT)

    # Nothing is deleted: the plan held on both days has a row for each day.
    in_order = "SELECT ptc_id, reasons FROM plans_for_review ORDER BY record_create_timestamp, ptc_id"
    rows = db.execute(in_order).fetchall()
    assert rows == [
        (facts[0]["file"], ["day one"]),
        (facts[1]["file"], ["day one"]),
        (facts[0]["file"], ["day two"]),
    ]
    # The latest run's rows are the ones stamped with the same time as the plans.
    assert load_plans_for_review(db) == [held(facts[0], "day two")]

    # A run that holds nothing has no rows for review, though earlier runs' rows are still there.
    replace_all(db, [plan(facts[2])], [], ONCOR, ONCOR_CURRENT)
    assert load_plans_for_review(db) == []
    assert db.execute("SELECT count(*) FROM plans_for_review").fetchone()[0] == 3


def test_a_run_with_no_passing_plan_keeps_yesterdays_plans(db):
    facts = load_facts()
    replace_all(db, [plan(f) for f in facts[:5]], [], ONCOR, ONCOR_CURRENT)
    with pytest.raises(ValueError):
        replace_all(db, [], [], ONCOR, ONCOR_CURRENT)
    assert len(load_plans(db)) == 5


def test_a_failed_run_changes_nothing(db):
    facts = load_facts()
    replace_all(db, [plan(f) for f in facts[:5]], [], ONCOR, ONCOR_CURRENT)
    duplicate = plan(facts[6])
    with pytest.raises(Exception):
        replace_all(db, [duplicate, duplicate], [], ONCOR, ONCOR_CURRENT)  # same ptc_id twice
    assert {p.ptc_id for p in load_plans(db)} == {f["file"] for f in facts[:5]}


def test_every_row_is_stamped_with_the_time_it_was_inserted(db):
    facts = load_facts()
    held = PlanForReview(
        **ptc_row(facts[0]).model_dump(),
        stage=ReviewStage.DOWNLOAD,
        reasons=["The link did not return a PDF."],
        label=None,
        price_check=None,
        kept_in_plans=False,
    )
    replace_all(db, [plan(facts[1])], [held], ONCOR, ONCOR_CURRENT)
    tables = ("plans", "plans_for_review", "delivery_charges")

    def latest_stamps():
        return [db.execute(f"SELECT max(record_create_timestamp) FROM {table}").fetchone()[0] for table in tables]

    first = latest_stamps()
    assert first[0] > NOW  # the time of the insert, not the time the label was read
    assert first[0] == first[1] == first[2]  # one run, one time

    # A later run's rows carry the later run's time.
    replace_all(db, [plan(facts[1])], [held], ONCOR, ONCOR_CURRENT)
    second = latest_stamps()
    assert second[0] == second[1] == second[2] > first[0]
