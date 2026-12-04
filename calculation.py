"""All the bill math.

Three things are calculated here:

1. The average price per kWh the way a label (EFL) calculates it, so it can be compared with the
   three prices printed on the label. See `label_average_price_cents` and `check_prices`.
2. What a shopper would actually be billed for each month of a plan's term. See `term_bills`.
3. A stored plan priced for one shopper's own usage and start date, with its disclaimers: what the
   API sends to the UI. See `price_plan`.

Units are the ones `models.py` sets out: rates in cents per kWh, fixed amounts in positive dollars,
and every usage threshold checked with "usage >= threshold".

Delivery charges, decided 2026-12-02 (see docs/SPEC.md): the numbers printed on a label are used
only to check that label. A shopper's bill uses the utility's current charges for every plan.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from models import (
    AutopayCredit,
    AveragePrices,
    Bill,
    BillingPeriod,
    DeliveryCharges,
    DeliveryTreatment,
    EnergyTier,
    LabelExtraction,
    MinimumUsageFee,
    Plan,
    PlanResult,
    PriceCheck,
    Shopper,
    UsageCredit,
)

# A calculated price matches a printed one when it rounds to it. Printed prices have one decimal,
# so that means within 0.05 cents. The tiny extra allows for floating-point noise at exactly 0.05.
PRICE_TOLERANCE_CENTS = 0.05 + 1e-9

NO_DELIVERY = DeliveryCharges(fixed_dollars=0.0, per_kwh_cents=0.0)

TEXAS_TIME = ZoneInfo("America/Chicago")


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


# ---------------------------------------------------------------------------
# 3. A stored plan priced for one shopper's usage and start date
# ---------------------------------------------------------------------------


def add_years(day: date, years: int) -> date:
    """The same day of the year, `years` later. 29 February becomes 28 February in a short year."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def years_until_latest_start(period: BillingPeriod, start_date: date) -> int:
    """How many whole years to move a period forward so it starts as late as it can without
    starting after `start_date`."""
    years = start_date.year - period.start.year
    if add_years(period.start, years) > start_date:
        years -= 1
    return years


def bills_for_term(periods: list[BillingPeriod], start_date: date, term_months: int) -> list[BillingPeriod]:
    """The shopper's billing period for each bill of a term that starts on `start_date`.

    Decided 2026-12-04: bills are whole billing periods from the shopper's file. Bill 1 is the
    period the start date falls in, moved forward by whole years; the periods that follow come in
    order, going round again after the last one. A term of N months is N bills. Each returned
    period carries the dates it would fall on and the kWh the shopper used in it.
    """
    shifts = [years_until_latest_start(period, start_date) for period in periods]
    first = max(range(len(periods)), key=lambda i: add_years(periods[i].start, shifts[i]))
    years = shifts[first]
    bills = []
    for number in range(term_months):
        index = (first + number) % len(periods)
        if number and index == 0:
            years += 1  # gone round the shopper's year once more
        period = periods[index]
        bills.append(
            BillingPeriod(
                start=add_years(period.start, years), end=add_years(period.end, years), usage_kwh=period.usage_kwh
            )
        )
    return bills


def dollars(amount: float) -> str:
    return f"${amount:,.2f}"


