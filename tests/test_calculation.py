"""Tests for calculation.py. Every number comes from a real label in the Step 1 set; the file is named in each test."""

import pytest

from analysis.validate_labels import check_label, check_worked_examples, load_facts
from calculation import (
    check_prices,
    energy_charge,
    label_average_price_cents,
    minimum_usage_fee,
    term_bills,
    usage_credit,
)
from models import (
    AutopayCredit,
    AveragePrices,
    CardFee,
    DeliveryCharges,
    DeliveryTreatment,
    EnergyTier,
    LabelExtraction,
    MinimumUsageFee,
    NoAutopayFee,
    OneTimeCredit,
    OneTimeFee,
    Shopper,
    UsageCredit,
)

ONCOR_CURRENT = DeliveryCharges(fixed_dollars=4.06, per_kwh_cents=6.8673)

PLAIN_AUTOPAY_CREDIT = AutopayCredit(
    amount_dollars=5.00,
    card_required=False,
    first_bill_without_autopay=False,
    paperless_required=False,
    label_wording="x",
)
AUTOPAY_AND_PAPERLESS_CREDIT = PLAIN_AUTOPAY_CREDIT.model_copy(update={"paperless_required": True})
DEFAULT_SHOPPER = Shopper()  # on autopay, claims credits, pays by card
NO_AUTOPAY = Shopper(on_autopay=False)
NO_CLAIMS = Shopper(claims_credits=False)
NOT_BY_CARD = Shopper(pays_by_card=False)
NOT_PAPERLESS = Shopper(on_paperless=False)


def label(printed, base, tiers, delivery=(4.06, 6.8673), **rules) -> LabelExtraction:
    """Build a LabelExtraction with nothing but the values a test cares about.

    `tiers` is one rate in cents, or a list of EnergyTier.
    `delivery` is the (fixed dollars, cents per kWh) printed on the label, a DeliveryTreatment when
    the label prints no numbers.
    """
    if isinstance(delivery, DeliveryTreatment):
        treatment, fixed, per_kwh = delivery, None, None
    else:
        treatment, (fixed, per_kwh) = DeliveryTreatment.PRINTED, delivery
    values = dict(
        term_months=12,
        printed_prices=AveragePrices(kwh_500=printed[0], kwh_1000=printed[1], kwh_2000=printed[2]),
        base_charge_dollars=base,
        energy_tiers=tiers if isinstance(tiers, list) else [EnergyTier(from_kwh=0, to_kwh=None, rate_cents=tiers)],
        delivery_treatment=treatment,
        delivery_fixed_dollars=fixed,
        delivery_per_kwh_cents=per_kwh,
        usage_credits=[],
        minimum_usage_fee=None,
        autopay_credit=None,
        no_autopay_fee=None,
        one_time_fees=[],
        one_time_credits=[],
        card_fee=None,
        requires_autopay=False,
        requires_paperless=False,
        flagged=False,
        flag_reason=None,
        unhandled_rules=[],
    )
    values.update(rules)
    return LabelExtraction(**values)


WORDS = "(the wording is not used in any calculation)"


def credit(min_kwh, dollars):
    return UsageCredit(min_kwh=min_kwh, amount_dollars=dollars, label_wording=WORDS)


# --- labels typed from real PDFs ---------------------------------------------------------------

