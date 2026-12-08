"""Step 5: run the pipeline's own extraction on every eval label and score it.

    uv run python -m evals.run_evals claude-haiku-5-5 medium           every eval label
    uv run python -m evals.run_evals claude-haiku-5-5 medium 0028 0091  only these labels
    uv run python -m evals.run_evals claude-haiku-5-5 medium run=2      the same again, kept apart
    uv run python -m evals.run_evals                                    no API call: score what is saved

The extraction is the daily job's: the same prompt, the same request, with the model and effort
given on the command line. Each answer is compared with the eval (evals/expected/) on the concrete
fields only, the same comparison that built the evals (evals/compare.py).

Answers are saved under evals/runs/<model>_<effort>_<prompt id>/. The prompt id changes whenever
the prompt or the model's field descriptions change, so a run made with an older prompt is kept
for comparison and never mixed with a newer one. A run made before a field was added to the model
cannot be scored again (its answers no longer fit the model): the results list it as such, and its
scores stay in the git history of evals/results.md. Only missing answers are asked for. `run=2`
repeats a run into its own folder, to see whether the model gives the same answers each time.
This calls the Anthropic API and costs money. The scores are written to evals/results.md.
"""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from pydantic import ValidationError

from analysis.validate_labels import ONCOR_CURRENT
from calculation import check_prices
from daily_job.extract import ExtractionError, ask_claude, make_client
from daily_job.prompt import PROMPT, USER_MESSAGE
from daily_job.ptc import ONCOR
from evals.compare import EXPECTED_DIR, concrete, differing_fields, field_value
from evals.read_labels import PDFS_DIR, WORKERS, OutOfCredit, cost_dollars
from models import LabelExtraction

HERE = Path(__file__).parent
RUNS_DIR = HERE / "runs"
RESULTS = HERE / "results.md"


class MadeWithAnOlderModel(Exception):
    """A run's saved answers do not fit the model as it is now, so the run cannot be scored."""


def prompt_id() -> str:
    """A short id for everything Claude is shown: the prompt, the message and the model's fields."""
    shown = PROMPT + USER_MESSAGE + json.dumps(LabelExtraction.model_json_schema(), sort_keys=True)
    return hashlib.sha256(shown.encode()).hexdigest()[:8]


def run_dir(model: str, effort: str, run: int = 1) -> Path:
    return RUNS_DIR / f"{model}_{effort}_{prompt_id()}_run{run}"


def extract_and_save(client, model: str, effort: str, label: str, folder: Path) -> str:
    """Extract one label and save the answer, or the reason there is none. Returns a progress line."""
    try:
        response = ask_claude(client, (PDFS_DIR / f"{label}.pdf").read_bytes(), ONCOR, model, effort)
    except ExtractionError as error:
        if "credit balance" in str(error).lower():
            raise OutOfCredit("the API account's credit balance is too low") from error
        saved = {"label": None, "error": str(error), "tokens": None}
        line = f"FAILED {label}: {error}"
    else:
        usage = response.usage
        tokens = {
            "input": usage.input_tokens,
            "output": usage.output_tokens,
            "cache_write": usage.cache_creation_input_tokens or 0,
            "cache_read": usage.cache_read_input_tokens or 0,
        }
        saved = {"label": response.parsed_output.model_dump(mode="json"), "error": None, "tokens": tokens}
        line = f"read   {label}  ${cost_dollars(model, tokens):.4f}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{label}.json").write_text(json.dumps(saved, indent=1))
    return line


