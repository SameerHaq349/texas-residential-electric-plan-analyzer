"""Building the evals: the reader call (API replaced by a stand-in) and the comparison of answers."""

import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from analysis.validate_labels import ONCOR_CURRENT, extraction_from_facts, load_facts
from calculation import check_prices
from daily_job.prompt import PROMPT
from evals.compare import EXPECTED_DIR, compare_all, concrete, differing_fields, write_report
from evals.read_labels import READERS, OutOfCredit, ReaderError, cost_dollars, read_and_save, read_label, reading_path
from evals.reader_prompt import READER_PROMPT
from daily_job.validate import label_text, quoted_wordings, wording_problems
from evals.read_labels import PDFS_DIR
from models import LabelExtraction, UsageCredit

FACTS = {facts["file"].removesuffix(".pdf"): facts for facts in load_facts()}

# Spark Sure Saver 12: the label's words and its printed prices disagree, so the right reading of
# the label does not reproduce its prices. The daily job holds it for review.
WORDING_AND_ARITHMETIC_DISAGREE = {"0028"}


def label(name: str) -> LabelExtraction:
    return extraction_from_facts(FACTS[name])


def with_credits() -> LabelExtraction:
    """Constellation (0038): two usage credits, at 1000 and 2000 kWh."""
    return label("0038")


class FakeClient:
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
    usage = SimpleNamespace(
        input_tokens=4000, output_tokens=1000, cache_creation_input_tokens=None, cache_read_input_tokens=2000
    )
    return SimpleNamespace(parsed_output=parsed_output, stop_reason=stop_reason, usage=usage)


# --- the reader call ---------------------------------------------------------------------------


def test_a_reader_gets_the_pdf_and_the_reader_instructions_not_the_pipeline_prompt():
    client = FakeClient(answer(label("0000")))
    result, tokens = read_label(client, "claude-fable-5-2", b"%PDF-1.4 a label", "ONCOR ELECTRIC DELIVERY COMPANY")

    assert result == label("0000")
    assert tokens == {"input": 4000, "output": 1000, "cache_write": 0, "cache_read": 2000}
    request = client.request
    assert request["model"] == "claude-fable-5-2"
    assert request["output_format"] is LabelExtraction
    assert request["system"][0]["text"] == READER_PROMPT
    assert READER_PROMPT != PROMPT
    document, text = request["messages"][0]["content"]
    assert document["type"] == "document"
    assert "ONCOR ELECTRIC DELIVERY COMPANY" in text["text"]


def test_a_reader_with_no_complete_answer_is_an_error():
    for response in (answer(None), answer(label("0000"), "refusal"), answer(label("0000"), "max_tokens")):
        with pytest.raises(ReaderError):
            read_label(FakeClient(response), READERS[0], b"%PDF", "ONCOR")
    with pytest.raises(ReaderError):
        read_label(FakeClient(ValueError("not the model")), READERS[0], b"%PDF", "ONCOR")


def bad_request(message: str) -> anthropic.BadRequestError:
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return anthropic.BadRequestError(message, response=httpx.Response(400, request=request), body=None)


def test_running_out_of_credit_stops_the_run_but_another_bad_request_fails_one_label():
    out_of_credit = bad_request("Your credit balance is too low to access the Anthropic API.")
    with pytest.raises(OutOfCredit):
        read_label(FakeClient(out_of_credit), READERS[0], b"%PDF", "ONCOR")
    with pytest.raises(ReaderError):
        read_label(FakeClient(bad_request("The PDF could not be processed.")), READERS[0], b"%PDF", "ONCOR")


def test_cost_is_worked_out_from_the_token_counts():
    tokens = {"input": 1_000_000, "output": 100_000, "cache_write": 0, "cache_read": 1_000_000}
    assert cost_dollars("claude-opus-5-5", tokens) == pytest.approx(4.00 + 2.00 + 0.20)


def test_an_answer_is_saved_and_a_failure_is_not(tmp_path):
    pdfs, readings = tmp_path / "pdfs", tmp_path / "readings"
    pdfs.mkdir()
    (pdfs / "0000.pdf").write_bytes(b"%PDF-1.4")

    line = read_and_save(FakeClient(answer(label("0000"))), READERS[0], "0000", pdfs, readings)
    assert line.startswith("read")
    saved = json.loads(reading_path(readings, READERS[0], "0000").read_text())
    assert LabelExtraction(**saved["label"]) == label("0000")

    line = read_and_save(FakeClient(answer(None)), READERS[1], "0000", pdfs, readings)
    assert line.startswith("FAILED")
    assert not reading_path(readings, READERS[1], "0000").exists()


# --- comparing answers -------------------------------------------------------------------------


