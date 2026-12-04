"""Step 1 check: does the calculation reproduce the prices printed on every label?

Reads analysis/label_facts/*.json (typed in by hand from each label), turns each into the
LabelExtraction model, runs the same price check the daily job will use, and writes
analysis/validation.csv.

Run from the repo root:  uv run python -m analysis.validate_labels
"""

import csv
import json
from pathlib import Path

from calculation import check_prices, term_bills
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

HERE = Path(__file__).parent
FACTS_DIR = HERE / "label_facts"
REPORT = HERE / "validation.csv"

# Oncor's current delivery charges: the pair printed on 110 of the 116 labels that print numbers.
ONCOR_CURRENT = DeliveryCharges(fixed_dollars=4.06, per_kwh_cents=6.8673)

EXAMPLE_TOLERANCE_DOLLARS = 0.005 + 1e-9

TREATMENTS = {
    "listed": DeliveryTreatment.PRINTED,
    "passed_through_no_numbers_printed": DeliveryTreatment.PASSED_THROUGH_NOT_PRINTED,
    "bundled_into_plan_charges": DeliveryTreatment.INCLUDED_IN_PLAN_CHARGES,
}


def load_facts() -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(FACTS_DIR.glob("*.json"))]


def extraction_from_facts(facts: dict) -> LabelExtraction:
    """Turn one label's hand-typed facts into the LabelExtraction model."""
    treatment = TREATMENTS[facts["delivery"]["treatment"]]
    printed_delivery = treatment == DeliveryTreatment.PRINTED

    autopay_credit = None
    no_autopay_fee = None
    card_fee = None
    min_fee = None
    one_time_fees = []
    one_time_credits = []
    for item in facts["other_items"]:
        kind = item["kind"]
        if kind in ("credit_when_on_autopay", "credit_when_on_autopay_and_paperless"):
            autopay_credit = AutopayCredit(
                amount_dollars=item["amount_dollars"],
                card_required=item.get("card_required", False),
                first_bill_without_autopay=item.get("first_bill_without_autopay", False),
                paperless_required=kind == "credit_when_on_autopay_and_paperless",
                label_wording=item["wording"],
            )
        elif kind == "fee_when_not_on_autopay":
            no_autopay_fee = NoAutopayFee(amount_dollars=item["amount_dollars"], label_wording=item["wording"])
        elif kind == "card_processing_fee":
            card_fee = CardFee(percent=item["percent"], label_wording=item["wording"])
        elif kind == "minimum_usage_fee":
            min_fee = MinimumUsageFee(
                waived_at_kwh=item["applies_when_usage_below_kwh"],
                amount_dollars=item["amount_dollars"],
                label_wording=item["wording"],
            )
        elif kind == "one_time_fee":
            one_time_fees.append(
                OneTimeFee(
                    amount_dollars=item["amount_dollars"],
                    bill_number=item["bill_number"],
                    label_spread_months=item.get("printed_prices_spread_it_over_months"),
                    label_wording=item["wording"],
                )
            )
        elif kind == "one_time_credit_customer_must_claim":
            one_time_credits.append(
                OneTimeCredit(
                    amount_dollars=item["amount_dollars"],
                    bill_number=item["bill_number"],
                    must_be_claimed=True,
                    label_wording=item["wording"],
                )
            )
        else:
            raise ValueError(f"{facts['file']}: unknown item kind {kind!r}")

    printed = facts["printed_avg_price_cents"]
    return LabelExtraction(
        term_months=facts["term_months"],
        printed_prices=AveragePrices(kwh_500=printed["500"], kwh_1000=printed["1000"], kwh_2000=printed["2000"]),
        base_charge_dollars=facts["base_charge_dollars"],
        energy_tiers=[EnergyTier(**tier) for tier in facts["energy_charge_tiers"]],
        delivery_treatment=treatment,
        delivery_fixed_dollars=facts["delivery"]["fixed_dollars"] if printed_delivery else None,
        delivery_per_kwh_cents=facts["delivery"]["per_kwh_cents"] if printed_delivery else None,
        usage_credits=[
            UsageCredit(min_kwh=c["min_kwh"], amount_dollars=c["amount_dollars"], label_wording=c["wording"])
            for c in facts["usage_credits"]
        ],
        minimum_usage_fee=min_fee,
        autopay_credit=autopay_credit,
        no_autopay_fee=no_autopay_fee,
        one_time_fees=one_time_fees,
        one_time_credits=one_time_credits,
        card_fee=card_fee,
        requires_autopay=any(r.startswith("autopay") for r in facts["requirements"]),
        requires_paperless=any("paperless" in r for r in facts["requirements"]),
        # Every rule on these 145 labels fits a field, so none is flagged.
        flagged=False,
        flag_reason=None,
        unhandled_rules=[],
    )


def check_label(facts: dict) -> dict:
    """One row of the report: printed and calculated price at each usage level, and whether they match."""
    check = check_prices(extraction_from_facts(facts), ONCOR_CURRENT)
    return {
        "file": facts["file"],
        "provider": facts["provider"],
        "plan": facts["plan"],
        "term_months": facts["term_months"],
        "printed_500_avg_price": check.printed.kwh_500,
        "calculated_500_avg_price": round(check.calculated.kwh_500, 4),
        "printed_1000_avg_price": check.printed.kwh_1000,
        "calculated_1000_avg_price": round(check.calculated.kwh_1000, 4),
        "printed_2000_avg_price": check.printed.kwh_2000,
        "calculated_2000_avg_price": round(check.calculated.kwh_2000, 4),
        "match": "yes" if check.passed else "NO",
    }


def check_worked_examples(facts: dict) -> list[tuple[int, float, float, bool]]:
    """Some labels print example bills ("If you use 300 kWh, you will be billed $44.57").

    Returns (kwh, printed dollars, calculated dollars, match) for each. These labels assume autopay.
    """
    label = extraction_from_facts(facts)
    results = []
    for example in facts.get("worked_examples", []):
        calculated = term_bills(label, ONCOR_CURRENT, [example["kwh"]], Shopper())[0]
        ok = abs(calculated - example["bill_dollars"]) <= EXAMPLE_TOLERANCE_DOLLARS
        results.append((example["kwh"], example["bill_dollars"], calculated, ok))
    return results


def main() -> None:
    all_facts = load_facts()
    rows = [check_label(f) for f in all_facts]
    with REPORT.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    matched = sum(r["match"] == "yes" for r in rows)
    print(f"Labels: {len(rows)}   all three prices match: {matched}   not matching: {len(rows) - matched}")
    for r in rows:
        if r["match"] != "yes":
            print("  NO MATCH", r)

    examples = [(f["file"], *e) for f in all_facts for e in check_worked_examples(f)]
    ok = sum(e[-1] for e in examples)
    print(f"Worked bill examples printed on labels: {len(examples)}   match to the cent: {ok}")
    for e in examples:
        if not e[-1]:
            print("  NO MATCH", e)
    print(f"Report written to {REPORT.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
