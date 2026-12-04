"""Step 4, part 1: three independent readers fill in the model for every label.

    uv run python -m evals.read_labels              every label, every reader
    uv run python -m evals.read_labels 0000 0028    only these labels

Each reader is a different Claude model. A reader sees one label PDF, the model and the reader
instructions (reader_prompt.py). It does not see the pipeline's prompt, the other readers' answers
or the hand-typed values from Step 1.

Every answer is saved as evals/readings/<reader>/<label>.json as soon as it arrives. Running the
script again only asks for the answers that are missing, so a stopped run can be picked up.
This calls the Anthropic API and costs money. evals/compare.py then compares the answers.
"""

import base64
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import ValidationError

from daily_job.ptc import ONCOR
from evals.reader_prompt import READER_MESSAGE, READER_PROMPT
from models import LabelExtraction

HERE = Path(__file__).parent
PDFS_DIR = HERE / "pdfs"
READINGS_DIR = HERE / "readings"

# The three readers, strongest first. Different models, so that one model's blind spot is less
# likely to be shared by all three. No fallback model is set: a fallback would quietly swap in a
# different reader.
READERS = ["claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5"]
EFFORT = "high"
MAX_TOKENS = 16000
WORKERS = 4

# Dollars per million tokens: (input, output, writing the stored prompt, reading the stored prompt).
PRICES = {
    "claude-fable-5-2": (8.00, 40.00, 10.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),  # not a reader; a candidate for the pipeline (Step 5)
}


class ReaderError(Exception):
    """A reader gave no usable answer for a label. The message says why."""


class OutOfCredit(Exception):
    """The API account has no credit left. No request will work, so the whole run stops."""


def read_label(client: anthropic.Anthropic, model: str, pdf: bytes, utility: str) -> tuple[LabelExtraction, dict]:
    """One reader's answer for one label, and the token counts of the request."""
    try:
        response = client.messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            output_config={"effort": EFFORT},
            output_format=LabelExtraction,
            system=[{"type": "text", "text": READER_PROMPT, "cache_control": {"type": "ephemeral"}}],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "document",
                            "source": {
                                "type": "base64",
                                "media_type": "application/pdf",
                                "data": base64.standard_b64encode(pdf).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": READER_MESSAGE.format(utility=utility)},
                    ],
                }
            ],
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise  # the API key is wrong: nothing will work, so the whole run stops
    except anthropic.BadRequestError as error:
        if "credit balance" in str(error).lower():
            raise OutOfCredit("the API account's credit balance is too low") from error
        raise ReaderError(f"the API request failed: {error}") from error
    except anthropic.APIError as error:
        raise ReaderError(f"the API request failed: {error}") from error
    except (ValidationError, ValueError) as error:
        raise ReaderError(f"the answer did not fit the model: {error}") from error

    if response.stop_reason in ("refusal", "max_tokens") or response.parsed_output is None:
        raise ReaderError(f"no complete answer (stop reason: {response.stop_reason})")
    usage = response.usage
    tokens = {
        "input": usage.input_tokens,
        "output": usage.output_tokens,
        "cache_write": usage.cache_creation_input_tokens or 0,
        "cache_read": usage.cache_read_input_tokens or 0,
    }
    return response.parsed_output, tokens


def cost_dollars(model: str, tokens: dict) -> float:
    per_input, per_output, per_write, per_read = PRICES[model]
    return (
        tokens["input"] * per_input
        + tokens["output"] * per_output
        + tokens["cache_write"] * per_write
        + tokens["cache_read"] * per_read
    ) / 1_000_000


def reading_path(readings_dir: Path, model: str, label: str) -> Path:
    return readings_dir / model / f"{label}.json"


def read_and_save(client, model: str, label: str, pdfs_dir: Path, readings_dir: Path) -> str:
    """Ask one reader for one label and save the answer. Returns a line for the progress log."""
    try:
        answer, tokens = read_label(client, model, (pdfs_dir / f"{label}.pdf").read_bytes(), ONCOR)
    except ReaderError as error:
        return f"FAILED {label} {model}: {error}"
    path = reading_path(readings_dir, model, label)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"label": answer.model_dump(mode="json"), "tokens": tokens}, indent=1))
    return f"read   {label} {model}  ${cost_dollars(model, tokens):.3f}"


def spent_dollars(readings_dir: Path = READINGS_DIR) -> float:
    """What every saved answer cost, worked out from its token counts."""
    return sum(
        cost_dollars(path.parent.name, json.loads(path.read_text())["tokens"])
        for path in readings_dir.glob("*/*.json")
    )


def main() -> None:
    load_dotenv()
    wanted = sys.argv[1:] or sorted(path.stem for path in PDFS_DIR.glob("*.pdf"))
    todo = [
        (model, label)
        for label in wanted
        for model in READERS
        if not reading_path(READINGS_DIR, model, label).exists()
    ]
    print(f"labels: {len(wanted)}   answers still needed: {len(todo)}", flush=True)

    client = anthropic.Anthropic(max_retries=5)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        jobs = [pool.submit(read_and_save, client, model, label, PDFS_DIR, READINGS_DIR) for model, label in todo]
        try:
            for number, job in enumerate(jobs, start=1):
                print(f"[{number}/{len(jobs)}] {job.result()}", flush=True)
        except OutOfCredit as error:
            pool.shutdown(cancel_futures=True)
            print(f"STOPPED: {error}. Answers saved so far are kept; run again after adding credit.")

    print(f"Cost of every answer saved so far: ${spent_dollars():.2f}")


if __name__ == "__main__":
    main()
