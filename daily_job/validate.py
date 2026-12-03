"""Daily job, part 5a: checks on an extraction that need no arithmetic.

The price check (calculation.check_prices) is the main validation. These checks come first:
- structure_problems: values that make no sense on their own, or that would make the price check
  meaningless;
- export_price_problems: the label's three printed prices against the ones Power to Choose lists;
- flag_problems: the extraction itself said a person should look at the label.
Each problem is a plain sentence, stored with the plan in the review table.
"""

from models import DeliveryTreatment, LabelExtraction, PtcRow


def structure_problems(label: LabelExtraction, row: PtcRow) -> list[str]:
    """Everything wrong with the extraction's shape. An empty list means it is fine."""
    problems = []

    if label.term_months != row.term_months:
        problems.append(
            f"the label says {label.term_months} months but Power to Choose lists {row.term_months} months"
        )

    prices = label.printed_prices
    if min(prices.kwh_500, prices.kwh_1000, prices.kwh_2000) <= 0:
        problems.append("a printed average price is zero or negative")

    if label.base_charge_dollars < 0:
        problems.append("the base charge is negative")

    problems += _tier_problems(label)

    printed = label.delivery_treatment == DeliveryTreatment.PRINTED
    numbers = [label.delivery_fixed_dollars, label.delivery_per_kwh_cents]
    if printed and (None in numbers or min(numbers) < 0):
        problems.append("delivery charges are marked as printed but a number is missing or negative")
    if not printed and numbers != [None, None]:
        problems.append("delivery charges are marked as not printed but numbers were given")

    amounts = [("usage credit", c.amount_dollars) for c in label.usage_credits]
    amounts += [("one-time fee", f.amount_dollars) for f in label.one_time_fees]
    amounts += [("one-time credit", c.amount_dollars) for c in label.one_time_credits]
    if label.minimum_usage_fee:
        amounts.append(("minimum usage fee", label.minimum_usage_fee.amount_dollars))
    if label.autopay_credit:
        amounts.append(("autopay credit", label.autopay_credit.amount_dollars))
    if label.no_autopay_fee:
        amounts.append(("no-autopay fee", label.no_autopay_fee.amount_dollars))
    for name, amount in amounts:
        if amount <= 0:
            problems.append(f"a {name} has an amount of {amount}; amounts must be above zero")

    thresholds = [("usage credit", c.min_kwh) for c in label.usage_credits]
    if label.minimum_usage_fee:
        thresholds.append(("minimum usage fee", label.minimum_usage_fee.waived_at_kwh))
    for name, kwh in thresholds:
        if kwh <= 0:
            problems.append(f"a {name} has a usage level of {kwh} kWh")

    bill_numbers = [("one-time fee", f.bill_number) for f in label.one_time_fees]
    bill_numbers += [("one-time credit", c.bill_number) for c in label.one_time_credits]
    for name, bill_number in bill_numbers:
        if not 1 <= bill_number <= label.term_months:
            problems.append(f"a {name} is on bill {bill_number}, outside the {label.term_months} month term")

    for fee in label.one_time_fees:
        if fee.label_spread_months is not None and fee.label_spread_months <= 0:
            problems.append(f"a one-time fee is spread over {fee.label_spread_months} months")

    if label.card_fee and not 0 < label.card_fee.percent < 100:
        problems.append(f"the card fee is {label.card_fee.percent} percent")

    return problems


def flag_problems(label: LabelExtraction) -> list[str]:
    """The reasons the extraction gave for a person to look at this label. An empty list means it
    raised nothing. Either the flag or a listed sentence is enough to hold the plan."""
    problems = [f'the label has a rule that fits no field: "{sentence}"' for sentence in label.unhandled_rules]
    if label.flagged:
        problems.append(f"the extraction flagged this label: {label.flag_reason or 'no reason was given'}")
    return problems


def export_price_problems(label: LabelExtraction, row: PtcRow) -> list[str]:
    """One sentence for each usage level where the label's printed price is not the price Power to
    Choose lists for the plan.

    The two come from the provider separately: one is printed on the label, the other is typed into
    Power to Choose. When they differ, the label is usually out of date or the wrong label was
    read, so a person looks at the plan. Equal means the same number; the allowance below is only
    for the way computers store decimals."""
    levels = [
        (500, label.printed_prices.kwh_500, row.ptc_prices.kwh_500),
        (1000, label.printed_prices.kwh_1000, row.ptc_prices.kwh_1000),
        (2000, label.printed_prices.kwh_2000, row.ptc_prices.kwh_2000),
    ]
    return [
        f"at {kwh} kWh the label prints {printed}¢ but Power to Choose lists {listed}¢"
        for kwh, printed, listed in levels
        if abs(printed - listed) > 0.001
    ]


def _tier_problems(label: LabelExtraction) -> list[str]:
    """Energy tiers must start at 0, follow on from each other, and end with no upper limit."""
    tiers = label.energy_tiers
    if not tiers:
        return ["there is no energy charge"]
    problems = []
    if tiers[0].from_kwh != 0:
        problems.append(f"the first energy tier starts at {tiers[0].from_kwh} kWh, not 0")
    for lower, upper in zip(tiers, tiers[1:]):
        if lower.to_kwh is None or lower.to_kwh <= lower.from_kwh or upper.from_kwh != lower.to_kwh:
            problems.append("the energy tiers do not follow on from each other")
            break
    if tiers[-1].to_kwh is not None:
        problems.append("the last energy tier has an upper limit")
    if any(tier.rate_cents < 0 for tier in tiers):
        problems.append("an energy rate is negative")
    return problems
