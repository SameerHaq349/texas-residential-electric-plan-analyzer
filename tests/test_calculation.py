import pytest

from datetime import datetime, timezone

from models import (
    AutoPayRule, BillCredit, BillCreditTier, EnergyChargeTier, ExtractedPlan, MinUsageFee, Plan,
    ProcessingFee, ProcessingFeeType, TDUValuesSource, TermWideTransaction, Validated, Validation,
    ValidationValues,
)
from calculation import (
    bill_credit_amount, bill_for_period, label_bill, label_price_cents, min_usage_fee_amount,
    tiered_energy_charge, total_cost,
)

TEXANS_CHOICE_TIERS = [
    EnergyChargeTier(from_kwh=0, to_kwh=1000, rate_cents=0.0),
    EnergyChargeTier(from_kwh=1000, to_kwh=None, rate_cents=14.0),
]


@pytest.mark.parametrize("kwh, expected", [(700, 0), (1000, 0), (1500, 70), (2000, 140)])
def test_texans_choice_tiers(kwh, expected):
    assert tiered_energy_charge(kwh, TEXANS_CHOICE_TIERS) == pytest.approx(expected)


def test_synthetic_three_tiers():
    tiers = [
        EnergyChargeTier(from_kwh=0, to_kwh=500, rate_cents=10.0),
        EnergyChargeTier(from_kwh=500, to_kwh=1000, rate_cents=12.0),
        EnergyChargeTier(from_kwh=1000, to_kwh=None, rate_cents=15.0),
    ]
    assert tiered_energy_charge(1200, tiers) == pytest.approx(140)


def credit(*tiers, additive=True):
    return BillCredit(additive=additive,
                      bill_credit_tiers=[BillCreditTier(from_kwh=k, cred_amt_dollars=a) for k, a in tiers])


@pytest.mark.parametrize("kwh, expected", [(999, 0), (1000, 125)])
def test_single_credit_threshold_is_inclusive(kwh, expected):
    assert bill_credit_amount(kwh, credit((1000, 125))) == expected


@pytest.mark.parametrize("kwh, expected", [(999, 0), (1999, 35), (2000, 50)])
def test_constellation_stacked_credits(kwh, expected):
    assert bill_credit_amount(kwh, credit((1000, 35), (2000, 15))) == expected


def test_non_additive_credit_takes_highest():
    assert bill_credit_amount(2000, credit((1000, 35), (2000, 50), additive=False)) == 50


@pytest.mark.parametrize("kwh, expected", [(399, 4.99), (400, 0)])
def test_min_usage_fee(kwh, expected):
    assert min_usage_fee_amount(kwh, MinUsageFee(up_to_kwh=400, fee_dollars=4.99)) == expected


def plan(**overrides) -> ExtractedPlan:
    fields = dict(
        base_charge_dollars=0.0, tdu_values_source=TDUValuesSource.LISTED,
        energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=10.0)],
        printed_prices=ValidationValues(),
    )
    fields.update(overrides)
    return ExtractedPlan(**fields)


def test_label_bill_assumes_autopay_on():
    p = plan(autopay_rules=[
        AutoPayRule(autopay_enabled=True, bill_impact=-5.0),   # credit when on: applied
        AutoPayRule(autopay_enabled=False, bill_impact=5.0),   # fee when off: not applied
    ])
    assert label_bill(p, 4.06, 6.8673, 1000) == pytest.approx(4.06 + 68.673 + 100 - 5)


def test_label_bill_spreads_one_time_and_skips_claims():
    p = plan(term_wide_transaction=[
        TermWideTransaction(amount_dollars=49.99, months_passed=0, claim_required=False, label_spread_months=12),
        TermWideTransaction(amount_dollars=-100, months_passed=0, claim_required=True, label_spread_months=None),
    ])
    assert label_bill(p, 0, 0, 1000) == pytest.approx(100 + 49.99 / 12)


def test_just_energy_bundle_matches_label():
    # Just Energy Sustainable Living Bundle 3: label prints 10.8 / 10 / 9.6
    p = plan(
        energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=2.3)],
        term_wide_transaction=[TermWideTransaction(
            amount_dollars=49.99, months_passed=0, claim_required=False, label_spread_months=12)],
    )
    assert label_price_cents(p, 4.06, 6.8673, 500) == pytest.approx(10.8, abs=0.05)
    assert label_price_cents(p, 4.06, 6.8673, 1000) == pytest.approx(10.0, abs=0.05)
    assert label_price_cents(p, 4.06, 6.8673, 2000) == pytest.approx(9.6, abs=0.05)


# Real bill (ranking)

def stored(extracted: ExtractedPlan) -> Plan:
    v = ValidationValues()
    return Plan(
        provider_name="REP", plan_name="P", utility="ONCOR ELECTRIC DELIVERY COMPANY", efl_url="x",
        term_months=12, renewable_percentage=None, extracted=extracted,
        tdu_base_charge_dollars=4.06, tdu_usage_charge_cents=6.8673,
        validation=Validation(validated=Validated.PASSED, export_values=v, extracted_values=v, calculated_values=v),
        extracted_at=datetime.now(timezone.utc),
    )


