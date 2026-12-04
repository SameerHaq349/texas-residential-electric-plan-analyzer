"""Daily job, part 4: send one label to Claude and get a LabelExtraction back.

The label goes as the PDF itself, not as text pulled out of it, because several providers' PDFs
lose letters or scramble the order when their text is extracted (see analysis/efl-findings.md).
The answer is constrained to the LabelExtraction model's shape, so it always has every field.
"""

import base64

import anthropic
from pydantic import ValidationError

from daily_job.prompt import PROMPT, USER_MESSAGE
from models import LabelExtraction

# Chosen in Step 5: the cheapest model that got every eval right (145 of 145, three runs in a row).
# Before changing the model, the effort or the prompt, run the evals: evals/run_evals.py.
MODEL = "claude-haiku-5-5"
EFFORT = "medium"  # how hard the model thinks: low, medium, high, xhigh or max
MAX_TOKENS = 16000


class ExtractionError(Exception):
    """Claude's answer could not be read into LabelExtraction. The message says why."""


def make_client() -> anthropic.Anthropic:
    """Reads ANTHROPIC_API_KEY from the environment. Retries a failed request up to five times."""
    return anthropic.Anthropic(max_retries=5)


def extract_label(client: anthropic.Anthropic, pdf: bytes, utility: str) -> LabelExtraction:
    """`utility` is the plan's utility as Power to Choose names it. A label that covers several
    utilities' areas is read for that one."""
    return ask_claude(client, pdf, utility).parsed_output


def ask_claude(client: anthropic.Anthropic, pdf: bytes, utility: str, model: str = MODEL, effort: str = EFFORT):
    """Send one label and return Claude's whole response: the filled-in model is in
    `.parsed_output`, the token counts in `.usage`. The evals call this to try other models."""
    try:
        response = client.messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            output_config={"effort": effort},
            output_format=LabelExtraction,
            # The prompt is the same for every label, so it is marked for caching.
            system=[{"type": "text", "text": PROMPT, "cache_control": {"type": "ephemeral"}}],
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
                        {"type": "text", "text": USER_MESSAGE.format(utility=utility)},
                    ],
                }
            ],
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise  # the API key is wrong: no label will work, so the whole job stops here
    except anthropic.APIError as error:
        raise ExtractionError(f"the API request failed: {error}") from error
    except (ValidationError, ValueError) as error:
        raise ExtractionError(f"the answer did not fit the model: {error}") from error

    if response.stop_reason == "refusal":
        raise ExtractionError("the model declined to read this label")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("the answer was cut off before it was complete")
    if response.parsed_output is None:
        raise ExtractionError("the answer did not contain the model")
    return response