def disclaimers(label: LabelExtraction, usage: list[float], label_read_on: date, latest_run_on: date) -> list[str]:
    """What a shopper should know about how a plan was priced. Every sentence is built here from
    the label's values with fixed wording; none is written by Claude.

    They describe the default shopper: on autopay, on paperless, paying by card, claiming credits.
    """
    bills = len(usage)
    notes = []
    credit = label.autopay_credit
    if credit:
        needs = "autopay and paperless billing" if credit.paperless_required else "autopay"
        note = f"Credit of {dollars(credit.amount_dollars)} per bill for {needs}, already included."
        if credit.card_required:
            note += " It needs a credit or debit card on autopay."
        notes.append(note)
    if label.no_autopay_fee:
        notes.append(
            f"Fee of {dollars(label.no_autopay_fee.amount_dollars)} per bill if you are not on autopay. "
            "Not included: the prices assume autopay."
        )
    if label.card_fee:
        notes.append(
            f"Card fee of {label.card_fee.percent:g}% on every bill, already included: the prices assume you pay by card."
        )
    for fee in label.one_time_fees:
        if fee.bill_number <= bills:
            notes.append(f"One-time fee of {dollars(fee.amount_dollars)} on bill {fee.bill_number}, already included.")
    for one_time in label.one_time_credits:
        if one_time.bill_number <= bills:
            note = f"One-time credit of {dollars(one_time.amount_dollars)} on bill {one_time.bill_number}, already included."
            if one_time.must_be_claimed:
                note += " You have to ask the provider for it; the prices assume you do."
            notes.append(note)
    for usage_credit_rule in label.usage_credits:
        earned = sum(kwh >= usage_credit_rule.min_kwh for kwh in usage)
        notes.append(
            f"Credit of {dollars(usage_credit_rule.amount_dollars)} on a bill of {usage_credit_rule.min_kwh:,} kWh "
            f"or more: earned on {earned} of your {bills} bills."
        )
    if label.minimum_usage_fee:
        fee = label.minimum_usage_fee
        charged = sum(kwh < fee.waived_at_kwh for kwh in usage)
        notes.append(
            f"Fee of {dollars(fee.amount_dollars)} on a bill under {fee.waived_at_kwh:,} kWh: "
            f"charged on {charged} of your {bills} bills."
        )
    if bills > 12:
        notes.append(f"Your 12 months of usage are repeated to cover the {bills} bills of this term.")
    if label_read_on < latest_run_on:
        notes.append(
            f"The plan's label could not be downloaded on the latest update; these values are from the label "
            f"read on {label_read_on.isoformat()}."
        )
    return notes


def price_plan(
    plan: Plan,
    current_delivery: DeliveryCharges,
    periods: list[BillingPeriod],
    start_date: date,
    shopper: Shopper,
    latest_run: datetime,
) -> PlanResult:
    """One stored plan priced for a shopper: every bill of the term, the totals and the disclaimers.

    `periods` is the shopper's 12 billing periods in date order. `latest_run` is when the newest
    stored label was read, to tell a plan kept from an earlier day. Each bill is rounded to cents,
    and the total is the sum of the rounded bills.
    """
    term = bills_for_term(periods, start_date, plan.term_months)
    usage = [period.usage_kwh for period in term]
    costs = [round(cost, 2) for cost in term_bills(plan.label, current_delivery, usage, shopper)]
    total = round(sum(costs), 2)
    total_kwh = sum(usage)
    label_read_on = plan.extracted_at.astimezone(TEXAS_TIME).date()
    return PlanResult(
        ptc_id=plan.ptc_id,
        provider=plan.provider,
        plan_name=plan.plan_name,
        term_months=plan.term_months,
        efl_url=plan.efl_url,
        enroll_url=plan.enroll_url,
        renewable_percent=plan.renewable_percent,
        cancellation_fee=plan.cancellation_fee,
        printed_prices=plan.label.printed_prices,
        requires_autopay=plan.label.requires_autopay,
        requires_paperless=plan.label.requires_paperless,
        label_read_on=label_read_on,
        total_cost_dollars=total,
        average_monthly_cost_dollars=round(total / len(costs), 2),
        average_price_cents=round(total / total_kwh * 100, 2) if total_kwh else None,
        bills=[
            Bill(
                bill_number=number,
                period_start=period.start,
                period_end=period.end,
                usage_kwh=period.usage_kwh,
                cost_dollars=cost,
            )
            for number, (period, cost) in enumerate(zip(term, costs), start=1)
        ],
        disclaimers=disclaimers(plan.label, usage, label_read_on, latest_run.astimezone(TEXAS_TIME).date()),
    )