RELIANT_POWER_ON_7 = label((13.7, 12.8, 12.3), 5.00, 5.0296)  # 0003.pdf
EXPRESS_FLASH_VALUE_18 = label(  # 0002.pdf: delivery passed through, no numbers printed
    (20.0, 7.1, 13.1), 0, 12.3267, DeliveryTreatment.PASSED_THROUGH_NOT_PRINTED, usage_credits=[credit(1000, 125.00)]
)
RHYTHM_DIGITAL_CHOICE_6 = label(  # 0021.pdf
    (10.9, 10.9, 11.0), 0, 4.176, autopay_credit=AUTOPAY_AND_PAPERLESS_CREDIT
)
CONSTELLATION_36 = label(  # 0038.pdf: two credits that add together
    (17.8, 13.9, 14.7), 0, 10.12, usage_credits=[credit(1000, 35.00), credit(2000, 15.00)]
)
TEXAS_INSTANT_12 = label(  # 0040.pdf: $135 covers the first 1,000 kWh; delivery is inside the plan's charges
    (27.0, 13.5, 13.8),
    135.00,
    [EnergyTier(from_kwh=0, to_kwh=1000, rate_cents=0.0), EnergyTier(from_kwh=1000, to_kwh=None, rate_cents=14.00)],
    DeliveryTreatment.INCLUDED_IN_PLAN_CHARGES,
)
TRIEAGLE_SIMPLE_SAVINGS_12 = label(  # 0089.pdf: no delivery lines at all
    (15.7, 15.2, 14.9), 4.95, 14.7, DeliveryTreatment.INCLUDED_IN_PLAN_CHARGES
)
JUST_ENERGY_BUNDLE_3 = label(  # 0145.pdf: $49.99 once; printed prices include 1/12 of it
    (10.8, 10.0, 9.6), 0, 2.3, one_time_fees=[OneTimeFee(amount_dollars=49.99, bill_number=1, label_spread_months=12, label_wording=WORDS)]
)
JUST_ENERGY_SMART_CHOICE_12 = label(  # 0127.pdf
    (23.2, 10.3, 16.3),
    0,
    15.5,
    usage_credits=[credit(1000, 125.00)],
    minimum_usage_fee=MinimumUsageFee(waived_at_kwh=400, amount_dollars=4.99, label_wording=WORDS),
)
SMARTGREEN_9 = label(  # 0032.pdf: two $100 credits the shopper has to claim
    (14.0, 13.1, 12.6),
    4.95,
    5.30,
    one_time_credits=[
        OneTimeCredit(amount_dollars=100.00, bill_number=1, must_be_claimed=True, label_wording=WORDS),
        OneTimeCredit(amount_dollars=100.00, bill_number=7, must_be_claimed=True, label_wording=WORDS),
    ],
)
INFUSE_ESSENTIAL_36 = label(  # 0069.pdf
    (14.1, 13.4, 13.1), 2.00, 5.971, no_autopay_fee=NoAutopayFee(amount_dollars=5.00, label_wording=WORDS)
)
OCTOPUS_SIMPLE_12 = label(  # 0091.pdf: prints 6.97 cents for delivery where other labels print 6.8673
    (12.1, 12.2, 12.2),
    0.00,
    5.3117,
    (4.06, 6.97),
    autopay_credit=AutopayCredit(  # every new account gets it on bill 1; after that it needs a card on autopay
        amount_dollars=5.00,
        card_required=True,
        first_bill_without_autopay=True,
        paperless_required=False,
        label_wording=WORDS,
    ),
    card_fee=CardFee(percent=2.0, label_wording=WORDS),
)
GOODENERGY_24 = label((15.6, 14.7, 14.3), 4.95, 7.8, (4.06, 6.0295))  # 0112.pdf: prints an older delivery rate
SPARK_SURE_SAVER_12 = label(  # 0028.pdf: "greater than 1,000 kWh" is stored as 1001
    (18.2, 7.8, 12.6), 0.00, 10.49, usage_credits=[credit(1001, 100.00)]
)

REAL_LABELS_THAT_MATCH = [
    RELIANT_POWER_ON_7,
    EXPRESS_FLASH_VALUE_18,
    RHYTHM_DIGITAL_CHOICE_6,
    CONSTELLATION_36,
    TEXAS_INSTANT_12,
    TRIEAGLE_SIMPLE_SAVINGS_12,
    JUST_ENERGY_BUNDLE_3,
    JUST_ENERGY_SMART_CHOICE_12,
    SMARTGREEN_9,  # the two claimed credits are not in the printed prices
    INFUSE_ESSENTIAL_36,  # the no-autopay fee is not in the printed prices
    OCTOPUS_SIMPLE_12,  # the autopay credit is in, the card fee is not; checked at its own 6.97
    GOODENERGY_24,  # checked at its own 6.0295
]


# --- the pieces --------------------------------------------------------------------------------


def test_energy_charge_with_one_rate():
    assert energy_charge(RELIANT_POWER_ON_7.energy_tiers, 500) == pytest.approx(25.148)  # 500 x 5.0296 cents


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


# --- the label's own calculation, and the price check ------------------------------------------


