import pytest

from models import EnergyChargeTier, ExtractedPlan, ValidationValues, TDUValuesSource, Validated
from pipeline.ptc import PtcPlan
from pipeline.tdu import ResolvedPlan
from pipeline.validate import agrees, decide, tolerance, validate_all


@pytest.mark.parametrize("printed, expected", [(14.5, 0.05), (10.0, 0.05), (7.15, 0.005), (13.1499, 0.00005)])
def test_tolerance_follows_printed_precision(printed, expected):
    assert tolerance(printed) == pytest.approx(expected)


def test_agrees_within_half_a_printed_unit():
    assert agrees(10.8125, 10.8)       # Just Energy bundle at 500 kWh
    assert not agrees(10.86, 10.8)
    assert not agrees(None, 10.8)


A = ValidationValues(kwh_500=20.0, kwh_1000=7.1, kwh_2000=13.1)
B = ValidationValues(kwh_500=21.5, kwh_1000=8.6, kwh_2000=14.6)
C = ValidationValues(kwh_500=30.0, kwh_1000=30.0, kwh_2000=30.0)


@pytest.mark.parametrize("calc, label, export, expected", [
    (A, A, A, Validated.PASSED),
    (A, A, B, Validated.PASS_FLAGGED),   # export stale
    (A, B, A, Validated.PASS_FLAGGED),   # printed prices misread
    (B, A, A, Validated.FAIL),           # formula misread
    (A, B, C, Validated.FAIL),           # nothing agrees
    (A, A, ValidationValues(), Validated.PASS_FLAGGED),  # no export prices
])
def test_decision_table(calc, label, export, expected):
    status, _ = decide(calc, label, export)
    assert status == expected


def resolved(rate_cents: float, printed: ValidationValues, export: ValidationValues) -> ResolvedPlan:
    return ResolvedPlan(
        plan=PtcPlan(provider_name="REP", plan_name=str(rate_cents), utility="ONCOR ELECTRIC DELIVERY COMPANY",
                     term_months=12, renewable_percentage=None, efl_url="x", export_prices=export),
        extracted=ExtractedPlan(
            base_charge_dollars=0.0, tdu_values_source=TDUValuesSource.LISTED,
            tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
            energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=rate_cents)],
            printed_prices=printed,
        ),
        tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
    )


def test_validate_all_stores_passes_and_fails_the_rest():
    # 10¢ energy + Oncor: 17.7 / 17.3 / 17.1
    right = ValidationValues(kwh_500=17.7, kwh_1000=17.3, kwh_2000=17.1)
    good = resolved(10.0, right, right)
    bad = resolved(12.0, right, right)  # formula misread by 2¢

    stored, failures = validate_all([good, bad])

    assert [s.plan_name for s in stored] == ["10.0"]
    assert stored[0].validation.validated == Validated.PASSED
    assert stored[0].validation.export_values == right
    assert [f.plan.plan_name for f in failures] == ["12.0"]
    assert failures[0].step == "validate"


def test_all_three_usage_levels_must_agree():
    off_at_2000 = ValidationValues(kwh_500=20.0, kwh_1000=7.1, kwh_2000=14.6)
    status, _ = decide(off_at_2000, A, A)
    assert status == Validated.FAIL


# ---------------------------------------------------------------------------
# What the price check can and cannot see.
#
# The check recomputes the label's prices at 500 / 1,000 / 2,000 kWh, so it only catches an
# extraction error that moves one of those three numbers. These tests pin both halves, using a
# 15.5¢ plan on Oncor delivery whose label prices are printed to one decimal.
# ---------------------------------------------------------------------------

from models import (  # noqa: E402
    AutoPayRule, BillCredit, BillCreditTier, MinUsageFee, ProcessingFee, ProcessingFeeType,
    TermWideTransaction,
)
from pipeline.validate import calculated_prices  # noqa: E402


def extraction(**overrides) -> ExtractedPlan:
    fields = dict(
        base_charge_dollars=0.0, tdu_values_source=TDUValuesSource.LISTED,
        tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
        energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=15.5)],
        printed_prices=ValidationValues(),
    )
    fields.update(overrides)
    return ExtractedPlan(**fields)


def credit(kwh: int, dollars: float) -> BillCredit:
    return BillCredit(additive=True, bill_credit_tiers=[BillCreditTier(from_kwh=kwh, cred_amt_dollars=dollars)])