def test_wording_and_order_do_not_count():
    one = with_credits()
    assert len(one.usage_credits) == 2
    reworded = [credit.model_copy(update={"label_wording": "said another way"}) for credit in one.usage_credits]
    other = one.model_copy(update={"usage_credits": list(reversed(reworded)), "flag_reason": "a note"})
    assert concrete(one) == concrete(other)


def test_any_listed_rule_counts_but_not_which_sentence():
    plain = label("0000")
    one = plain.model_copy(update={"flagged": True, "unhandled_rules": ["A $3.95 fee applies."]})
    other = plain.model_copy(update={"flagged": True, "unhandled_rules": ["A fee of $3.95 applies to card payments."]})
    assert concrete(one) == concrete(other)
    assert differing_fields([concrete(plain), concrete(one)]) == ["flagged", "has_unhandled_rules"]


def test_a_different_number_is_a_difference():
    one = with_credits()
    credits = [one.usage_credits[0], one.usage_credits[1].model_copy(update={"min_kwh": 2001})]
    other = one.model_copy(update={"usage_credits": credits, "base_charge_dollars": one.base_charge_dollars + 1})
    assert differing_fields([concrete(one), concrete(one), concrete(other)]) == ["base_charge_dollars", "usage_credits"]


def test_a_rule_one_reader_missed_is_a_difference():
    one = with_credits()
    other = one.model_copy(update={"usage_credits": one.usage_credits[:1]})
    printed = one.printed_prices.model_copy(update={"kwh_500": one.printed_prices.kwh_500 + 0.1})
    third = one.model_copy(update={"printed_prices": printed})
    assert differing_fields([concrete(one), concrete(other), concrete(third)]) == ["printed_prices", "usage_credits"]


def save(readings, model, name, reading):
    path = reading_path(readings, model, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"label": reading.model_dump(mode="json"), "tokens": {}}))


def test_labels_are_sorted_into_agreed_differing_and_unread(tmp_path):
    # 0000: all three agree, and match Step 1.
    for model in READERS:
        save(tmp_path, model, "0000", label("0000"))
    # 0001: the third reader has a different base charge.
    for model in READERS[:2]:
        save(tmp_path, model, "0001", label("0001"))
    save(tmp_path, READERS[2], "0001", label("0001").model_copy(update={"base_charge_dollars": 9.95}))
    # 0002: only two readers have answered.
    for model in READERS[:2]:
        save(tmp_path, model, "0002", label("0002"))
    # 0038: all three agree with each other, but not with the Step 1 values.
    extra = UsageCredit(min_kwh=3000, amount_dollars=10, label_wording="x")
    for model in READERS:
        save(tmp_path, model, "0038", with_credits().model_copy(update={"usage_credits": [extra]}))

    hand_typed = {name: label(name) for name in ("0000", "0001", "0002", "0038")}
    result = compare_all(["0000", "0001", "0002", "0038"], tmp_path, hand_typed)

    assert list(result["agreed"]) == ["0000", "0038"]
    assert result["agreed"]["0000"] == label("0000")
    assert result["disagreed"] == {
        "0001": {
            "base_charge_dollars": {
                READERS[0]: label("0001").base_charge_dollars,
                READERS[1]: label("0001").base_charge_dollars,
                READERS[2]: 9.95,
            }
        }
    }
    assert result["unread"] == ["0002"]
    assert list(result["differs_from_step_1"]) == ["0038"]
    assert list(result["differs_from_step_1"]["0038"]) == ["usage_credits"]

    report = write_report(result, {"0001": "Example Energy / Example 12"})
    assert "All three readers agree on every concrete field: 2" in report
    assert "### 0001 (Example Energy / Example 12)" in report
    assert "9.95" in report


def test_a_difference_the_owner_settled_becomes_an_eval(tmp_path):
    flagged = label("0000").model_copy(update={"flagged": True, "flag_reason": "looks odd"})
    save(tmp_path, READERS[0], "0000", flagged)
    for model in READERS[1:]:
        save(tmp_path, model, "0000", label("0000"))
    hand_typed = {"0000": label("0000")}

    # Not settled: it stays a difference.
    assert list(compare_all(["0000"], tmp_path, hand_typed)["disagreed"]) == ["0000"]

    # Settled as not flagged: the eval is the first reader that said so, here the second one.
    settled = {"0000": {"values": {"flagged": False}, "why": "nothing odd about it"}}
    result = compare_all(["0000"], tmp_path, hand_typed, settled)
    assert result["disagreed"] == {}
    assert result["settled"]["0000"]["reading"] == label("0000")
    assert "nothing odd about it" in write_report(result, {})

    # A settled value for another field does not cover this difference.
    other = {"0000": {"values": {"requires_autopay": False}}}
    assert list(compare_all(["0000"], tmp_path, hand_typed, other)["disagreed"]) == ["0000"]

    # A settled value no reader gave is not made up: the label stays a difference.
    save(tmp_path, READERS[0], "0001", label("0001").model_copy(update={"term_months": 5}))
    for model in READERS[1:]:
        save(tmp_path, model, "0001", label("0001").model_copy(update={"term_months": 6}))
    nobody = {"0001": {"values": {"term_months": 7}}}
    assert list(compare_all(["0001"], tmp_path, {}, nobody)["disagreed"]) == ["0001"]


