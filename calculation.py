import math

from models import (
    AutoPayRule, BillCredit, EnergyChargeTier, ExtractedPlan, MinUsageFee, Plan, ProcessingFee,
    ProcessingFeeType, TermWideTransaction,
)


# ---------------------------------------------------------------------------
# Real bill (ranking)
# ---------------------------------------------------------------------------

def bill_for_period(
    plan: Plan,
    usage_kwh: float,
    contract_month: int,
    customer_autopay: bool
) -> float:
    """Total dollars for one billing period on this plan."""
    p = plan.extracted
    cost = (
        usage_charges(p, plan.tdu_base_charge_dollars, plan.tdu_usage_charge_cents, usage_kwh)
        + autopay_adjustment(customer_autopay, p.autopay_rules)
        + term_wide_amount(contract_month, p.term_wide_transaction)
    )

    cost += processing_fee_amount(max(cost, 0.0), p.processing_fee)

    return cost


def total_cost(
    plan: Plan,
    period_usages_kwh: list[float],
    customer_autopay: bool,
) -> float:
    """Total dollars across consecutive billing periods, starting at contract month 1."""
    return sum(
        bill_for_period(plan, usage, month, customer_autopay)
        for month, usage in enumerate(period_usages_kwh, start=1)
    )


def usage_charges(
    p: ExtractedPlan, tdu_base_dollars: float, tdu_usage_cents: float, usage_kwh: float
) -> float:
    """The part of a bill both modes share: fixed charges and everything driven by kWh."""
    return (
        tdu_base_dollars
        + p.base_charge_dollars
        + tdu_usage_cents * usage_kwh / 100
        + tiered_energy_charge(usage_kwh, p.energy_charge_tiers)
        - bill_credit_amount(usage_kwh, p.bill_credit)
        + min_usage_fee_amount(usage_kwh, p.min_usage_fee)
    )


# ---------------------------------------------------------------------------
# Label method (validation): reproduces how the EFL computes its printed prices
# ---------------------------------------------------------------------------

def label_bill(
    p: ExtractedPlan, tdu_base_dollars: float, tdu_usage_cents: float, usage_kwh: float
) -> float:
    """One bill the way the label calculates it: autopay on, claim-required credits left out,
    one-time amounts spread the way the label says, no processing fee."""
    return (
        usage_charges(p, tdu_base_dollars, tdu_usage_cents, usage_kwh)
        + autopay_adjustment(True, p.autopay_rules)
        + label_one_time_per_bill(p.term_wide_transaction)
    )


def label_price_cents(
    p: ExtractedPlan, tdu_base_dollars: float, tdu_usage_cents: float, usage_kwh: float
) -> float:
    """Average price per kWh in cents, comparable to the label's printed prices."""
    return label_bill(p, tdu_base_dollars, tdu_usage_cents, usage_kwh) / usage_kwh * 100


def label_one_time_per_bill(transactions: list[TermWideTransaction]) -> float:
    """One-time amounts as labels fold them into printed prices: spread evenly over
    label_spread_months. Claim-required credits and amounts with no label_spread_months
    are left out (labels don't include them)."""
    return sum(
        t.amount_dollars / t.label_spread_months
        for t in transactions
        if not t.claim_required and t.label_spread_months
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def tiered_energy_charge(usage_kwh: float, energy_charge_tiers: list[EnergyChargeTier]) -> float:
    """Energy charge in dollars, applying each tier's rate only to the usage inside that tier."""
    if usage_kwh < 0:
        raise ValueError("usage_kwh must be non-negative")

    total_cents = 0.0
    for tier in sorted(energy_charge_tiers, key=lambda t: t.from_kwh):
        upper = tier.to_kwh if tier.to_kwh is not None else math.inf
        kwh_in_tier = max(0.0, min(usage_kwh, upper) - tier.from_kwh)
        total_cents += kwh_in_tier * tier.rate_cents

    return total_cents / 100


def bill_credit_amount(usage_kwh: float, credit: BillCredit | None) -> float:
    """Bill credit in dollars for one bill, returned as a positive amount to subtract.

    A tier applies when usage_kwh >= its from_kwh (inclusive).
    If credit.additive is True, every qualifying tier's amount is added together.
    Otherwise only the highest qualifying tier's amount applies.
    """
    if credit is None:
        return 0.0

    qualifying = [t for t in credit.bill_credit_tiers if usage_kwh >= t.from_kwh]
    if not qualifying:
        return 0.0

    if credit.additive:
        return sum(t.cred_amt_dollars for t in qualifying)

    highest = max(qualifying, key=lambda t: t.from_kwh)
    return highest.cred_amt_dollars


def min_usage_fee_amount(usage_kwh: float, fee: MinUsageFee | None) -> float:
    """Minimum usage fee in dollars for one bill, returned as a positive amount to add.

    The fee applies when usage_kwh is strictly below fee.up_to_kwh
    (e.g. Amigo: "billing cycles less than 400 kWh" -> up_to_kwh=400, so 399 pays, 400 doesn't).
    """
    if fee is None:
        return 0.0

    if usage_kwh < fee.up_to_kwh:
        return fee.fee_dollars
    return 0.0


def processing_fee_amount(subtotal_dollars: float, fee: ProcessingFee | None) -> float:
    """Processing fee in dollars for one bill, returned as a positive amount to add.

    PERCENT: value is a percentage of the bill subtotal (2.0 means 2%).
    FLAT_DOLLARS: value is a fixed dollar amount per bill.
    """
    if fee is None:
        return 0.0

    if fee.type == ProcessingFeeType.PERCENT:
        return subtotal_dollars * fee.value / 100
    return fee.value


def autopay_adjustment(customer_autopay: bool, rules: list[AutoPayRule] | None) -> float:
    """Signed dollar adjustment for one bill based on the customer's autopay setting.

    A rule applies when the customer's setting matches rule.autopay_enabled.
    bill_impact is signed: negative = credit (e.g. Octopus -5.00 when enabled),
    positive = fee (e.g. Direct Energy +5.00 when not enabled).
    """
    if not rules:
        return 0.0

    return sum(r.bill_impact for r in rules if r.autopay_enabled == customer_autopay)


def term_wide_amount(contract_month: int, transactions: list[TermWideTransaction] | None) -> float:
    """Signed dollar amount of one-time transactions landing on this bill.

    contract_month is 1 for the first bill of the contract.
    A transaction lands on contract month (months_passed + 1):
    months_passed=0 -> first bill (e.g. a $49.99 setup fee),
    months_passed=6 -> seventh bill (e.g. SmartEnergy's second $100 credit).
    amount_dollars is signed: positive = fee, negative = credit.
    """
    if not transactions:
        return 0.0

    return sum(t.amount_dollars for t in transactions if t.months_passed + 1 == contract_month)
