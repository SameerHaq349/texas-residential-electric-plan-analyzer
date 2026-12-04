"""All the bill math.

Two things are calculated here:

1. The average price per kWh the way a label (EFL) calculates it, so it can be compared with the
   three prices printed on the label. See `label_average_price_cents` and `check_prices`.
2. What a shopper would actually be billed for each month of a plan's term. See `term_bills`.

Units are the ones `models.py` sets out: rates in cents per kWh, fixed amounts in positive dollars,
and every usage threshold checked with "usage >= threshold".

Delivery charges, decided 2026-12-02 (see docs/SPEC.md): the numbers printed on a label are used
only to check that label. A shopper's bill uses the utility's current charges for every plan.
"""

from models import (
    AutopayCredit,
    AveragePrices,
    DeliveryCharges,
    DeliveryTreatment,
    EnergyTier,
    LabelExtraction,
    MinimumUsageFee,
    PriceCheck,
    Shopper,
    UsageCredit,
)

# A calculated price matches a printed one when it rounds to it. Printed prices have one decimal,
# so that means within 0.05 cents. The tiny extra allows for floating-point noise at exactly 0.05.
PRICE_TOLERANCE_CENTS = 0.05 + 1e-9

NO_DELIVERY = DeliveryCharges(fixed_dollars=0.0, per_kwh_cents=0.0)


# ---------------------------------------------------------------------------
# The parts of a bill that depend only on usage
# ---------------------------------------------------------------------------


def energy_charge(tiers: list[EnergyTier], kwh: float) -> float:
    """Energy charge in dollars. Each tier's rate applies only to the kWh inside that tier."""
    total_cents = 0.0
    for tier in tiers:
        top = kwh if tier.to_kwh is None else min(kwh, tier.to_kwh)
        kwh_in_tier = max(0.0, top - tier.from_kwh)
        total_cents += kwh_in_tier * tier.rate_cents
    return total_cents / 100


def delivery_charge(delivery: DeliveryCharges, kwh: float) -> float:
    """The utility's delivery charges in dollars: a fixed amount plus a rate per kWh."""
    return delivery.fixed_dollars + delivery.per_kwh_cents * kwh / 100


def usage_credit(credits: list[UsageCredit], kwh: float) -> float:
    """Total usage credit in dollars. Every credit whose minimum is met counts, so two credits add up."""
    return sum(c.amount_dollars for c in credits if kwh >= c.min_kwh)


def minimum_usage_fee(fee: MinimumUsageFee | None, kwh: float) -> float:
    """Minimum usage fee in dollars. Zero when the plan has none or usage reaches the limit."""
    if fee is None or kwh >= fee.waived_at_kwh:
        return 0.0
    return fee.amount_dollars


def usage_charges(label: LabelExtraction, delivery: DeliveryCharges, kwh: float) -> float:
    """Base charge + energy + delivery - usage credits + minimum usage fee, in dollars."""
    return (
        label.base_charge_dollars
        + energy_charge(label.energy_tiers, kwh)
        + delivery_charge(delivery, kwh)
        - usage_credit(label.usage_credits, kwh)
        + minimum_usage_fee(label.minimum_usage_fee, kwh)
    )


def gets_autopay_credit(credit: AutopayCredit, bill_number: int, shopper: Shopper) -> bool:
    """Whether the shopper gets the autopay credit on this bill.

    Conditions some labels add. Octopus: every new account gets the credit on the first bill, and
    from then on it needs a card on autopay, not a bank account. Energy Texas and Rhythm: the
    credit also needs paperless billing.
    """
    if bill_number == 1 and credit.first_bill_without_autopay:
        return True
    if not shopper.on_autopay:
        return False
    if credit.paperless_required and not shopper.on_paperless:
        return False
    return shopper.pays_by_card or not credit.card_required


def autopay_amount(label: LabelExtraction, bill_number: int, shopper: Shopper) -> float:
    """Dollars added to a bill for autopay: a credit (negative) when the shopper gets it, and a fee
    when the label charges one for not being on autopay."""
    amount = 0.0
    if label.autopay_credit and gets_autopay_credit(label.autopay_credit, bill_number, shopper):
        amount -= label.autopay_credit.amount_dollars
    if label.no_autopay_fee and not shopper.on_autopay:
        amount += label.no_autopay_fee.amount_dollars
    return amount


# ---------------------------------------------------------------------------
# Which delivery charges to use
# ---------------------------------------------------------------------------


