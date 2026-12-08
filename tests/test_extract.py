"""The call to Claude, with the API replaced by a stand-in. No request leaves the machine."""

import base64
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from analysis.validate_labels import extraction_from_facts, load_facts
from daily_job.extract import MODEL, ExtractionError, extract_label
from daily_job.prompt import PROMPT
from models import LabelExtraction

PDF = b"%PDF-1.4 a label"
UTILITY = "ONCOR ELECTRIC DELIVERY COMPANY"


class FakeClient:
    """Stands in for anthropic.Anthropic. Returns (or raises) what it was given and records the request."""

    def __init__(self, result):
        self.result = result
        self.request = None
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **request):
        self.request = request
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def answer(parsed_output, stop_reason="end_turn"):
    return SimpleNamespace(parsed_output=parsed_output, stop_reason=stop_reason)


def a_label() -> LabelExtraction:
    return extraction_from_facts(load_facts()[0])


def test_the_request_carries_the_pdf_the_prompt_the_utility_and_the_model_to_fill():
    client = FakeClient(answer(a_label()))
    assert extract_label(client, PDF, UTILITY) == a_label()

    request = client.request
    assert request["model"] == MODEL
    assert request["output_format"] is LabelExtraction
    assert request["system"][0]["text"] == PROMPT
    document, text = request["messages"][0]["content"]
    assert document["type"] == "document"
    assert document["source"]["media_type"] == "application/pdf"
    assert base64.standard_b64decode(document["source"]["data"]) == PDF
    assert text["type"] == "text"
    assert UTILITY in text["text"]


@pytest.mark.parametrize(
    "result",
    [
        answer(None, stop_reason="refusal"),
        answer(None, stop_reason="max_tokens"),
        answer(None),
        ValueError("not JSON"),
        anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")),
    ],
)
def test_an_answer_that_cannot_be_used_is_an_extraction_error(result):
    with pytest.raises(ExtractionError):
        extract_label(FakeClient(result), PDF, UTILITY)


def test_a_wrong_api_key_stops_the_job_instead_of_failing_one_label():
    response = httpx.Response(401, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    error = anthropic.AuthenticationError("invalid x-api-key", response=response, body=None)
    with pytest.raises(anthropic.AuthenticationError):
        extract_label(FakeClient(error), PDF, UTILITY)
