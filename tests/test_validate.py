"""The checks on an extraction that need no arithmetic."""

from analysis.validate_labels import extraction_from_facts, load_facts
from daily_job.validate import (
    export_price_problems,
    flag_problems,
    label_text,
    quoted_wordings,
    structure_problems,
    wording_problems,
)
from models import AveragePrices, DeliveryTreatment, EnergyTier, OneTimeCredit, PtcRow, UsageCredit


def row_for(label, **changes) -> PtcRow:
    values = dict(
        ptc_id="1",
        utility="ONCOR ELECTRIC DELIVERY COMPANY",
        provider="Example Energy",
        plan_name="Example 12",
        term_months=label.term_months,
        efl_url="https://example.com/efl.pdf",
        enroll_url=None,
        renewable_percent=None,
        cancellation_fee=None,
        ptc_prices=AveragePrices(kwh_500=1, kwh_1000=1, kwh_2000=1),
    )
    return PtcRow(**(values | changes))


def a_label():
    """A real label with a usage credit and printed delivery charges (Chariot, 0037)."""
    facts = next(f for f in load_facts() if f["file"] == "0037.pdf")
    return extraction_from_facts(facts)


def test_every_hand_typed_label_has_no_problems():
    for facts in load_facts():
        label = extraction_from_facts(facts)
        assert structure_problems(label, row_for(label)) == [], facts["file"]


def test_no_hand_typed_label_is_flagged():
    for facts in load_facts():
        assert flag_problems(extraction_from_facts(facts)) == [], facts["file"]


def test_a_flag_or_an_unhandled_rule_is_a_problem():
    sentence = "A $3.95 fee applies to each credit card payment."
    reason = "The card fee is a flat amount, which the card fee field cannot hold."

    both = a_label().model_copy(update={"flagged": True, "flag_reason": reason, "unhandled_rules": [sentence]})
    assert flag_problems(both) == [
        f'the label has a rule that fits no field: "{sentence}"',
        f"the extraction flagged this label: {reason}",
    ]

    # Either one alone is enough.
    only_sentence = a_label().model_copy(update={"unhandled_rules": [sentence]})
    assert flag_problems(only_sentence) == [f'the label has a rule that fits no field: "{sentence}"']
    only_flag = a_label().model_copy(update={"flagged": True, "flag_reason": "Two energy rates are printed."})
    assert flag_problems(only_flag) == ["the extraction flagged this label: Two energy rates are printed."]
    no_reason = a_label().model_copy(update={"flagged": True})
    assert flag_problems(no_reason) == ["the extraction flagged this label: no reason was given"]


def test_label_prices_must_be_the_ones_power_to_choose_lists():
    label = a_label()
    prices = label.printed_prices
    assert export_price_problems(label, row_for(label, ptc_prices=prices)) == []

    # A whole number on the label ("12") and the export's dollars turned into cents are the same price.
    whole = label.model_copy(update={"printed_prices": AveragePrices(kwh_500=12.0, kwh_1000=11.0, kwh_2000=10.0)})
    listed = AveragePrices(kwh_500=round(0.12 * 100, 4), kwh_1000=round(0.11 * 100, 4), kwh_2000=round(0.10 * 100, 4))
    assert export_price_problems(whole, row_for(whole, ptc_prices=listed)) == []

    # GoodEnergy 24 on 3 Dec 2026: the label printed 15.6 / 14.7 / 14.3, the export 16.5 / 15.6 / 15.1.
    stale = label.model_copy(update={"printed_prices": AveragePrices(kwh_500=15.6, kwh_1000=14.7, kwh_2000=14.3)})
    listed = AveragePrices(kwh_500=16.5, kwh_1000=15.6, kwh_2000=15.1)
    assert export_price_problems(stale, row_for(stale, ptc_prices=listed)) == [
        "at 500 kWh the label prints 15.6¢ but Power to Choose lists 16.5¢",
        "at 1000 kWh the label prints 14.7¢ but Power to Choose lists 15.6¢",
        "at 2000 kWh the label prints 14.3¢ but Power to Choose lists 15.1¢",
    ]

    # One level differing is enough.
    listed = AveragePrices(kwh_500=15.6, kwh_1000=14.8, kwh_2000=14.3)
    assert export_price_problems(stale, row_for(stale, ptc_prices=listed)) == [
        "at 1000 kWh the label prints 14.7¢ but Power to Choose lists 14.8¢"
    ]