def score_run(folder: Path, expected_dir: Path = EXPECTED_DIR) -> dict:
    """Compare every saved answer in a run with its eval.

    Returns {"labels": how many were scored, "wrong": {label: {field: {"expected":, "got":}}},
    "failed": {label: reason}, "price_check_failed": [labels], "cost": dollars}.
    Raises MadeWithAnOlderModel when a saved answer does not fit the model as it is now.
    """
    model = folder.name.split("_")[0]
    result = {"labels": 0, "wrong": {}, "failed": {}, "price_check_failed": [], "cost": 0.0}
    for path in sorted(folder.glob("*.json")):
        label = path.stem
        expected_path = expected_dir / f"{label}.json"
        if not expected_path.exists():
            continue
        saved = json.loads(path.read_text())
        result["labels"] += 1
        if saved["label"] is None:
            result["failed"][label] = saved["error"]
            continue
        result["cost"] += cost_dollars(model, saved["tokens"]) if saved["tokens"] else 0.0
        try:
            got_label = LabelExtraction(**saved["label"])
        except ValidationError as error:
            raise MadeWithAnOlderModel(f"{folder.name}: the answer for {label} does not fit the model") from error
        expected, got = concrete(LabelExtraction(**json.loads(expected_path.read_text()))), concrete(got_label)
        fields = differing_fields([expected, got])
        if fields:
            result["wrong"][label] = {
                field: {"expected": field_value(expected, field), "got": field_value(got, field)} for field in fields
            }
        if not check_prices(got_label, ONCOR_CURRENT).passed:
            result["price_check_failed"].append(label)
    return result


def write_results(runs_dir: Path = RUNS_DIR, expected_dir: Path = EXPECTED_DIR) -> str:
    """The scores of every saved run, one section per run."""
    lines = ["# Extraction eval results", "", "Written by `uv run python -m evals.run_evals`. Do not edit by hand.", ""]
    lines.append(f"The prompt in the code now has the id `{prompt_id()}`.")
    for folder in sorted(path for path in runs_dir.glob("*") if path.is_dir()):
        model, effort, prompt, run = folder.name.split("_")
        heading = f"## {model}, effort {effort}, prompt `{prompt}`, {run.replace('run', 'run ')}"
        try:
            score = score_run(folder, expected_dir)
        except MadeWithAnOlderModel:
            lines += [
                "",
                heading,
                "",
                "- Made before a field was added to the model. Its answers no longer fit the model, so it is "
                "not scored here. Its scores are in this file's git history.",
            ]
            continue
        if not score["labels"]:
            continue
        right = score["labels"] - len(score["wrong"]) - len(score["failed"])
        per_field: dict[str, list[str]] = {}
        for label, fields in score["wrong"].items():
            for field in fields:
                per_field.setdefault(field, []).append(label)
        lines += [
            "",
            heading,
            "",
            f"- Labels scored: {score['labels']}",
            f"- Every concrete field right: {right}",
            f"- At least one field wrong: {len(score['wrong'])}",
            f"- No answer: {len(score['failed'])}",
            f"- Price check fails on the extracted values: {', '.join(score['price_check_failed']) or 'none'}",
            f"- Cost: ${score['cost']:.2f}",
        ]
        if per_field:
            lines += ["", "Wrong, by field:", ""]
            lines += [f"- `{field}`: {len(names)} ({', '.join(names)})" for field, names in sorted(per_field.items())]
            lines += ["", "Wrong, by label:", ""]
            for label, fields in score["wrong"].items():
                for field, values in fields.items():
                    lines.append(
                        f"- {label} `{field}`: expected `{json.dumps(values['expected'])}`, "
                        f"got `{json.dumps(values['got'])}`"
                    )
        for label, reason in score["failed"].items():
            lines.append(f"- {label}: no answer ({reason})")
    return "\n".join(lines) + "\n"


def main() -> None:
    if len(sys.argv) >= 3:
        model, effort = sys.argv[1], sys.argv[2]
        wanted = [arg for arg in sys.argv[3:] if not arg.startswith("run=")]
        run = next((int(arg.removeprefix("run=")) for arg in sys.argv[3:] if arg.startswith("run=")), 1)
        load_dotenv()
        folder = run_dir(model, effort, run)
        labels = wanted or sorted(path.stem for path in EXPECTED_DIR.glob("*.json"))
        todo = [label for label in labels if not (folder / f"{label}.json").exists()]
        print(f"{folder.name}   labels: {len(labels)}   answers still needed: {len(todo)}", flush=True)

        client = make_client()
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            jobs = [pool.submit(extract_and_save, client, model, effort, label, folder) for label in todo]
            try:
                for number, job in enumerate(jobs, start=1):
                    print(f"[{number}/{len(jobs)}] {job.result()}", flush=True)
            except OutOfCredit as error:
                pool.shutdown(cancel_futures=True)
                print(f"STOPPED: {error}. Answers saved so far are kept; run again after adding credit.")

    RESULTS.write_text(write_results())
    print(f"Scores written to {RESULTS.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