def one_time(dollars: float, spread: int | None, claim: bool = False) -> list[TermWideTransaction]:
    return [TermWideTransaction(amount_dollars=dollars, months_passed=0, claim_required=claim,
                                label_spread_months=spread)]


def status_when_label_is(truth: ExtractedPlan, extracted: ExtractedPlan) -> Validated:
    """The label and export print the true plan's prices; the pipeline extracted `extracted`."""
    def as_resolved(e: ExtractedPlan, prices: ValidationValues) -> ResolvedPlan:
        return ResolvedPlan(
            plan=PtcPlan(provider_name="REP", plan_name="P", utility="ONCOR ELECTRIC DELIVERY COMPANY",
                         term_months=12, renewable_percentage=None, efl_url="x", export_prices=prices),
            extracted=e.model_copy(update={"printed_prices": prices}),
            tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
        )
    exact = calculated_prices(as_resolved(truth, ValidationValues()))
    printed = ValidationValues(**{level: round(price, 1) for level, price in exact.model_dump().items()})
    stored, failures = validate_all([as_resolved(extracted, printed)])
    return stored[0].validation.validated if stored else Validated.FAIL


PLAIN = extraction()
WITH_CREDIT = extraction(bill_credit=credit(1000, 125))


@pytest.mark.parametrize("truth, extracted", [
    (PLAIN, extraction(energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=15.6)])),  # rate off by 0.1¢
    (PLAIN, extraction(base_charge_dollars=4.95)),                                              # invented base charge
    (extraction(autopay_rules=[AutoPayRule(autopay_enabled=True, bill_impact=-5.0)]), PLAIN),    # autopay credit missed
    (WITH_CREDIT, PLAIN),                                                                        # credit missed
    (WITH_CREDIT, extraction(bill_credit=credit(1000, 100))),                                    # credit amount wrong
    (WITH_CREDIT, extraction(bill_credit=credit(1001, 125))),                                    # Spark: "greater than 1,000"
    (extraction(term_wide_transaction=one_time(49.99, 12)), PLAIN),                              # $49.99 fee missed
])
def test_price_check_catches(truth, extracted):
    assert status_when_label_is(truth, extracted) == Validated.FAIL


@pytest.mark.parametrize("truth, extracted", [
    (WITH_CREDIT, extraction(bill_credit=credit(600, 125))),                                    # threshold between sample points
    (extraction(min_usage_fee=MinUsageFee(up_to_kwh=400, fee_dollars=4.99)), PLAIN),             # min fee missed
    (PLAIN, extraction(min_usage_fee=MinUsageFee(up_to_kwh=500, fee_dollars=9.95))),             # min fee invented
    (PLAIN, extraction(processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=2.0))),  # fee invented
    (PLAIN, extraction(term_wide_transaction=one_time(-100, None, claim=True))),                 # claim credit invented
    (extraction(term_wide_transaction=one_time(49.99, 12)),
     extraction(term_wide_transaction=one_time(99.98, 24))),                                     # amount and spread both doubled
])
def test_price_check_cannot_see(truth, extracted):
    """Known limits, not desired behaviour: these wrong extractions reproduce the label's three
    prices exactly. pipeline/quotes.py and the eval set exist to cover them. If one of these
    starts failing the price check, that is an improvement: move it to the test above."""
    assert status_when_label_is(truth, extracted) == Validated.PASSED


def test_quote_problems_flag_a_plan_that_passed_the_price_check():
    right = ValidationValues(kwh_500=17.7, kwh_1000=17.3, kwh_2000=17.1)
    r = resolved(10.0, right, right).model_copy(update={"quote_problems": ["2% fee: quote not found"]})
    stored, failures = validate_all([r])
    assert failures == []
    assert stored[0].validation.validated == Validated.PASS_FLAGGED
    assert stored[0].validation.reasons == ["2% fee: quote not found"]


def test_quote_problems_do_not_change_a_price_check_failure():
    right = ValidationValues(kwh_500=17.7, kwh_1000=17.3, kwh_2000=17.1)
    r = resolved(12.0, right, right).model_copy(update={"quote_problems": ["something"]})
    stored, failures = validate_all([r])
    assert stored == []
    assert failures[0].step == "validate"
