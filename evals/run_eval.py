"""Measures how accurately the extraction step reads labels, field by field.

    python evals/run_eval.py                 # re-extract every label with the API and compare (costs money)
    python evals/run_eval.py --check-truth   # no API: check the truth files against their own printed prices

Each label in evals/labels/<name>.pdf has a hand-labelled answer in evals/truth/<name>.json. The
pipeline's price check can't see every rule (tests/test_validate.py lists what it misses), so this
is the only measure of whether those rules are read correctly. Run it after any change to
pipeline/prompt.py or the model.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import ExtractedPlan, TDUValuesSource, ValidationValues  # noqa: E402
from pipeline.extract import TokenTally, check_structure, extract_one  # noqa: E402
from pipeline.validate import LEVELS, USAGE, agrees  # noqa: E402
from calculation import label_price_cents  # noqa: E402

HERE = Path(__file__).resolve().parent
ONCOR_REFERENCE = (4.06, 6.8673)  # only for --check-truth on labels that omit delivery charges


def comparable(plan: ExtractedPlan) -> dict[str, object]:
    """The fields that decide a bill, in a form where equal plans compare equal.

    Left out: source quotes and the cancellation fee (free text, checked by reading), and the
    `additive` flag when there is only one credit (it changes nothing).
    """
    credit = plan.bill_credit
    credit_tiers = sorted((t.from_kwh, t.cred_amt_dollars) for t in credit.bill_credit_tiers) if credit else []
    return {
        "base_charge_dollars": plan.base_charge_dollars,
        "tdu_values_source": plan.tdu_values_source.value,
        "tdu_base_charge_dollars": plan.tdu_base_charge_dollars or None,   # 0 and null both mean "none"
        "tdu_usage_charge_cents": plan.tdu_usage_charge_cents or None,
        "energy_charge_tiers": [(t.from_kwh, t.to_kwh, t.rate_cents) for t in plan.energy_charge_tiers],
        "bill_credit_tiers": credit_tiers,
        "bill_credit_additive": credit.additive if credit and len(credit_tiers) > 1 else None,
        "min_usage_fee": (plan.min_usage_fee.up_to_kwh, plan.min_usage_fee.fee_dollars) if plan.min_usage_fee else None,
        "processing_fee": (plan.processing_fee.type.value, plan.processing_fee.value) if plan.processing_fee else None,
        "autopay_rules": sorted((r.autopay_enabled, r.bill_impact) for r in plan.autopay_rules),
        "term_wide_transaction": sorted(
            (t.amount_dollars, t.months_passed, t.claim_required, t.label_spread_months or 0)
            for t in plan.term_wide_transaction
        ),
        "printed_prices": (plan.printed_prices.kwh_500, plan.printed_prices.kwh_1000, plan.printed_prices.kwh_2000),
        "issue_date": plan.issue_date.isoformat() if plan.issue_date else None,
    }


def _same(a: object, b: object) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-6
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def diff(truth: ExtractedPlan, got: ExtractedPlan) -> list[tuple[str, object, object]]:
    """(field, expected, got) for every field that differs."""
    expected, actual = comparable(truth), comparable(got)
    return [(field, expected[field], actual[field]) for field in expected if not _same(expected[field], actual[field])]


def load_truth() -> list[tuple[str, dict, ExtractedPlan]]:
    cases = []
    for path in sorted((HERE / "truth").glob("*.json")):
        data = json.loads(path.read_text())
        cases.append((path.stem, data, ExtractedPlan.model_validate(data["extracted"])))
    return cases


def check_truth() -> int:
    """Each truth file must pass the structure checks and reproduce the label's printed prices,
    unless it records why the label itself doesn't add up (`known_conflict`)."""
    bad = 0
    for name, data, truth in load_truth():
        problems = check_structure(truth)
        if truth.tdu_values_source == TDUValuesSource.LISTED:
            tdu = (truth.tdu_base_charge_dollars, truth.tdu_usage_charge_cents)
        elif truth.tdu_values_source == TDUValuesSource.BUNDLED:
            tdu = (0.0, 0.0)
        else:
            tdu = ONCOR_REFERENCE
        if not problems:
            for level in LEVELS:
                calculated = label_price_cents(truth, tdu[0], tdu[1], USAGE[level])
                printed = getattr(truth.printed_prices, level)
                if not agrees(calculated, printed):
                    problems.append(f"{level}: rules give {calculated:.3f}¢, label prints {printed}¢")
            export = ValidationValues.model_validate(data.get("export_prices") or {})
            for level in LEVELS:
                if getattr(export, level) is not None and not agrees(getattr(truth.printed_prices, level), getattr(export, level)):
                    problems.append(f"{level}: label prints {getattr(truth.printed_prices, level)}¢, "
                                    f"Power to Choose lists {getattr(export, level)}¢ (note only)")
        conflict = data.get("known_conflict")
        real = [p for p in problems if "(note only)" not in p]
        status = "ok" if not real else ("known conflict" if conflict else "PROBLEM")
        print(f"{status:15} {name}")
        for p in problems:
            print(f"                  {p}")
        if conflict:
            print(f"                  recorded: {conflict}")
        bad += bool(real) and not conflict
    print(f"\n{bad} truth file(s) with unexplained problems")
    return 1 if bad else 0


def run() -> int:
    import anthropic
    from dotenv import load_dotenv

    load_dotenv(HERE.parent / ".env")
    client = anthropic.Anthropic()
    tally = TokenTally()
    right, total = Counter(), Counter()
    wrong_labels = 0

    for name, _, truth in load_truth():
        pdf = (HERE / "labels" / f"{name}.pdf").read_bytes()
        try:
            got = extract_one(client, pdf, tally)
        except Exception as e:
            print(f"FAILED          {name}: {type(e).__name__}: {e}")
            wrong_labels += 1
            for field in comparable(truth):
                total[field] += 1
            continue
        differences = diff(truth, got)
        wrong = {field for field, _, _ in differences}
        for field in comparable(truth):
            total[field] += 1
            right[field] += field not in wrong
        wrong_labels += bool(differences)
        print(f"{'ok' if not differences else 'MISMATCH':15} {name}")
        for field, expected, actual in differences:
            print(f"                  {field}: expected {expected}, got {actual}")

    labels = total[next(iter(total))] if total else 0
    print(f"\n{labels - wrong_labels} of {labels} labels read with every field right")
    for field in total:
        print(f"  {field:26} {right[field]}/{total[field]}")
    print(f"tokens: {tally.input_tokens} in, {tally.output_tokens} out, about ${tally.cost_dollars:.2f}")
    return 1 if wrong_labels else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check-truth", action="store_true", help="no API calls: check the truth files themselves")
    sys.exit(check_truth() if parser.parse_args().check_truth else run())
