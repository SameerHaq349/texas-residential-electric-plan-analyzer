"""Step 4, part 2: compare the three readers' answers and write the evals.

    uv run python -m evals.compare

Only the concrete fields are compared: every number, every yes/no, the delivery treatment, whether
the label is flagged and whether it lists any rule that fits no field. Free text (`label_wording`,
`flag_reason`) is ignored, and lists are compared regardless of order.

- All three agree: the label becomes an eval. evals/expected/<label>.json holds the first reader's
  answer (its wording is kept for people to read; it is not graded).
- They differ: the label and the differing fields are listed in evals/report.md, for the owner and
  Claude to settle by looking at the label.
- Settled: the owner's answer for a differing field is written in evals/settled.json. The label
  then becomes an eval, using the first reader whose answer matches what was settled.

Nothing here calls the API. The report also notes where an agreed answer differs from the values
typed in by hand in Step 1, since three readers can share a mistake.
"""

import json
from pathlib import Path

from analysis.validate_labels import extraction_from_facts, load_facts
from evals.read_labels import PDFS_DIR, READERS, READINGS_DIR, reading_path
from models import LabelExtraction

HERE = Path(__file__).parent
EXPECTED_DIR = HERE / "expected"
REPORT = HERE / "report.md"
SETTLED = HERE / "settled.json"  # {label: {"values": {field: value}, "why": "..."}}

FREE_TEXT = {"label_wording", "flag_reason"}


def concrete(label: LabelExtraction) -> dict:
    """The label's concrete values as a flat {field path: value} dict, ready to compare with ==."""
    data = label.model_dump(mode="json")
    data["has_unhandled_rules"] = bool(data.pop("unhandled_rules"))
    return _flatten(_clean(data))


def _clean(value):
    """Drop free text, round numbers, and put every list in a fixed order."""
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items() if key not in FREE_TEXT}
    if isinstance(value, list):
        return sorted((_clean(item) for item in value), key=lambda item: json.dumps(item, sort_keys=True))
    if isinstance(value, float):
        return round(value, 6)
    return value


def _flatten(data: dict, prefix: str = "") -> dict:
    """{"printed_prices": {"kwh_500": 1}} becomes {"printed_prices.kwh_500": 1}. Lists stay whole."""
    flat = {}
    for key, value in data.items():
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{prefix}{key}."))
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def differing_fields(answers: list[dict]) -> list[str]:
    """The top-level fields on which the flattened answers do not all agree."""
    paths = sorted({path for answer in answers for path in answer})
    differing = [path for path in paths if len({json.dumps(a.get(path), sort_keys=True) for a in answers}) > 1]
    return sorted({path.split(".")[0] for path in differing})


def field_value(answer: dict, field: str):
    """One top-level field of a flattened answer, put back together for showing in the report."""
    if field in answer:
        return answer[field]
    return {path.split(".", 1)[1]: value for path, value in answer.items() if path.startswith(field + ".")} or None


def load_readings(label: str, readings_dir: Path) -> list[LabelExtraction] | None:
    """The three readers' answers for a label, in READERS order. None if any is missing."""
    paths = [reading_path(readings_dir, model, label) for model in READERS]
    if not all(path.exists() for path in paths):
        return None
    return [LabelExtraction(**json.loads(path.read_text())["label"]) for path in paths]


def settled_reading(readings: list[LabelExtraction], answers: list[dict], fields: list[str], settled: dict):
    """The first reader's answer that matches the owner's settled values, when those values cover
    every field the readers differ on. None if they do not, or if no reader gave that answer."""
    if not set(fields) <= set(settled):
        return None
    for reading, answer in zip(readings, answers):
        if all(field_value(answer, field) == settled[field] for field in fields):
            return reading
    return None


