"""The checks on an extraction that need no arithmetic."""

from analysis.validate_labels import extraction_from_facts, load_facts
from daily_job.validate import structure_problems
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
