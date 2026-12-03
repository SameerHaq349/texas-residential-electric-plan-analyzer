"""All the bill math.

Two things are calculated here:

1. The average price per kWh the way a label (EFL) calculates it, so it can be compared with the
   three prices printed on the label. See `label_average_price_cents`.
2. What a shopper would actually be billed for each month of a plan's term. See `term_bills`.

Units, the same everywhere in this file:
- Rates are in cents per kWh.
- Fixed amounts are in dollars.
- Every usage threshold is a kWh number that is checked with "usage >= threshold".
  A credit "when usage is greater than 999" is stored as 1000.
  A fee "when usage is less than 400" is stored as "waived at 400".

The classes below are Step 1 placeholders. Step 2 replaces them with the agreed pydantic models.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class EnergyTier:
    """One band of the energy charge. The rate applies only to the kWh inside the band."""

    from_kwh: float
    to_kwh: float | None  # None means no upper limit
    rate_cents: float


@dataclass(frozen=True)
class UsageCredit:
    """A credit on any bill where usage >= min_kwh."""

    min_kwh: float
    amount_dollars: float


@dataclass(frozen=True)
class MinimumUsageFee:
    """A fee on any bill where usage is below a limit. Not charged when usage >= waived_at_kwh."""

    waived_at_kwh: float
    amount_dollars: float


@dataclass(frozen=True)
class OneTimeItem:
    """A fee or credit that happens once in the term, not every month."""

    amount_dollars: float  # positive = fee, negative = credit
    bill_number: int  # 1 = the first bill of the term
    must_be_claimed: bool  # True when the shopper has to ask for it
    label_spread_months: int | None  # the label's printed prices include amount / this; None = left out


@dataclass(frozen=True)
class Plan:
    """Everything the bill of one plan depends on."""

    base_charge_dollars: float
    energy_tiers: tuple[EnergyTier, ...]
    delivery_fixed_dollars: float
    delivery_per_kwh_cents: float
    usage_credits: tuple[UsageCredit, ...] = ()
    minimum_usage_fee: MinimumUsageFee | None = None
    autopay_credit_dollars: float = 0.0  # taken off each bill when the shopper is on autopay
    no_autopay_fee_dollars: float = 0.0  # added to each bill when the shopper is not on autopay
    one_time_items: tuple[OneTimeItem, ...] = ()
    card_fee_percent: float = 0.0  # 2.0 means 2% of the bill when paying by card


@dataclass(frozen=True)
class Shopper:
    """The shopper's choices that change the bill. No defaults: the caller decides."""

    on_autopay: bool
    pays_by_card: bool
    claims_credits: bool


# ---------------------------------------------------------------------------
# The parts of a bill that depend only on usage
# ---------------------------------------------------------------------------


def energy_charge(tiers: tuple[EnergyTier, ...], kwh: float) -> float:
    """Energy charge in dollars. Each tier's rate applies only to the kWh inside that tier."""
    total_cents = 0.0
    for tier in tiers:
        top = kwh if tier.to_kwh is None else min(kwh, tier.to_kwh)
        kwh_in_tier = max(0.0, top - tier.from_kwh)
        total_cents += kwh_in_tier * tier.rate_cents
    return total_cents / 100


def delivery_charge(plan: Plan, kwh: float) -> float:
    """The utility's delivery charges in dollars: a fixed amount plus a rate per kWh."""
    return plan.delivery_fixed_dollars + plan.delivery_per_kwh_cents * kwh / 100


def usage_credit(credits: tuple[UsageCredit, ...], kwh: float) -> float:
    """Total usage credit in dollars, as a positive number. Every credit whose minimum is met counts."""
    return sum(c.amount_dollars for c in credits if kwh >= c.min_kwh)


def minimum_usage_fee(fee: MinimumUsageFee | None, kwh: float) -> float:
    """Minimum usage fee in dollars. Zero when the plan has none or usage reaches the limit."""
    if fee is None or kwh >= fee.waived_at_kwh:
        return 0.0
    return fee.amount_dollars


def usage_charges(plan: Plan, kwh: float) -> float:
    """Base charge + energy + delivery - usage credits + minimum usage fee, in dollars."""
    return (
        plan.base_charge_dollars
        + energy_charge(plan.energy_tiers, kwh)
        + delivery_charge(plan, kwh)
        - usage_credit(plan.usage_credits, kwh)
        + minimum_usage_fee(plan.minimum_usage_fee, kwh)
    )


def autopay_amount(plan: Plan, on_autopay: bool) -> float:
    """Dollars added to a bill for autopay: a credit (negative) when on it, a fee when not."""
    if on_autopay:
        return -plan.autopay_credit_dollars
    return plan.no_autopay_fee_dollars


# ---------------------------------------------------------------------------
# 1. The label's own calculation, for checking against the printed prices
# ---------------------------------------------------------------------------


def label_average_price_cents(plan: Plan, kwh: float) -> float:
    """Average price in cents per kWh at a usage level, the way the labels calculate it.

    What the labels do, found by reproducing their printed prices:
    - they assume the shopper is on autopay (autopay credits are in, no-autopay fees are out);
    - a one-time fee is spread over the number of months the label states;
    - credits the shopper must claim, and card fees, are left out.
    """
    dollars = usage_charges(plan, kwh) + autopay_amount(plan, on_autopay=True)
    for item in plan.one_time_items:
        if item.label_spread_months:
            dollars += item.amount_dollars / item.label_spread_months
    return dollars / kwh * 100


# ---------------------------------------------------------------------------
# 2. What a shopper is actually billed
# ---------------------------------------------------------------------------


def one_time_amount(plan: Plan, bill_number: int, claims_credits: bool) -> float:
    """Dollars of one-time fees (positive) and credits (negative) that land on this bill."""
    total = 0.0
    for item in plan.one_time_items:
        if item.bill_number != bill_number:
            continue
        if item.must_be_claimed and not claims_credits:
            continue
        total += item.amount_dollars
    return total


def term_bills(plan: Plan, monthly_kwh: list[float], shopper: Shopper) -> list[float]:
    """The bill in dollars for each month of the term. monthly_kwh[0] is the first month's usage.

    A credit bigger than the bill makes that bill zero and the rest carries to the next bill.
    A card fee is a percentage of what is actually paid, so it is applied last.
    """
    bills = []
    carried_credit = 0.0  # zero or negative
    for bill_number, kwh in enumerate(monthly_kwh, start=1):
        amount = (
            usage_charges(plan, kwh)
            + autopay_amount(plan, shopper.on_autopay)
            + one_time_amount(plan, bill_number, shopper.claims_credits)
            + carried_credit
        )
        if amount < 0:
            carried_credit = amount
            amount = 0.0
        else:
            carried_credit = 0.0
        if shopper.pays_by_card:
            amount += amount * plan.card_fee_percent / 100
        bills.append(amount)
    return bills