def test_real_bill_charges_one_time_up_front_not_spread():
    p = stored(plan(term_wide_transaction=[
        TermWideTransaction(amount_dollars=49.99, months_passed=0, claim_required=False, label_spread_months=12),
    ]))
    base = 4.06 + 68.673 + 100
    assert bill_for_period(p, 1000, 1, customer_autopay=True) == pytest.approx(base + 49.99)
    assert bill_for_period(p, 1000, 2, customer_autopay=True) == pytest.approx(base)


def test_real_bill_applies_processing_fee_last():
    # Octopus-style: $5 autopay credit, 2% card fee on the whole bill
    p = stored(plan(
        autopay_rules=[AutoPayRule(autopay_enabled=True, bill_impact=-5.0)],
        processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=2.0),
    ))
    subtotal = 4.06 + 68.673 + 100 - 5
    assert bill_for_period(p, 1000, 1, customer_autopay=True) == pytest.approx(subtotal * 1.02)


def test_total_cost_sums_each_period_with_its_contract_month():
    p = stored(plan(
        bill_credit=credit((1000, 125)),
        term_wide_transaction=[TermWideTransaction(amount_dollars=-100, months_passed=1, claim_required=True)],
    ))
    usages = [800, 1200, 1000]
    expected = sum(4.06 + 6.8673 * u / 100 + 0.10 * u for u in usages) - 125 - 125 - 100
    assert total_cost(p, usages, customer_autopay=True) == pytest.approx(expected)


def test_texans_choice_label_prices_from_its_terms():
    # Texans Choice: $135 base, 0¢ up to 1,000 kWh, 14¢ above, delivery bundled (TDU 0 and 0)
    p = plan(base_charge_dollars=135.0, tdu_values_source=TDUValuesSource.BUNDLED,
             energy_charge_tiers=TEXANS_CHOICE_TIERS)
    assert label_price_cents(p, 0, 0, 500) == pytest.approx(27.0)
    assert label_price_cents(p, 0, 0, 1000) == pytest.approx(13.5)
    assert label_price_cents(p, 0, 0, 2000) == pytest.approx(13.75)


def test_label_bill_skips_a_claim_required_credit_even_if_it_has_a_spread():
    p = plan(term_wide_transaction=[
        TermWideTransaction(amount_dollars=-120, months_passed=0, claim_required=True, label_spread_months=12),
    ])
    assert label_bill(p, 0, 0, 1000) == pytest.approx(100)


def test_real_bill_includes_base_charge():
    p = stored(plan(base_charge_dollars=4.95))
    assert bill_for_period(p, 1000, 1, customer_autopay=True) == pytest.approx(4.06 + 68.673 + 100 + 4.95)


@pytest.mark.parametrize("kwh, fee", [(399, 4.99), (400, 0)])
def test_real_bill_includes_min_usage_fee(kwh, fee):
    # Amigo / Just Energy / Tara: $4.99 when usage is below 400 kWh
    p = stored(plan(min_usage_fee=MinUsageFee(up_to_kwh=400, fee_dollars=4.99)))
    usage_part = 4.06 + 6.8673 * kwh / 100 + 0.10 * kwh
    assert bill_for_period(p, kwh, 1, customer_autopay=True) == pytest.approx(usage_part + fee)


@pytest.mark.parametrize("customer_autopay, adjustment", [(True, -5.0), (False, 5.0)])
def test_real_bill_follows_the_customers_autopay_setting(customer_autopay, adjustment):
    # Octopus-style credit when on, Direct Energy-style fee when off
    p = stored(plan(autopay_rules=[
        AutoPayRule(autopay_enabled=True, bill_impact=-5.0),
        AutoPayRule(autopay_enabled=False, bill_impact=5.0),
    ]))
    base = 4.06 + 68.673 + 100
    assert bill_for_period(p, 1000, 1, customer_autopay=customer_autopay) == pytest.approx(base + adjustment)


def test_real_bill_flat_processing_fee():
    p = stored(plan(processing_fee=ProcessingFee(type=ProcessingFeeType.FLAT_DOLLARS, value=3.5)))
    assert bill_for_period(p, 1000, 1, customer_autopay=True) == pytest.approx(4.06 + 68.673 + 100 + 3.5)


def test_percent_fee_is_never_negative_when_credits_exceed_the_bill():
    # 100 kWh costs about $20.93; a $125 credit takes the bill below zero. A 2% fee on a
    # negative bill would be a second credit, so the fee is charged on $0 instead.
    p = stored(plan(
        bill_credit=credit((0, 125)),
        processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=2.0),
    ))
    subtotal = 4.06 + 6.8673 + 10 - 125
    assert bill_for_period(p, 100, 1, customer_autopay=True) == pytest.approx(subtotal)


def test_total_cost_counts_contract_months_from_one():
    # months_passed=2 lands on the third bill: inside a 3-bill timeframe, outside a 2-bill one.
    p = stored(plan(term_wide_transaction=[
        TermWideTransaction(amount_dollars=-100, months_passed=2, claim_required=True),
    ]))
    one_bill = 4.06 + 68.673 + 100
    assert total_cost(p, [1000, 1000, 1000], customer_autopay=True) == pytest.approx(3 * one_bill - 100)
    assert total_cost(p, [1000, 1000], customer_autopay=True) == pytest.approx(2 * one_bill)
