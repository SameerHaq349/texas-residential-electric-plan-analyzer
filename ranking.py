"""Rank the stored plans by what they would cost a customer over their timeframe."""

import psycopg
from pydantic import BaseModel

from calculation import bill_for_period
from models import ExtractedPlan, Plan, ProcessingFeeType, TDUValuesSource, Validated, Validation
from pipeline.tdu import TduPair, consensus_tdu
from usage import BillingPeriod

CUSTOMER_AUTOPAY = True  # v1 real-bill assumption (docs/PROJECT_CONTEXT.md section 3)


class Bill(BaseModel):
    period: BillingPeriod
    cost: float


class RankedPlan(BaseModel):
    plan: Plan
    bills: list[Bill]
    total_cost: float
    warnings: list[str]

    @property
    def cost_per_month(self) -> float:
        return self.total_cost / len(self.bills)

    @property
    def cents_per_kwh(self) -> float | None:
        kwh = sum(b.period.kwh for b in self.bills)
        return self.total_cost / kwh * 100 if kwh else None


class Ranking(BaseModel):
    ranked: list[RankedPlan]    # term covers the timeframe; cheapest first
    shorter: list[RankedPlan]   # term shorter than the timeframe; priced over their own term
    tdu_reference: TduPair | None


def load_plans(conn: psycopg.Connection) -> list[Plan]:
    rows = conn.execute("""
        SELECT provider_name, plan_name, utility, efl_url, term_months, renewable_percentage,
               tdu_base_charge_dollars, tdu_usage_charge_cents, extracted, validation, extracted_at
        FROM plans
    """).fetchall()
    return [
        Plan(
            provider_name=r[0], plan_name=r[1], utility=r[2], efl_url=r[3], term_months=r[4],
            renewable_percentage=float(r[5]) if r[5] is not None else None,
            tdu_base_charge_dollars=float(r[6]), tdu_usage_charge_cents=float(r[7]),
            extracted=ExtractedPlan.model_validate(r[8]), validation=Validation.model_validate(r[9]),
            extracted_at=r[10],
        )
        for r in rows
    ]


def current_tdu(plans: list[Plan]) -> TduPair | None:
    """The delivery charges most labels print today (same rule as the pipeline's step 4).
    Used to point out a label that prints something else, and shown on the results page."""
    listed = [_delivery(p) for p in plans if p.extracted.tdu_values_source == TDUValuesSource.LISTED]
    return consensus_tdu(listed)


def _delivery(plan: Plan) -> TduPair:
    return (round(plan.tdu_base_charge_dollars, 4), round(plan.tdu_usage_charge_cents, 4))


def _warnings(plan: Plan, months: int, reference: TduPair | None) -> list[str]:
    warnings: list[str] = []
    if plan.validation.validated == Validated.PASS_FLAGGED:
        warnings.append("Check the label before choosing: " + "; ".join(plan.validation.reasons))
    # The label is the authority, so a plan is billed at the delivery charges its own label prints.
    # Delivery is passed through, though: if the label is out of date the real bill will follow
    # today's rate, so say when a label's numbers are not the ones most labels print.
    if (reference is not None and plan.extracted.tdu_values_source == TDUValuesSource.LISTED
            and _delivery(plan) != reference):
        base, usage = _delivery(plan)
        warnings.append(
            f"Its label prints delivery charges of ${base:,.2f} per bill + {usage:g}¢ per kWh; most labels "
            f"print ${reference[0]:,.2f} + {reference[1]:g}¢. The total uses the label's numbers."
        )
    claimed = -sum(
        t.amount_dollars for t in plan.extracted.term_wide_transaction
        if t.claim_required and t.amount_dollars < 0 and t.months_passed < months
    )
    if claimed > 0:
        warnings.append(f"The total includes ${claimed:,.2f} in credits you have to claim yourself.")
    return warnings


