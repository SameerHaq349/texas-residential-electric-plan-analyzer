"""Tests for calculation.py. Every number comes from a real label in the Step 1 set; the file is named in each test."""

import pytest

from analysis.validate_labels import check_label, check_worked_examples, load_facts
from calculation import (
    EnergyTier,
    MinimumUsageFee,
    OneTimeItem,
    Plan,
    Shopper,
    UsageCredit,
    energy_charge,
    label_average_price_cents,
    minimum_usage_fee,
    term_bills,
    usage_credit,
)

ONCOR = {"delivery_fixed_dollars": 4.06, "delivery_per_kwh_cents": 6.8673}


def one_rate(cents: float) -> tuple[EnergyTier, ...]:
    return (EnergyTier(0, None, cents),)


AUTOPAY_BANK = Shopper(on_autopay=True, pays_by_card=False, claims_credits=True)
AUTOPAY_CARD = Shopper(on_autopay=True, pays_by_card=True, claims_credits=True)
NO_AUTOPAY = Shopper(on_autopay=False, pays_by_card=False, claims_credits=True)
NO_CLAIMS = Shopper(on_autopay=True, pays_by_card=False, claims_credits=False)

# --- plans typed from real labels -------------------------------------------------------------

RELIANT_POWER_ON_7 = Plan(5.00, one_rate(5.0296), **ONCOR)  # 0003.pdf
EXPRESS_FLASH_VALUE_18 = Plan(0, one_rate(12.3267), **ONCOR, usage_credits=(UsageCredit(1000, 125.00),))  # 0002.pdf
RHYTHM_DIGITAL_CHOICE_6 = Plan(0, one_rate(4.176), **ONCOR, autopay_credit_dollars=5.00)  # 0021.pdf
CONSTELLATION_36 = Plan(  # 0038.pdf: two credits that add together
    0, one_rate(10.12), **ONCOR, usage_credits=(UsageCredit(1000, 35.00), UsageCredit(2000, 15.00))
)
TEXAS_INSTANT_12 = Plan(  # 0040.pdf: $135 covers the first 1,000 kWh, delivery is inside the plan's charges
    135.00, (EnergyTier(0, 1000, 0.0), EnergyTier(1000, None, 14.00)), 0.0, 0.0
)
TRIEAGLE_SIMPLE_SAVINGS_12 = Plan(4.95, one_rate(14.7), 0.0, 0.0)  # 0089.pdf: no delivery lines at all
JUST_ENERGY_BUNDLE_3 = Plan(  # 0145.pdf: $49.99 once, printed prices include 1/12 of it
    0, one_rate(2.3), **ONCOR, one_time_items=(OneTimeItem(49.99, 1, must_be_claimed=False, label_spread_months=12),)
)
JUST_ENERGY_SMART_CHOICE_12 = Plan(  # 0127.pdf
    0,
    one_rate(15.5),
    **ONCOR,
    usage_credits=(UsageCredit(1000, 125.00),),
    minimum_usage_fee=MinimumUsageFee(waived_at_kwh=400, amount_dollars=4.99),
)
SMARTGREEN_9 = Plan(  # 0032.pdf: two $100 credits the shopper has to claim
    4.95,
    one_rate(5.30),
    **ONCOR,
    one_time_items=(
        OneTimeItem(-100.00, 1, must_be_claimed=True, label_spread_months=None),
        OneTimeItem(-100.00, 7, must_be_claimed=True, label_spread_months=None),
    ),
)
INFUSE_ESSENTIAL_36 = Plan(2.00, one_rate(5.971), **ONCOR, no_autopay_fee_dollars=5.00)  # 0069.pdf
OCTOPUS_SIMPLE_12 = Plan(  # 0091.pdf: prints its own delivery rate
    0.00, one_rate(5.3117), 4.06, 6.97, autopay_credit_dollars=5.00, card_fee_percent=2.0
)


# --- the pieces --------------------------------------------------------------------------------


def test_energy_charge_with_one_rate():
    assert energy_charge(one_rate(5.0296), 500) == pytest.approx(25.148)  # 500 x 5.0296 cents


@pytest.mark.parametrize("kwh, dollars", [(500, 0.0), (1000, 0.0), (1001, 0.14), (2000, 140.0)])
def test_energy_charge_with_tiers_charges_only_the_kwh_inside_each_tier(kwh, dollars):
    assert energy_charge(TEXAS_INSTANT_12.energy_tiers, kwh) == pytest.approx(dollars)


@pytest.mark.parametrize("kwh, dollars", [(999, 0.0), (1000, 125.0), (2000, 125.0)])
def test_usage_credit_starts_at_its_minimum(kwh, dollars):
    assert usage_credit(EXPRESS_FLASH_VALUE_18.usage_credits, kwh) == dollars


@pytest.mark.parametrize("kwh, dollars", [(999, 0.0), (1000, 35.0), (1999, 35.0), (2000, 50.0)])
def test_usage_credits_add_together(kwh, dollars):
    assert usage_credit(CONSTELLATION_36.usage_credits, kwh) == dollars


@pytest.mark.parametrize("kwh, dollars", [(0, 4.99), (399, 4.99), (400, 0.0), (1000, 0.0)])
def test_minimum_usage_fee_is_waived_at_its_limit(kwh, dollars):
    assert minimum_usage_fee(JUST_ENERGY_SMART_CHOICE_12.minimum_usage_fee, kwh) == dollars


def test_no_minimum_usage_fee_when_the_plan_has_none():
    assert minimum_usage_fee(None, 0) == 0.0