def compare_all(
    labels: list[str], readings_dir: Path, hand_typed: dict[str, LabelExtraction], settled: dict | None = None
) -> dict:
    """Sort every label into: agreed, settled by the owner, disagreed (with the fields), or not read
    by all three yet. `settled` is {label: {"values": {field: value}, "why": "..."}}."""
    settled = settled or {}
    result = {"agreed": {}, "settled": {}, "disagreed": {}, "unread": [], "differs_from_step_1": {}}
    for label in labels:
        readings = load_readings(label, readings_dir)
        if readings is None:
            result["unread"].append(label)
            continue
        answers = [concrete(reading) for reading in readings]
        fields = differing_fields(answers)
        if fields:
            decision = settled.get(label, {})
            reading = settled_reading(readings, answers, fields, decision.get("values", {}))
            if reading is not None:
                result["settled"][label] = {"reading": reading, "fields": fields, "decision": decision}
                continue
            result["disagreed"][label] = {
                field: {model: field_value(answer, field) for model, answer in zip(READERS, answers)}
                for field in fields
            }
            continue
        result["agreed"][label] = readings[0]
        if label in hand_typed:
            typed = concrete(hand_typed[label])
            fields = differing_fields([answers[0], typed])
            if fields:
                result["differs_from_step_1"][label] = {
                    field: {"readers": field_value(answers[0], field), "step 1": field_value(typed, field)}
                    for field in fields
                }
    return result


def write_report(result: dict, names: dict[str, str]) -> str:
    total = len(result["agreed"]) + len(result["settled"]) + len(result["disagreed"]) + len(result["unread"])
    lines = [
        "# Eval build report",
        "",
        "Written by `uv run python -m evals.compare`. Do not edit by hand.",
        "",
        f"- Labels: {total}",
        f"- All three readers agree on every concrete field: {len(result['agreed'])}",
        f"- Readers differed, settled by the owner: {len(result['settled'])}",
        f"- Readers differ, not settled: {len(result['disagreed'])}",
        f"- Not yet read by all three: {len(result['unread'])}",
        f"- Agreed, but different from the Step 1 hand-typed values: {len(result['differs_from_step_1'])}",
        "",
        f"Readers, in order: {', '.join(READERS)}.",
    ]

    def section(title: str, labels: dict) -> None:
        if not labels:
            return
        lines.extend(["", f"## {title}", ""])
        for label, fields in labels.items():
            lines.append(f"### {label} ({names.get(label, 'unknown plan')})")
            lines.append("")
            for field, values in fields.items():
                lines.append(f"- `{field}`")
                for who, value in values.items():
                    lines.append(f"  - {who}: `{json.dumps(value)}`")
            lines.append("")

    section("Readers differ, not settled", result["disagreed"])
    if result["settled"]:
        lines.extend(["", "## Readers differed, settled by the owner", ""])
        for label, entry in result["settled"].items():
            values = ", ".join(f"`{field}` = `{json.dumps(entry['decision']['values'][field])}`" for field in entry["fields"])
            lines.append(f"- {label} ({names.get(label, 'unknown plan')}): {values}. {entry['decision'].get('why', '')}")
        lines.append("")
    section("Agreed, but different from Step 1", result["differs_from_step_1"])
    if result["unread"]:
        lines.extend(["", "## Not yet read by all three", "", ", ".join(result["unread"])])
    return "\n".join(lines) + "\n"


def main() -> None:
    facts = {f["file"].removesuffix(".pdf"): f for f in load_facts()}
    hand_typed = {label: extraction_from_facts(f) for label, f in facts.items()}
    names = {label: f"{f['provider']} / {f['plan']}" for label, f in facts.items()}
    labels = sorted(path.stem for path in PDFS_DIR.glob("*.pdf"))

    settled = json.loads(SETTLED.read_text()) if SETTLED.exists() else {}
    result = compare_all(labels, READINGS_DIR, hand_typed, settled)

    EXPECTED_DIR.mkdir(exist_ok=True)
    for old in EXPECTED_DIR.glob("*.json"):
        old.unlink()
    evals = result["agreed"] | {label: entry["reading"] for label, entry in result["settled"].items()}
    for label, reading in sorted(evals.items()):
        (EXPECTED_DIR / f"{label}.json").write_text(json.dumps(reading.model_dump(mode="json"), indent=1) + "\n")
    REPORT.write_text(write_report(result, names))

    print(
        f"agreed: {len(result['agreed'])}   settled: {len(result['settled'])}   "
        f"differ: {len(result['disagreed'])}   unread: {len(result['unread'])}"
    )
    print(f"agreed but different from Step 1: {len(result['differs_from_step_1'])}")
    print(f"Evals written to {EXPECTED_DIR.relative_to(HERE.parent)}/, report to {REPORT.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