# --- the evals as tests of the calculation -----------------------------------------------------


def test_the_calculation_reproduces_the_printed_prices_of_every_eval():
    """Each eval is a label three independent readers agreed on, or the owner settled. From its
    values, the calculation must give the three average prices the label prints."""
    evals = sorted(EXPECTED_DIR.glob("*.json"))
    assert len(evals) == 145
    for path in evals:
        check = check_prices(LabelExtraction(**json.loads(path.read_text())), ONCOR_CURRENT)
        if path.stem in WORDING_AND_ARITHMETIC_DISAGREE:
            assert not check.passed, f"{path.stem} now passes: take it off the list"
        else:
            assert check.passed, f"{path.stem}: printed {check.printed}, calculated {check.calculated}"


def test_the_wording_every_eval_quotes_is_in_the_text_of_its_pdf():
    checked = 0
    for path in sorted(EXPECTED_DIR.glob("*.json")):
        expected = LabelExtraction(**json.loads(path.read_text()))
        if quoted_wordings(expected):
            text = label_text((PDFS_DIR / f"{path.stem}.pdf").read_bytes())
            assert wording_problems(expected, text) == [], path.stem
            checked += 1
    assert checked == 48


# --- Step 5: scoring the pipeline's extraction against the evals ------------------------------


def test_a_run_is_scored_field_by_field_against_the_evals(tmp_path):
    from evals.run_evals import score_run, write_results

    expected, runs = tmp_path / "expected", tmp_path / "runs"
    folder = runs / "claude-haiku-5-5_medium_abc12345_run1"
    expected.mkdir()
    folder.mkdir(parents=True)
    tokens = {"input": 1_000_000, "output": 0, "cache_write": 0, "cache_read": 0}

    def save_answer(name, answer, error=None):
        saved = {"label": answer and answer.model_dump(mode="json"), "error": error, "tokens": answer and tokens}
        (folder / f"{name}.json").write_text(json.dumps(saved))

    for name in ("0000", "0001", "0002"):
        (expected / f"{name}.json").write_text(json.dumps(label(name).model_dump(mode="json")))
    save_answer("0000", label("0000"))  # right
    save_answer("0001", label("0001").model_copy(update={"flagged": True, "flag_reason": "odd"}))  # over-flagged
    save_answer("0002", None, "the answer was cut off before it was complete")  # no answer
    save_answer("0003", label("0003"))  # not an eval: ignored

    score = score_run(folder, expected)
    assert score["labels"] == 3
    assert score["wrong"] == {"0001": {"flagged": {"expected": False, "got": True}}}
    assert score["failed"] == {"0002": "the answer was cut off before it was complete"}
    assert score["price_check_failed"] == []
    assert score["cost"] == pytest.approx(0.20)  # two answers of a million input tokens at $0.10

    results = write_results(runs, expected)
    assert "## claude-haiku-5-5, effort medium, prompt `abc12345`, run 1" in results
    assert "- Every concrete field right: 1" in results
    assert "- `flagged`: 1 (0001)" in results
    assert "- 0002: no answer" in results


def test_a_run_made_before_a_field_was_added_is_listed_but_not_scored(tmp_path):
    from evals.run_evals import MadeWithAnOlderModel, score_run, write_results

    expected, runs = tmp_path / "expected", tmp_path / "runs"
    folder = runs / "claude-haiku-5-5_medium_abc12345_run1"
    expected.mkdir()
    folder.mkdir(parents=True)
    (expected / "0000.json").write_text(json.dumps(label("0000").model_dump(mode="json")))
    old_answer = label("0000").model_dump(mode="json")
    del old_answer["requires_paperless"]  # as if the model had no such field when the run was made
    (folder / "0000.json").write_text(json.dumps({"label": old_answer, "error": None, "tokens": None}))

    with pytest.raises(MadeWithAnOlderModel):
        score_run(folder, expected)
    results = write_results(runs, expected)
    assert "## claude-haiku-5-5, effort medium, prompt `abc12345`, run 1" in results
    assert "not scored here" in results


def test_the_prompt_id_changes_when_the_prompt_changes(monkeypatch):
    import evals.run_evals as run_evals

    before = run_evals.prompt_id()
    monkeypatch.setattr(run_evals, "PROMPT", run_evals.PROMPT + " One more rule.")
    assert run_evals.prompt_id() != before