def price(plan: Plan, periods: list[BillingPeriod], reference: TduPair | None = None) -> RankedPlan:
    """The plan's bills for these periods, with the delivery charges stored for it: the label's own
    numbers, today's common pair if the label prints none, or zero if delivery is bundled.
    `reference` is today's common pair, used only for the warning."""
    bills = [
        Bill(period=period, cost=bill_for_period(plan, period.kwh, month, CUSTOMER_AUTOPAY))
        for month, period in enumerate(periods, start=1)
    ]
    return RankedPlan(
        plan=plan, bills=bills, total_cost=sum(b.cost for b in bills),
        warnings=_warnings(plan, len(periods), reference),
    )


def rank(plans: list[Plan], periods: list[BillingPeriod]) -> Ranking:
    """`periods` are the timeframe's bills in order (see usage.periods_for_timeframe)."""
    months = len(periods)
    reference = current_tdu(plans)
    ranked: list[RankedPlan] = []
    shorter: list[RankedPlan] = []

    for plan in plans:
        if plan.term_months >= months:
            ranked.append(price(plan, periods, reference))
        else:
            shorter.append(price(plan, periods[:plan.term_months], reference))

    ranked.sort(key=lambda r: r.total_cost)
    # Shorter plans cover different months, so cost per month would favour whichever plan ends
    # before the customer's expensive season. Cost per kWh compares them more fairly.
    shorter.sort(key=lambda r: r.total_cost / max(sum(b.period.kwh for b in r.bills), 1e-9))
    return Ranking(ranked=ranked, shorter=shorter, tdu_reference=reference)


def describe_rules(plan: Plan) -> list[tuple[str, str | None]]:
    """The plan's pricing in plain words, each with the label quote behind it (for the results page)."""
    p = plan.extracted
    rules: list[tuple[str, str | None]] = []

    for t in p.energy_charge_tiers:
        if len(p.energy_charge_tiers) == 1:
            span = "per kWh"
        elif t.to_kwh is None:
            span = f"per kWh above {t.from_kwh:,} kWh"
        else:
            span = f"per kWh from {t.from_kwh:,} to {t.to_kwh:,} kWh"
        rules.append((f"Energy charge: {t.rate_cents:g}¢ {span}", t.source_quote))

    if p.base_charge_dollars:
        rules.append((f"Base charge: ${p.base_charge_dollars:,.2f} per bill", None))

    if p.tdu_values_source == TDUValuesSource.BUNDLED:
        rules.append(("Delivery charges are included in the plan's own charges", None))
    else:
        rules.append((
            f"Oncor delivery, passed through: ${plan.tdu_base_charge_dollars:,.2f} per bill "
            f"+ {plan.tdu_usage_charge_cents:g}¢ per kWh", None,
        ))

    if p.bill_credit is not None:
        for t in p.bill_credit.bill_credit_tiers:
            rules.append((
                f"Bill credit: ${t.cred_amt_dollars:,.2f} off a bill with usage of at least {t.from_kwh:,} kWh",
                t.source_quote,
            ))
    if p.min_usage_fee is not None:
        rules.append((
            f"Minimum usage fee: ${p.min_usage_fee.fee_dollars:,.2f} on a bill with usage below "
            f"{p.min_usage_fee.up_to_kwh:,} kWh", p.min_usage_fee.source_quote,
        ))
    for r in p.autopay_rules:
        kind = "credit" if r.bill_impact < 0 else "fee"
        setting = "on" if r.autopay_enabled else "off"
        rules.append((f"Autopay: ${abs(r.bill_impact):,.2f} {kind} per bill when autopay is {setting}", r.source_quote))
    for t in p.term_wide_transaction:
        kind = "credit" if t.amount_dollars < 0 else "fee"
        claim = ", only if you claim it" if t.claim_required else ""
        rules.append((
            f"One-time {kind}: ${abs(t.amount_dollars):,.2f} on bill {t.months_passed + 1}{claim}", t.source_quote,
        ))
    if p.processing_fee is not None:
        f = p.processing_fee
        amount = f"{f.value:g}% of each bill" if f.type == ProcessingFeeType.PERCENT else f"${f.value:,.2f} per bill"
        rules.append((f"Payment processing fee: {amount}", f.source_quote))

    return rules
