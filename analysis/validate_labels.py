"""Step 1 check: does the calculation reproduce the prices printed on every label?

Reads analysis/label_facts/*.json (typed in by hand from each label), calculates the average price
at 500, 1,000 and 2,000 kWh with calculation.py, and writes analysis/validation.csv.

Run from the repo root:  uv run python -m analysis.validate_labels
"""

import csv
import json
from pathlib import Path

from calculation import (
    EnergyTier,
    MinimumUsageFee,
    OneTimeItem,
    Plan,
    Shopper,
    UsageCredit,
    label_average_price_cents,
    term_bills,
)

HERE = Path(__file__).parent
FACTS_DIR = HERE / "label_facts"
REPORT = HERE / "validation.csv"

# Oncor's delivery charges, used only for labels that say delivery is passed through but print no
# numbers. This is the pair printed on 110 of the 116 labels that do print numbers.
ONCOR_FIXED_DOLLARS = 4.06
ONCOR_PER_KWH_CENTS = 6.8673

USAGE_LEVELS = (500, 1000, 2000)

# A calculated price matches when it rounds to the printed one. Printed prices have one decimal,
# so that is within 0.05 cents. The tiny extra allows for floating-point noise at exactly 0.05.
PRICE_TOLERANCE_CENTS = 0.05 + 1e-9
EXAMPLE_TOLERANCE_DOLLARS = 0.005 + 1e-9


def load_facts() -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(FACTS_DIR.glob("*.json"))]


def plan_from_facts(facts: dict) -> Plan:
    """Turn one label's facts into the Plan the calculation uses."""
    delivery = facts["delivery"]
    if delivery["treatment"] == "passed_through_no_numbers_printed":
        fixed, per_kwh = ONCOR_FIXED_DOLLARS, ONCOR_PER_KWH_CENTS
    else:  # "listed" uses the label's numbers; "bundled_into_plan_charges" is stored as zero
        fixed, per_kwh = delivery["fixed_dollars"], delivery["per_kwh_cents"]

    autopay_credit = 0.0
    no_autopay_fee = 0.0
    card_fee_percent = 0.0
    min_fee = None
    one_time = []
    for item in facts["other_items"]:
        kind = item["kind"]
        if kind in ("credit_when_on_autopay", "credit_when_on_autopay_and_paperless"):
            autopay_credit = item["amount_dollars"]
        elif kind == "fee_when_not_on_autopay":
            no_autopay_fee = item["amount_dollars"]
        elif kind == "card_processing_fee":
            card_fee_percent = item["percent"]
        elif kind == "minimum_usage_fee":
            min_fee = MinimumUsageFee(item["applies_when_usage_below_kwh"], item["amount_dollars"])
        elif kind == "one_time_fee":
            one_time.append(
                OneTimeItem(
                    amount_dollars=item["amount_dollars"],
                    bill_number=item["bill_number"],
                    must_be_claimed=False,
                    label_spread_months=item.get("printed_prices_spread_it_over_months"),
                )
            )
        elif kind == "one_time_credit_customer_must_claim":
            one_time.append(
                OneTimeItem(
                    amount_dollars=-item["amount_dollars"],
                    bill_number=item["bill_number"],
                    must_be_claimed=True,
                    label_spread_months=None,
                )
            )
        else:
            raise ValueError(f"{facts['file']}: unknown item kind {kind!r}")

    return Plan(
        base_charge_dollars=facts["base_charge_dollars"],
        energy_tiers=tuple(
            EnergyTier(t["from_kwh"], t["to_kwh"], t["rate_cents"]) for t in facts["energy_charge_tiers"]
        ),
        delivery_fixed_dollars=fixed,
        delivery_per_kwh_cents=per_kwh,
        usage_credits=tuple(UsageCredit(c["min_kwh"], c["amount_dollars"]) for c in facts["usage_credits"]),
        minimum_usage_fee=min_fee,
        autopay_credit_dollars=autopay_credit,
        no_autopay_fee_dollars=no_autopay_fee,
        one_time_items=tuple(one_time),
        card_fee_percent=card_fee_percent,
    )


def check_label(facts: dict) -> dict:
    """One row of the report: printed and calculated price at each usage level, and whether they match."""
    plan = plan_from_facts(facts)
    row = {
        "file": facts["file"],
        "provider": facts["provider"],
        "plan": facts["plan"],
        "term_months": facts["term_months"],
    }
    all_match = True
    for kwh in USAGE_LEVELS:
        printed = facts["printed_avg_price_cents"][str(kwh)]
        calculated = label_average_price_cents(plan, kwh)
        row[f"printed_{kwh}_avg_price"] = printed
        row[f"calculated_{kwh}_avg_price"] = round(calculated, 4)
        if abs(calculated - printed) > PRICE_TOLERANCE_CENTS:
            all_match = False
    row["match"] = "yes" if all_match else "NO"
    return row


def check_worked_examples(facts: dict) -> list[tuple[int, float, float, bool]]:
    """Some labels print example bills ("If you use 300 kWh, you will be billed $44.57").

    Returns (kwh, printed dollars, calculated dollars, match) for each. These labels assume autopay.
    """
    plan = plan_from_facts(facts)
    on_autopay = Shopper(on_autopay=True, pays_by_card=False, claims_credits=False)
    results = []
    for example in facts.get("worked_examples", []):
        calculated = term_bills(plan, [example["kwh"]], on_autopay)[0]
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
