"""The daily job from the filtered rows to Postgres, with the downloads and the API replaced.

The stand-in "download" returns the label's file name as the PDF, and the stand-in "extract" turns
that back into the hand-typed values for that label, so real label values flow through the job.
"""

import pytest

from analysis.validate_labels import ONCOR_CURRENT, extraction_from_facts, load_facts
from daily_job.download import DownloadError
from daily_job.extract import ExtractionError
from daily_job.ptc import ONCOR
from daily_job.run_daily import current_delivery_charges, process_plans
from daily_job.store import load_delivery_charges, load_plans, load_plans_for_review, replace_all
from models import AveragePrices, PtcRow, ReviewStage

FACTS = {facts["file"]: facts for facts in load_facts()}


def row_for(file: str, **changes) -> PtcRow:
    facts = FACTS[file]
    values = dict(
        ptc_id=file,
        utility=ONCOR,
        provider=facts["provider"],
        plan_name=facts["plan"],
        term_months=facts["term_months"],
        efl_url=file,
        enroll_url=None,
        renewable_percent=None,
        cancellation_fee=None,
        ptc_prices=AveragePrices(kwh_500=1, kwh_1000=1, kwh_2000=1),
    )
    return PtcRow(**(values | changes))


def download(url: str) -> bytes:
    return url.encode()


def extract(pdf: bytes, utility: str):
    assert utility == ONCOR
    return extraction_from_facts(FACTS[pdf.decode()])


def test_all_145_labels_go_through_and_only_spark_is_held():
    rows = [row_for(file) for file in FACTS]
    plans, for_review, delivery = process_plans(rows, download, extract)

    assert delivery == ONCOR_CURRENT
    assert len(plans) == 144
    [held] = for_review
    assert held.ptc_id == "0028.pdf"
    assert held.stage == ReviewStage.VALIDATION
    assert held.reasons == ["at 1000 kWh the label prints 7.8¢ but the extracted values give 17.76¢"]
    assert held.label is not None and held.price_check is not None and not held.price_check.passed


def test_a_failed_plan_goes_to_review_and_the_rest_carry_on():
    def flaky_download(url):
        if url == "0001.pdf":
            raise DownloadError("the site refused the request (HTTP 403)")
        return download(url)

    def flaky_extract(pdf, utility):
        if pdf == b"0002.pdf":
            raise ExtractionError("the answer was cut off before it was complete")
        return extract(pdf, utility)

    rows = [row_for("0000.pdf"), row_for("0001.pdf"), row_for("0002.pdf"), row_for("0003.pdf", term_months=99)]
    plans, for_review, _ = process_plans(rows, flaky_download, flaky_extract)

    assert [plan.ptc_id for plan in plans] == ["0000.pdf"]
    by_id = {item.ptc_id: item for item in for_review}
    assert by_id["0001.pdf"].stage == ReviewStage.DOWNLOAD
    assert by_id["0001.pdf"].reasons == ["the site refused the request (HTTP 403)"]
    assert by_id["0001.pdf"].label is None
    assert by_id["0002.pdf"].stage == ReviewStage.EXTRACTION
    assert by_id["0003.pdf"].stage == ReviewStage.VALIDATION
    assert by_id["0003.pdf"].label is not None and by_id["0003.pdf"].price_check is None


def test_current_delivery_charges_are_the_pair_most_labels_print():
    labels = [extraction_from_facts(facts) for facts in FACTS.values()]
    assert current_delivery_charges(labels) == ONCOR_CURRENT
    with pytest.raises(ValueError):
        current_delivery_charges([])


def test_no_current_delivery_charges_when_under_80_percent_of_labels_agree():
    printed = [label for label in map(extraction_from_facts, FACTS.values()) if label.delivery_fixed_dollars]
    common = [label for label in printed if label.delivery_per_kwh_cents == ONCOR_CURRENT.per_kwh_cents]
    other = [label for label in printed if label.delivery_per_kwh_cents != ONCOR_CURRENT.per_kwh_cents]
    assert len(other) == 6  # five Octopus labels and GoodEnergy 24

    assert current_delivery_charges(common[:24] + other) == ONCOR_CURRENT  # 24 of 30 is 80%
    with pytest.raises(ValueError, match="disagree"):
        current_delivery_charges(common[:23] + other)  # 23 of 29 is 79%


def test_the_results_are_stored_and_read_back(db):
    rows = [row_for(file) for file in list(FACTS)[:40]]
    plans, for_review, delivery = process_plans(rows, download, extract)
    replace_all(db, plans, for_review, ONCOR, delivery)

    assert {plan.ptc_id for plan in load_plans(db)} == {plan.ptc_id for plan in plans}
    assert [item.ptc_id for item in load_plans_for_review(db)] == ["0028.pdf"]
    assert load_delivery_charges(db, ONCOR) == ONCOR_CURRENT