def delivery_for_label_check(label: LabelExtraction, current: DeliveryCharges) -> DeliveryCharges:
    """Delivery charges for reproducing a label's printed prices: the label's own numbers when it
    prints them, the utility's current charges when it prints none, nothing when the plan's own
    charges already include delivery."""
    if label.delivery_treatment == DeliveryTreatment.PRINTED:
        return DeliveryCharges(
            fixed_dollars=label.delivery_fixed_dollars, per_kwh_cents=label.delivery_per_kwh_cents
        )
    if label.delivery_treatment == DeliveryTreatment.INCLUDED_IN_PLAN_CHARGES:
        return NO_DELIVERY
    return current


def delivery_for_bill(label: LabelExtraction, current: DeliveryCharges) -> DeliveryCharges:
    """Delivery charges for a shopper's bill: the utility's current charges, unless the plan's own
    charges already include delivery."""
    if label.delivery_treatment == DeliveryTreatment.INCLUDED_IN_PLAN_CHARGES:
        return NO_DELIVERY
    return current


# ---------------------------------------------------------------------------
# 1. The label's own calculation, and the check against its printed prices
# ---------------------------------------------------------------------------


def label_average_price_cents(label: LabelExtraction, current_delivery: DeliveryCharges, kwh: float) -> float:
    """Average price in cents per kWh at a usage level, the way the labels calculate it.

    What the labels do, found by reproducing the printed prices of 145 labels:
    - they assume the shopper gets the autopay credit on every bill (autopay credits are in,
      no-autopay fees are out);
    - a one-time fee is spread over the number of months the label states;
    - one-time credits and card fees are left out.
    """
    delivery = delivery_for_label_check(label, current_delivery)
    dollars = usage_charges(label, delivery, kwh)
    if label.autopay_credit:
        dollars -= label.autopay_credit.amount_dollars
    for fee in label.one_time_fees:
        if fee.label_spread_months:
            dollars += fee.amount_dollars / fee.label_spread_months
    return dollars / kwh * 100


def check_prices(label: LabelExtraction, current_delivery: DeliveryCharges) -> PriceCheck:
    """The validation: calculate the three average prices and compare them with the printed ones."""
    calculated = AveragePrices(
        kwh_500=label_average_price_cents(label, current_delivery, 500),
        kwh_1000=label_average_price_cents(label, current_delivery, 1000),
        kwh_2000=label_average_price_cents(label, current_delivery, 2000),
    )
    printed = label.printed_prices
    passed = (
        abs(calculated.kwh_500 - printed.kwh_500) <= PRICE_TOLERANCE_CENTS
        and abs(calculated.kwh_1000 - printed.kwh_1000) <= PRICE_TOLERANCE_CENTS
        and abs(calculated.kwh_2000 - printed.kwh_2000) <= PRICE_TOLERANCE_CENTS
    )
    return PriceCheck(printed=printed, calculated=calculated, passed=passed)


# ---------------------------------------------------------------------------
# 2. What a shopper is actually billed
# ---------------------------------------------------------------------------


def one_time_amount(label: LabelExtraction, bill_number: int, claims_credits: bool) -> float:
    """Dollars of one-time fees (added) and one-time credits (taken off) that land on this bill."""
    total = sum(fee.amount_dollars for fee in label.one_time_fees if fee.bill_number == bill_number)
    for credit in label.one_time_credits:
        if credit.bill_number != bill_number:
            continue
        if credit.must_be_claimed and not claims_credits:
            continue
        total -= credit.amount_dollars
    return total


def term_bills(
    label: LabelExtraction, current_delivery: DeliveryCharges, monthly_kwh: list[float], shopper: Shopper
) -> list[float]:
    """The bill in dollars for each month of the term. monthly_kwh[0] is the first month's usage.

    A credit bigger than the bill makes that bill zero and the rest carries to the next bill.
    A card fee is a percentage of what is actually paid, so it is applied last.
    """
    delivery = delivery_for_bill(label, current_delivery)
    bills = []
    carried_credit = 0.0  # zero or negative
    for bill_number, kwh in enumerate(monthly_kwh, start=1):
        amount = (
            usage_charges(label, delivery, kwh)
            + autopay_amount(label, bill_number, shopper)
            + one_time_amount(label, bill_number, shopper.claims_credits)
            + carried_credit
        )
        if amount < 0:
            carried_credit = amount
            amount = 0.0
        else:
            carried_credit = 0.0
        if shopper.pays_by_card and label.card_fee:
            amount += amount * label.card_fee.percent / 100
        bills.append(amount)
    return bills