@pytest.mark.parametrize("real_label", REAL_LABELS_THAT_MATCH)
def test_price_check_passes_for_real_labels(real_label):
    check = check_prices(real_label, ONCOR_CURRENT)
    assert check.passed, check


def test_label_price_at_one_usage_level():
    # 5.00 + 25.148 + 4.06 + 34.3365 = 68.5445 dollars for 500 kWh = 13.7089 cents per kWh
    assert label_average_price_cents(RELIANT_POWER_ON_7, ONCOR_CURRENT, 500) == pytest.approx(13.7089)


def test_price_check_fails_when_a_value_is_wrong():
    wrong_rate = RELIANT_POWER_ON_7.model_copy(update={"base_charge_dollars": 0.0})
    assert not check_prices(wrong_rate, ONCOR_CURRENT).passed


def test_label_whose_wording_and_arithmetic_disagree_fails_the_price_check():
    # Spark Sure Saver 12: credit "greater than 1,000 kWh" (1001), but the printed 7.8 cents at
    # exactly 1,000 kWh includes the credit. Following the wording gives 17.76. This goes to review.
    check = check_prices(SPARK_SURE_SAVER_12, ONCOR_CURRENT)
    assert not check.passed
    assert check.calculated.kwh_1000 == pytest.approx(17.7633)
    assert check.printed.kwh_1000 == 7.8


def test_every_label_in_the_step_1_set_matches_except_the_one_for_review():
    all_facts = load_facts()
    assert len(all_facts) == 145
    not_matching = [f["file"] for f in all_facts if check_label(f)["match"] != "yes"]
    assert not_matching == ["0028.pdf"]  # Spark Sure Saver 12, see the test above


def test_every_example_bill_printed_on_a_label_matches_to_the_cent():
    results = [(f["file"], r) for f in load_facts() for r in check_worked_examples(f)]
    assert len(results) == 30  # 5 Infuse and 5 Revolution labels, 3 examples each
    assert [r for r in results if not r[1][-1]] == []


# --- what a shopper is actually billed ---------------------------------------------------------


def test_plain_plan_bills_the_same_formula_every_month():
    # 5.00 + 500 x 5.0296c + 4.06 + 500 x 6.8673c = 5.00 + 25.148 + 4.06 + 34.3365
    assert term_bills(RELIANT_POWER_ON_7, ONCOR_CURRENT, [500, 500], DEFAULT_SHOPPER) == pytest.approx(
        [68.5445, 68.5445]
    )


def test_a_bill_uses_the_current_delivery_charges_not_the_ones_printed_on_the_label():
    # GoodEnergy 24 prints 6.0295 cents. The bill uses the current 6.8673:
    # 4.95 + 78.00 + 4.06 + 68.673 = 155.683 (it would be 147.305 at the label's rate)
    assert term_bills(GOODENERGY_24, ONCOR_CURRENT, [1000], DEFAULT_SHOPPER) == pytest.approx([155.683])


def test_a_bill_adds_no_delivery_when_the_plan_charges_already_include_it():
    # Texas Instant 12 at 2,000 kWh: 135.00 + 1,000 x 14c
    assert term_bills(TEXAS_INSTANT_12, ONCOR_CURRENT, [2000], DEFAULT_SHOPPER) == pytest.approx([275.00])


def test_a_bill_uses_current_delivery_when_the_label_prints_no_numbers():
    # Express Flash Value 18 at 1,000 kWh: 123.267 + 4.06 + 68.673 - 125.00
    assert term_bills(EXPRESS_FLASH_VALUE_18, ONCOR_CURRENT, [1000], DEFAULT_SHOPPER) == pytest.approx([71.00])


def test_fee_for_not_being_on_autopay():
    # Label example: "If you use 300 kWh, you will be billed $44.57": 2.00 + 17.913 + 4.06 + 20.6019
    assert term_bills(INFUSE_ESSENTIAL_36, ONCOR_CURRENT, [300], DEFAULT_SHOPPER) == pytest.approx([44.5749])
    assert term_bills(INFUSE_ESSENTIAL_36, ONCOR_CURRENT, [300], NO_AUTOPAY) == pytest.approx([49.5749])


