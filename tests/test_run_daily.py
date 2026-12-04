"""The daily job from the filtered rows to Postgres, with the downloads and the API replaced.

The stand-in "download" returns the label's file name as the PDF, and the stand-in "extract" turns
that back into the hand-typed values for that label, so real label values flow through the job.
The stand-in "read_text" gives, as the PDF's text, the wording those values quote.
"""

from datetime import datetime, timezone

import pytest

from analysis.validate_labels import ONCOR_CURRENT, extraction_from_facts, load_facts
from daily_job.download import DownloadError
from daily_job.extract import ExtractionError
from daily_job.ptc import ONCOR
from daily_job.run_daily import current_delivery_charges, process_plans
from daily_job.validate import quoted_wordings
from daily_job.store import load_delivery_charges, load_plans, load_plans_for_review, load_stored_plans, replace_all
from models import AveragePrices, PtcRow, ReviewStage

FACTS = {facts["file"]: facts for facts in load_facts()}


def row_for(file: str, **changes) -> PtcRow:
    facts = FACTS[file]
    printed = facts["printed_avg_price_cents"]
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
        ptc_prices=AveragePrices(kwh_500=printed["500"], kwh_1000=printed["1000"], kwh_2000=printed["2000"]),
    )
    return PtcRow(**(values | changes))


def download(url: str) -> bytes:
    return url.encode()


def extract(pdf: bytes, utility: str):
    assert utility == ONCOR
    return extraction_from_facts(FACTS[pdf.decode()])


def read_text(pdf: bytes) -> str:
    return "\n".join(wording for _, wording in quoted_wordings(extract(pdf, ONCOR)))


def test_all_145_labels_go_through_and_only_spark_is_held():
    rows = [row_for(file) for file in FACTS]
    plans, for_review, delivery = process_plans(rows, download, extract, read_text=read_text)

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
        if pdf == b"0006.pdf":
            flag = {"flagged": True, "flag_reason": "Two energy rates are printed.", "unhandled_rules": []}
            return extract(pdf, utility).model_copy(update=flag)
        return extract(pdf, utility)

    changes = {
        "0003.pdf": dict(term_months=99),
        "0004.pdf": dict(ptc_prices=AveragePrices(kwh_500=20.5, kwh_1000=19.9, kwh_2000=19.6)),
    }
    files = list(FACTS)[:12]
    rows = [row_for(file, **changes.get(file, {})) for file in files]
    plans, for_review, _ = process_plans(rows, flaky_download, flaky_extract, read_text=read_text)

    held = ["0001.pdf", "0002.pdf", "0003.pdf", "0004.pdf", "0006.pdf"]
    assert [plan.ptc_id for plan in plans] == [file for file in files if file not in held]
    by_id = {item.ptc_id: item for item in for_review}
    assert sorted(by_id) == held
    assert by_id["0001.pdf"].stage == ReviewStage.DOWNLOAD
    assert by_id["0001.pdf"].reasons == ["the site refused the request (HTTP 403)"]
    assert by_id["0001.pdf"].label is None
    assert by_id["0002.pdf"].stage == ReviewStage.EXTRACTION
    assert by_id["0003.pdf"].stage == ReviewStage.VALIDATION
    assert by_id["0003.pdf"].label is not None and by_id["0003.pdf"].price_check is None
    # The label's printed prices are not the ones Power to Choose lists.
    printed = FACTS["0004.pdf"]["printed_avg_price_cents"]
    assert by_id["0004.pdf"].stage == ReviewStage.VALIDATION
    assert by_id["0004.pdf"].reasons == [
        f"at 500 kWh the label prints {printed['500']}¢ but Power to Choose lists 20.5¢",
        f"at 1000 kWh the label prints {printed['1000']}¢ but Power to Choose lists 19.9¢",
        f"at 2000 kWh the label prints {printed['2000']}¢ but Power to Choose lists 19.6¢",
    ]
    assert by_id["0004.pdf"].label is not None and by_id["0004.pdf"].price_check is None
    # The extraction flagged the label, so it is held even though its values would pass every check.
    assert by_id["0006.pdf"].stage == ReviewStage.VALIDATION
    assert by_id["0006.pdf"].reasons == ["the extraction flagged this label: Two energy rates are printed."]
    assert by_id["0006.pdf"].label.flagged


def test_a_plan_whose_quoted_wording_is_not_in_its_label_goes_to_review():
    files = [file for file in FACTS if file != "0028.pdf"]
    with_a_rule = next(file for file in files if quoted_wordings(extract(file.encode(), ONCOR)))
    kind, wording = quoted_wordings(extract(with_a_rule.encode(), ONCOR))[0]

    def text_without_the_rule(pdf):
        return "Electricity Facts Label" if pdf == with_a_rule.encode() else read_text(pdf)

    plans, for_review, _ = process_plans([row_for(file) for file in files], download, extract, read_text=text_without_the_rule)

    assert len(plans) == len(files) - 1
    [held] = for_review
    assert held.ptc_id == with_a_rule
    assert held.stage == ReviewStage.VALIDATION
    assert held.reasons[0] == f'the wording quoted for the {kind} is not in the label\'s text: "{wording}"'
    assert held.label is not None and not held.kept_in_plans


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