def test_term_must_match_power_to_choose():
    label = a_label()
    [problem] = structure_problems(label, row_for(label, term_months=label.term_months + 12))
    assert "Power to Choose lists" in problem


def test_energy_tiers_must_start_at_zero_follow_on_and_end_open():
    label = a_label()
    label.energy_tiers = []
    assert structure_problems(label, row_for(label)) == ["there is no energy charge"]

    label.energy_tiers = [EnergyTier(from_kwh=0, to_kwh=500, rate_cents=10), EnergyTier(from_kwh=600, to_kwh=None, rate_cents=12)]
    assert structure_problems(label, row_for(label)) == ["the energy tiers do not follow on from each other"]

    label.energy_tiers = [EnergyTier(from_kwh=0, to_kwh=1000, rate_cents=10)]
    assert structure_problems(label, row_for(label)) == ["the last energy tier has an upper limit"]


def test_delivery_numbers_must_agree_with_the_treatment():
    label = a_label()
    label.delivery_per_kwh_cents = None
    assert len(structure_problems(label, row_for(label))) == 1

    label = a_label()
    label.delivery_treatment = DeliveryTreatment.PASSED_THROUGH_NOT_PRINTED
    assert len(structure_problems(label, row_for(label))) == 1


def test_amounts_thresholds_and_bill_numbers_must_make_sense():
    label = a_label()
    label.usage_credits = [UsageCredit(min_kwh=0, amount_dollars=-125, label_wording="x")]
    label.one_time_credits = [
        OneTimeCredit(amount_dollars=100, bill_number=label.term_months + 1, must_be_claimed=True, label_wording="x")
    ]
    problems = structure_problems(label, row_for(label))
    assert len(problems) == 3


# --- the wording check ----------------------------------------------------------------------------


def with_one_credit(wording: str):
    label = a_label()
    label.usage_credits = [UsageCredit(min_kwh=1000, amount_dollars=100, label_wording=wording)]
    return label


LABEL_TEXT = """Electricity Facts Label
Usage Credit: A $100.00 bill credit applies when
usage  is 1,000 kWh or more in a billing cycle."""


def test_a_quoted_wording_is_found_whatever_the_spacing_and_line_breaks():
    label = with_one_credit("A $100.00 bill credit applies when usage is 1,000 kWh or more in a billing cycle.")
    assert wording_problems(label, LABEL_TEXT) == []
    # Words the PDF's text runs together are still found.
    assert wording_problems(label, LABEL_TEXT.replace("bill credit", "billcredit")) == []


def test_a_wording_that_is_not_in_the_label_is_a_problem():
    reworded = "A $100 bill credit applies when usage is 1,000 kWh or more."
    assert wording_problems(with_one_credit(reworded), LABEL_TEXT) == [
        f'the wording quoted for the usage credit is not in the label\'s text: "{reworded}"'
    ]
    # Two parts of the label joined into one quote are not the label's words either.
    joined = "Usage Credit: usage is 1,000 kWh or more in a billing cycle."
    assert len(wording_problems(with_one_credit(joined), LABEL_TEXT)) == 1


def test_a_rule_that_quotes_nothing_is_a_problem():
    assert wording_problems(with_one_credit("  "), LABEL_TEXT) == ["the usage credit quotes no wording from the label"]


def test_a_label_with_no_rules_has_nothing_to_check():
    label = a_label()
    label.usage_credits = []
    assert quoted_wordings(label) == []
    assert wording_problems(label, "") == []


def test_a_file_that_is_not_a_readable_pdf_has_no_text():
    assert label_text(b"not a PDF") == ""
    wording = "A $100.00 bill credit applies."
    assert len(wording_problems(with_one_credit(wording), label_text(b"not a PDF"))) == 1