def test_autopay_credit_that_needs_a_card_and_the_card_fee():
    # Octopus at 1,000 kWh, billed at the current delivery rate: 53.117 + 68.673 + 4.06 = 125.85
    def two_bills(shopper):
        return term_bills(OCTOPUS_SIMPLE_12, ONCOR_CURRENT, [1000, 1000], shopper)

    # On autopay by card: $5 off and the 2% card fee, every bill. (125.85 - 5) * 1.02
    assert two_bills(DEFAULT_SHOPPER) == pytest.approx([123.267, 123.267])
    # On autopay from a bank account: the first bill's credit is given to everyone, then no credit, no fee.
    assert two_bills(NOT_BY_CARD) == pytest.approx([120.85, 125.85])
    # Not on autopay, paying another way: the same.
    assert two_bills(Shopper(on_autopay=False, pays_by_card=False)) == pytest.approx([120.85, 125.85])
    # Not on autopay, paying each bill by card: first-bill credit, and 2% on every bill.
    assert two_bills(NO_AUTOPAY) == pytest.approx([123.267, 128.367])


def test_a_plain_autopay_credit_needs_autopay_only():
    plan = OCTOPUS_SIMPLE_12.model_copy(update={"autopay_credit": PLAIN_AUTOPAY_CREDIT, "card_fee": None})
    assert term_bills(plan, ONCOR_CURRENT, [1000, 1000], NOT_BY_CARD) == pytest.approx([120.85, 120.85])
    assert term_bills(plan, ONCOR_CURRENT, [1000, 1000], NO_AUTOPAY) == pytest.approx([125.85, 125.85])
    assert term_bills(plan, ONCOR_CURRENT, [1000, 1000], NOT_PAPERLESS) == pytest.approx([120.85, 120.85])


def test_autopay_credit_that_also_needs_paperless():
    # Rhythm at 1,000 kWh: 41.76 + 68.673 + 4.06 = 114.493, and $5 off with autopay and paperless both.
    def bill(shopper):
        return term_bills(RHYTHM_DIGITAL_CHOICE_6, ONCOR_CURRENT, [1000], shopper)

    assert bill(DEFAULT_SHOPPER) == pytest.approx([109.493])
    assert bill(NOT_PAPERLESS) == pytest.approx([114.493])
    assert bill(NO_AUTOPAY) == pytest.approx([114.493])


def test_one_time_fee_lands_in_full_on_the_first_bill():
    # 1,000 kWh: 23.00 + 68.673 + 4.06 = 95.733; the first bill adds the whole 49.99
    assert term_bills(JUST_ENERGY_BUNDLE_3, ONCOR_CURRENT, [1000, 1000, 1000], DEFAULT_SHOPPER) == pytest.approx(
        [145.723, 95.733, 95.733]
    )


def test_minimum_usage_fee_on_a_low_month():
    # 399 kWh: 61.845 + 27.400527 + 4.06 + 4.99 fee; 400 kWh: 62.00 + 27.4692 + 4.06, no fee
    assert term_bills(JUST_ENERGY_SMART_CHOICE_12, ONCOR_CURRENT, [399, 400], DEFAULT_SHOPPER) == pytest.approx(
        [98.295527, 93.5292]
    )


def test_claimed_credits_land_on_bills_1_and_7_and_the_leftover_carries_over():
    # Every month at 500 kWh is 4.95 + 26.50 + 4.06 + 34.3365 = 69.8465 before credits.
    # Bill 1: 69.8465 - 100 = -30.1535, so the bill is 0 and 30.1535 carries to bill 2. Same for 7 and 8.
    bills = term_bills(SMARTGREEN_9, ONCOR_CURRENT, [500] * 9, DEFAULT_SHOPPER)
    assert bills == pytest.approx([0, 39.693, 69.8465, 69.8465, 69.8465, 69.8465, 0, 39.693, 69.8465])
    assert sum(bills) == pytest.approx(9 * 69.8465 - 200)


def test_credits_that_are_not_claimed_are_not_counted():
    assert term_bills(SMARTGREEN_9, ONCOR_CURRENT, [500] * 9, NO_CLAIMS) == pytest.approx([69.8465] * 9)


def test_credit_left_over_at_the_end_of_the_term_is_not_paid_out():
    assert term_bills(SMARTGREEN_9, ONCOR_CURRENT, [500], DEFAULT_SHOPPER) == [0.0]