# --- the label's own calculation ---------------------------------------------------------------


@pytest.mark.parametrize(
    "plan, printed",
    [
        (RELIANT_POWER_ON_7, (13.7, 12.8, 12.3)),
        (EXPRESS_FLASH_VALUE_18, (20.0, 7.1, 13.1)),
        (RHYTHM_DIGITAL_CHOICE_6, (10.9, 10.9, 11.0)),
        (CONSTELLATION_36, (17.8, 13.9, 14.7)),
        (TEXAS_INSTANT_12, (27.0, 13.5, 13.8)),
        (TRIEAGLE_SIMPLE_SAVINGS_12, (15.7, 15.2, 14.9)),
        (JUST_ENERGY_BUNDLE_3, (10.8, 10.0, 9.6)),
        (JUST_ENERGY_SMART_CHOICE_12, (23.2, 10.3, 16.3)),
        (SMARTGREEN_9, (14.0, 13.1, 12.6)),  # the two claimed credits are not in the printed prices
        (INFUSE_ESSENTIAL_36, (14.1, 13.4, 13.1)),  # the no-autopay fee is not in the printed prices
        (OCTOPUS_SIMPLE_12, (12.1, 12.2, 12.2)),  # autopay credit is in, the card fee is not
    ],
)
def test_label_price_matches_the_price_printed_on_the_label(plan, printed):
    for kwh, printed_cents in zip((500, 1000, 2000), printed):
        assert label_average_price_cents(plan, kwh) == pytest.approx(printed_cents, abs=0.05 + 1e-9)


def test_every_label_in_the_step_1_set_matches_its_printed_prices():
    all_facts = load_facts()
    assert len(all_facts) == 145
    not_matching = [f["file"] for f in all_facts if check_label(f)["match"] != "yes"]
    assert not_matching == []


def test_every_example_bill_printed_on_a_label_matches_to_the_cent():
    results = [(f["file"], r) for f in load_facts() for r in check_worked_examples(f)]
    assert len(results) == 30  # 5 Infuse and 5 Revolution labels, 3 examples each
    assert [r for r in results if not r[1][-1]] == []


# --- what a shopper is actually billed ---------------------------------------------------------


def test_plain_plan_bills_the_same_formula_every_month():
    # 5.00 + 500 x 5.0296c + 4.06 + 500 x 6.8673c = 5.00 + 25.148 + 4.06 + 34.3365
    assert term_bills(RELIANT_POWER_ON_7, [500, 500], AUTOPAY_BANK) == pytest.approx([68.5445, 68.5445])


def test_fee_for_not_being_on_autopay():
    # Label example: "If you use 300 kWh, you will be billed $44.57": 2.00 + 17.913 + 4.06 + 20.6019
    assert term_bills(INFUSE_ESSENTIAL_36, [300], AUTOPAY_BANK) == pytest.approx([44.5749])
    assert term_bills(INFUSE_ESSENTIAL_36, [300], NO_AUTOPAY) == pytest.approx([49.5749])


def test_autopay_credit_and_card_fee():
    # 1,000 kWh: 53.117 energy + 69.70 + 4.06 delivery = 126.877
    assert term_bills(OCTOPUS_SIMPLE_12, [1000], NO_AUTOPAY) == pytest.approx([126.877])
    assert term_bills(OCTOPUS_SIMPLE_12, [1000], AUTOPAY_BANK) == pytest.approx([121.877])  # minus $5
    assert term_bills(OCTOPUS_SIMPLE_12, [1000], AUTOPAY_CARD) == pytest.approx([124.31454])  # plus 2%


def test_one_time_fee_lands_in_full_on_the_first_bill():
    # 1,000 kWh: 23.00 + 68.673 + 4.06 = 95.733; first bill adds the whole 49.99
    assert term_bills(JUST_ENERGY_BUNDLE_3, [1000, 1000, 1000], AUTOPAY_BANK) == pytest.approx(
        [145.723, 95.733, 95.733]
    )


def test_minimum_usage_fee_on_a_low_month():
    # 399 kWh: 61.845 + 27.400527 + 4.06 + 4.99 fee; 400 kWh: 62.00 + 27.4692 + 4.06, no fee
    assert term_bills(JUST_ENERGY_SMART_CHOICE_12, [399, 400], AUTOPAY_BANK) == pytest.approx(
        [98.295527, 93.5292]
    )


def test_claimed_credits_land_on_bills_1_and_7_and_the_leftover_carries_over():
    # Every month at 500 kWh is 4.95 + 26.50 + 4.06 + 34.3365 = 69.8465 before credits.
    # Bill 1: 69.8465 - 100 = -30.1535, so the bill is 0 and 30.1535 carries to bill 2. Same for 7 and 8.
    bills = term_bills(SMARTGREEN_9, [500] * 9, AUTOPAY_BANK)
    assert bills == pytest.approx([0, 39.693, 69.8465, 69.8465, 69.8465, 69.8465, 0, 39.693, 69.8465])
    assert sum(bills) == pytest.approx(9 * 69.8465 - 200)


def test_credits_that_are_not_claimed_are_not_counted():
    assert term_bills(SMARTGREEN_9, [500] * 9, NO_CLAIMS) == pytest.approx([69.8465] * 9)


def test_credit_left_over_at_the_end_of_the_term_is_not_paid_out():
    assert term_bills(SMARTGREEN_9, [500], AUTOPAY_BANK) == [0.0]
