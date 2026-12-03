"""The eval's comparison must itself be right: a comparison that calls everything equal measures nothing."""

from datetime import date

from evals.run_eval import comparable, diff
from models import (
    AutoPayRule, BillCredit, BillCreditTier, EnergyChargeTier, ExtractedPlan, MinUsageFee, ProcessingFee,
    ProcessingFeeType, TDUValuesSource, TermWideTransaction, ValidationValues,
)


def plan(**overrides) -> ExtractedPlan:
    fields = dict(
        base_charge_dollars=0.0, tdu_values_source=TDUValuesSource.LISTED,
        tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
        energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=15.5, source_quote="15.5¢")],
        bill_credit=BillCredit(additive=True, bill_credit_tiers=[BillCreditTier(from_kwh=1000, cred_amt_dollars=125.0)]),
        printed_prices=ValidationValues(kwh_500=23.2, kwh_1000=10.3, kwh_2000=16.5),
        issue_date=date(2026, 11, 20), cancellation_fee="$150",
    )
    fields.update(overrides)
    return ExtractedPlan(**fields)


def credit(*tiers, additive=True) -> BillCredit:
    return BillCredit(additive=additive, bill_credit_tiers=[BillCreditTier(from_kwh=k, cred_amt_dollars=a) for k, a in tiers])


def fields_that_differ(**overrides) -> list[str]:
    return [field for field, _, _ in diff(plan(), plan(**overrides))]


def test_identical_plans_have_no_differences():
    assert diff(plan(), plan()) == []


def test_free_text_is_not_compared():
    other = plan(cancellation_fee="150 dollars",
                 energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=15.5, source_quote="Energy Charge 15.5")])
    assert diff(plan(), other) == []


def test_every_pricing_field_is_compared():
    assert fields_that_differ(base_charge_dollars=4.95) == ["base_charge_dollars"]
    assert fields_that_differ(tdu_usage_charge_cents=6.87) == ["tdu_usage_charge_cents"]
    assert fields_that_differ(energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=15.6)]) == ["energy_charge_tiers"]
    assert fields_that_differ(bill_credit=credit((600, 125.0))) == ["bill_credit_tiers"]
    assert fields_that_differ(bill_credit=None) == ["bill_credit_tiers"]
    assert fields_that_differ(min_usage_fee=MinUsageFee(up_to_kwh=400, fee_dollars=4.99)) == ["min_usage_fee"]
    assert fields_that_differ(processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=2.0)) == ["processing_fee"]
    assert fields_that_differ(autopay_rules=[AutoPayRule(autopay_enabled=True, bill_impact=-5.0)]) == ["autopay_rules"]
    assert fields_that_differ(printed_prices=ValidationValues(kwh_500=23.2, kwh_1000=10.4, kwh_2000=16.5)) == ["printed_prices"]
    assert fields_that_differ(issue_date=date(2026, 11, 21)) == ["issue_date"]


def test_claim_flag_and_landing_month_are_compared():
    def with_one_time(**changes) -> ExtractedPlan:
        fields = dict(amount_dollars=-100.0, months_passed=6, claim_required=True)
        fields.update(changes)
        return plan(term_wide_transaction=[TermWideTransaction(**fields)])

    assert diff(with_one_time(), with_one_time()) == []
    assert [f for f, _, _ in diff(with_one_time(), with_one_time(claim_required=False))] == ["term_wide_transaction"]
    assert [f for f, _, _ in diff(with_one_time(), with_one_time(months_passed=0))] == ["term_wide_transaction"]


def test_tdu_source_is_compared_and_zero_equals_null_for_bundled():
    bundled_null = plan(tdu_values_source=TDUValuesSource.BUNDLED, tdu_base_charge_dollars=None, tdu_usage_charge_cents=None)
    bundled_zero = plan(tdu_values_source=TDUValuesSource.BUNDLED, tdu_base_charge_dollars=0.0, tdu_usage_charge_cents=0.0)
    assert diff(bundled_null, bundled_zero) == []
    assert "tdu_values_source" in [f for f, _, _ in diff(plan(), bundled_null)]


def test_additive_flag_only_matters_with_more_than_one_credit():
    assert diff(plan(bill_credit=credit((1000, 125.0), additive=True)),
                plan(bill_credit=credit((1000, 125.0), additive=False))) == []
    stacked = [(1000, 35.0), (2000, 15.0)]  # Constellation
    assert [f for f, _, _ in diff(plan(bill_credit=credit(*stacked, additive=True)),
                                  plan(bill_credit=credit(*stacked, additive=False)))] == ["bill_credit_additive"]


def test_order_of_rules_does_not_matter():
    a = plan(bill_credit=credit((1000, 35.0), (2000, 15.0)))
    b = plan(bill_credit=credit((2000, 15.0), (1000, 35.0)))
    assert diff(a, b) == []


def test_comparable_covers_every_field_of_the_schema():
    # If a field is added to ExtractedPlan, the eval must decide whether to compare it.
    compared_or_skipped = set(comparable(plan())) | {"bill_credit", "cancellation_fee"}
    covered = {"bill_credit_tiers", "bill_credit_additive"}
    assert set(ExtractedPlan.model_fields) <= compared_or_skipped
    assert covered <= compared_or_skipped