def test_no_current_delivery_charges_from_fewer_than_five_labels():
    labels = [label for label in map(extraction_from_facts, FACTS.values()) if label.delivery_fixed_dollars]
    common = [label for label in labels if label.delivery_per_kwh_cents == ONCOR_CURRENT.per_kwh_cents]

    assert current_delivery_charges(common[:5]) == ONCOR_CURRENT
    with pytest.raises(ValueError, match="Too few"):
        current_delivery_charges(common[:4])  # all four agree, but four labels are not enough


def test_the_results_are_stored_and_read_back(db):
    rows = [row_for(file) for file in list(FACTS)[:40]]
    plans, for_review, delivery = process_plans(rows, download, extract, read_text=read_text)
    replace_all(db, plans, for_review, ONCOR, delivery)

    assert {plan.ptc_id for plan in load_plans(db)} == {plan.ptc_id for plan in plans}
    assert [item.ptc_id for item in load_plans_for_review(db)] == ["0028.pdf"]
    assert load_delivery_charges(db, ONCOR) == ONCOR_CURRENT


# --- A label that cannot be downloaded today, for a plan already stored ------------------------

EARLIER = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)  # noon in Texas on 3 December


def stored_earlier(files) -> dict:
    """The plans as an earlier run stored them."""
    plans, _, _ = process_plans([row_for(file) for file in files], download, extract, read_text=read_text)
    return {plan.ptc_id: plan.model_copy(update={"extracted_at": EARLIER}) for plan in plans}


def download_fails_for(*broken):
    def failing_download(url):
        if url in broken:
            raise DownloadError("the site is down for maintenance")
        return download(url)

    return failing_download


def test_a_stored_plan_is_kept_when_its_label_cannot_be_downloaded():
    files = list(FACTS)[:12]
    stored = stored_earlier(files)
    today = [row_for(file, cancellation_fee="150.00") for file in files]  # today's export row is what is stored
    plans, for_review, _ = process_plans(today, download_fails_for("0001.pdf"), extract, stored, read_text)

    by_id = {plan.ptc_id: plan for plan in plans}
    assert sorted(by_id) == files
    kept = by_id["0001.pdf"]
    assert kept.label == stored["0001.pdf"].label
    assert kept.extracted_at == EARLIER  # the day its label was read, not today
    assert kept.cancellation_fee == "150.00"
    assert by_id["0000.pdf"].extracted_at > EARLIER
    # It is also listed for review, so a person can see the download failed.
    [listed] = for_review
    assert listed.ptc_id == "0001.pdf" and listed.stage == ReviewStage.DOWNLOAD
    assert listed.reasons == ["the site is down for maintenance", "the label read on 2026-12-03 is kept"]
    assert listed.kept_in_plans


def test_a_plan_never_stored_goes_to_review_when_its_label_cannot_be_downloaded():
    files = list(FACTS)[:12]
    stored = stored_earlier(files[2:])
    today = [row_for(file) for file in files]
    plans, for_review, _ = process_plans(today, download_fails_for("0001.pdf"), extract, stored, read_text)

    assert "0001.pdf" not in {plan.ptc_id for plan in plans}
    [held] = for_review
    assert held.reasons == ["the site is down for maintenance"]
    assert not held.kept_in_plans


def test_a_stored_plan_is_not_kept_when_the_export_no_longer_lists_its_prices():
    files = list(FACTS)[:12]
    stored = stored_earlier(files)
    changed = AveragePrices(kwh_500=20.5, kwh_1000=19.9, kwh_2000=19.6)
    today = [row_for(file, **({"ptc_prices": changed} if file == "0001.pdf" else {})) for file in files]
    plans, for_review, _ = process_plans(today, download_fails_for("0001.pdf"), extract, stored, read_text)

    assert "0001.pdf" not in {plan.ptc_id for plan in plans}
    [held] = for_review
    assert held.stage == ReviewStage.DOWNLOAD
    assert held.reasons[0] == "the site is down for maintenance"
    assert held.reasons[1].startswith("the label read on 2026-12-03 is not kept: at 500 kWh the label prints")
    assert not held.kept_in_plans


def test_kept_labels_do_not_set_the_delivery_charges():
    files = list(FACTS)[:12]
    stored = stored_earlier(files)
    # Every label fails to download: the stored ones could stand in, but none of them is from today.
    with pytest.raises(ValueError, match="No label printed delivery charges today"):
        process_plans([row_for(file) for file in files], download_fails_for(*files), extract, stored, read_text)


def test_stored_plans_are_read_back_for_the_fallback_and_one_that_no_longer_fits_is_left_out(db):
    rows = [row_for(file) for file in list(FACTS)[:12]]
    plans, for_review, delivery = process_plans(rows, download, extract, read_text=read_text)
    replace_all(db, plans, for_review, ONCOR, delivery)
    assert load_stored_plans(db) == {plan.ptc_id: plan for plan in plans}

    # As if the model had gained a field since this row was stored.
    db.execute("UPDATE plans SET label = label - 'requires_paperless' WHERE ptc_id = '0003.pdf'")
    assert sorted(load_stored_plans(db)) == sorted(plan.ptc_id for plan in plans if plan.ptc_id != "0003.pdf")
