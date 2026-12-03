"""Step 5 of the daily job: check each plan's extracted formula against two independent sources.

Three sources of the 500 / 1,000 / 2,000 kWh prices:
  calculated: our formula, from what the LLM extracted
  label:      the prices printed on the EFL (also read by the LLM)
  export:     the Power to Choose export (no LLM involved)

Decision table:
  all three agree                      -> passed
  calculated + label, export differs   -> pass_flagged (export stale or wrong)
  calculated + export, label differs   -> pass_flagged (printed prices misread)
  label + export, calculated differs   -> fail (formula misread)
  nothing agrees                       -> fail

A plan that passes the price check but has quote problems (pipeline/quotes.py) is stored as
pass_flagged with those problems as reasons: its prices reproduce, but a rule the price check
can't see is not backed by the label's text.
"""

import logging
from datetime import datetime, timezone
from decimal import Decimal

from models import ValidationValues, Plan, Validated, Validation
from pipeline.failures import PlanFailure
from pipeline.tdu import ResolvedPlan
from calculation import label_price_cents

log = logging.getLogger(__name__)

LEVELS = ("kwh_500", "kwh_1000", "kwh_2000")
USAGE = {"kwh_500": 500, "kwh_1000": 1000, "kwh_2000": 2000}


def tolerance(printed: float) -> float:
    """Half a unit of the last printed decimal: 14.5 -> 0.05, 7.15 -> 0.005.

    Whole numbers ("10¢") are treated as one decimal. The float has lost trailing zeros
    ("7.10" arrives as 7.1), which only makes the check a little looser, never stricter.
    """
    decimals = max(1, -Decimal(str(printed)).normalize().as_tuple().exponent)
    return 0.5 * 10 ** -decimals


def agrees(a: float | None, b: float | None) -> bool:
    """Within the looser of the two values' printed precision. Missing values never agree."""
    if a is None or b is None:
        return False
    return abs(a - b) <= max(tolerance(a), tolerance(b)) + 1e-9


def all_agree(x: ValidationValues, y: ValidationValues) -> bool:
    return all(agrees(getattr(x, lvl), getattr(y, lvl)) for lvl in LEVELS)


def calculated_prices(r: ResolvedPlan) -> ValidationValues:
    return ValidationValues(**{
        lvl: label_price_cents(r.extracted, r.tdu_base_charge_dollars, r.tdu_usage_charge_cents, kwh)
        for lvl, kwh in USAGE.items()
    })


def decide(calc: ValidationValues, label: ValidationValues, export: ValidationValues) -> tuple[Validated, list[str]]:
    calc_label = all_agree(calc, label)
    calc_export = all_agree(calc, export)
    label_export = all_agree(label, export)

    if calc_label and calc_export:
        return Validated.PASSED, []
    if calc_label:
        return Validated.PASS_FLAGGED, ["export prices differ from the label"]
    if calc_export:
        return Validated.PASS_FLAGGED, ["label's printed prices differ from formula and export; likely misread"]
    if label_export:
        return Validated.FAIL, ["formula doesn't reproduce the label and export prices; formula likely misread"]
    return Validated.FAIL, ["formula, label and export prices all disagree"]


def validate_all(
    plans: list[ResolvedPlan], run_at: datetime | None = None,
) -> tuple[list[Plan], list[PlanFailure]]:
    """Returns plans ready to store (passed or flagged) and failures."""
    run_at = run_at or datetime.now(timezone.utc)
    stored: list[Plan] = []
    failures: list[PlanFailure] = []

    for r in plans:
        calc = calculated_prices(r)
        status, reasons = decide(calc, r.extracted.printed_prices, r.plan.export_prices)

        if status == Validated.FAIL:
            failures.append(PlanFailure(
                plan=r.plan, step="validate",
                reasons=reasons + [
                    f"calculated {calc.model_dump()}",
                    f"label {r.extracted.printed_prices.model_dump()}",
                    f"export {r.plan.export_prices.model_dump()}",
                ],
                raw_output=r.extracted.model_dump(mode="json"),
            ))
            continue

        if r.quote_problems:
            status, reasons = Validated.PASS_FLAGGED, reasons + r.quote_problems

        if status == Validated.PASS_FLAGGED:
            log.warning("Flagged %s / %s: %s", r.plan.provider_name, r.plan.plan_name, reasons)

        stored.append(Plan(
            provider_name=r.plan.provider_name,
            plan_name=r.plan.plan_name,
            utility=r.plan.utility,
            efl_url=r.plan.efl_url,
            term_months=r.plan.term_months,
            renewable_percentage=r.plan.renewable_percentage,
            extracted=r.extracted,
            tdu_base_charge_dollars=r.tdu_base_charge_dollars,
            tdu_usage_charge_cents=r.tdu_usage_charge_cents,
            validation=Validation(
                validated=status,
                export_values=r.plan.export_prices,
                extracted_values=r.extracted.printed_prices,
                calculated_values=calc,
                reasons=reasons,
            ),
            extracted_at=run_at,
        ))

    log.info("Validation: %d passed or flagged, %d failed", len(stored), len(failures))
    return stored, failures
