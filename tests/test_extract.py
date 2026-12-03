from types import SimpleNamespace

import pytest

from models import (
    BillCredit, BillCreditTier, EnergyChargeTier, ExtractedPlan, MinUsageFee, ProcessingFee,
    ProcessingFeeType, TermWideTransaction, ValidationValues, TDUValuesSource,
)
from pipeline.efl_download import DownloadedEfl
from pipeline.extract import MODEL, TokenTally, check_structure, extract_all, extract_one
from pipeline.ptc import PtcPlan


def make_plan(**overrides) -> ExtractedPlan:
    fields = dict(
        base_charge_dollars=0.0,
        tdu_values_source=TDUValuesSource.LISTED,
        tdu_base_charge_dollars=4.06,
        tdu_usage_charge_cents=6.8673,
        energy_charge_tiers=[EnergyChargeTier(from_kwh=0, to_kwh=None, rate_cents=15.5)],
        printed_prices=ValidationValues(kwh_500=24.0, kwh_1000=22.8, kwh_2000=22.2),
    )
    fields.update(overrides)
    return ExtractedPlan(**fields)


def tiers(*bounds_and_rates):
    return [EnergyChargeTier(from_kwh=f, to_kwh=t, rate_cents=r) for f, t, r in bounds_and_rates]


# check_structure

def test_simple_plan_passes():
    assert check_structure(make_plan()) == []


def test_multi_tier_passes():
    plan = make_plan(energy_charge_tiers=tiers((0, 500, 10.0), (500, 1000, 12.0), (1000, None, 15.0)))
    assert check_structure(plan) == []


def test_tiers_must_start_at_zero():
    problems = check_structure(make_plan(energy_charge_tiers=tiers((100, None, 10.0))))
    assert problems == ["first energy tier doesn't start at 0 kWh"]


def test_tiers_must_be_contiguous():
    problems = check_structure(make_plan(energy_charge_tiers=tiers((0, 500, 10.0), (501, None, 12.0))))
    assert problems == ["energy tiers not contiguous at 500 -> 501"]


def test_last_tier_must_be_open_ended():
    problems = check_structure(make_plan(energy_charge_tiers=tiers((0, 1000, 10.0))))
    assert problems == ["last energy tier has an upper limit"]


def test_tier_must_not_be_reversed():
    problems = check_structure(make_plan(energy_charge_tiers=tiers((0, 1000, 10.0), (1000, 500, 12.0), (500, None, 9.0))))
    assert problems == ["energy tier 1000-500 is empty or reversed"]


def test_no_tiers_at_all():
    assert check_structure(make_plan(energy_charge_tiers=[])) == ["no energy charge tiers"]


@pytest.mark.parametrize("missing", ["tdu_base_charge_dollars", "tdu_usage_charge_cents"])
def test_listed_tdu_needs_both_values(missing):
    assert check_structure(make_plan(**{missing: None})) == ["TDU marked listed but values are missing"]


def test_omitted_tdu_must_not_carry_values():
    plan = make_plan(tdu_values_source=TDUValuesSource.OMITTED)  # still has 4.06 and 6.8673
    assert check_structure(plan) == ["TDU marked omitted but values are given"]


@pytest.mark.parametrize("values, expected", [
    ((None, None), []),
    ((0.0, 0.0), []),   # a label that prints the delivery lines as $0.00
    ((4.06, 6.8673), ["TDU marked bundled but non-zero values are given"]),
])
def test_bundled_tdu_allows_null_or_zero(values, expected):
    plan = make_plan(tdu_values_source=TDUValuesSource.BUNDLED,
                     tdu_base_charge_dollars=values[0], tdu_usage_charge_cents=values[1])
    assert check_structure(plan) == expected


def one_credit(kwh: int, dollars: float) -> BillCredit:
    return BillCredit(additive=True, bill_credit_tiers=[BillCreditTier(from_kwh=kwh, cred_amt_dollars=dollars)])


def one_time(**fields) -> list[TermWideTransaction]:
    return [TermWideTransaction(**{"amount_dollars": 49.99, "months_passed": 0, "claim_required": False, **fields})]


@pytest.mark.parametrize("overrides, expected", [
    (dict(base_charge_dollars=-4.95), "base charge is negative"),
    (dict(energy_charge_tiers=tiers((0, None, -15.5))), "energy rate is negative"),
    (dict(tdu_usage_charge_cents=-6.8673), "TDU charge is negative"),
    (dict(bill_credit=one_credit(1000, -125.0)), "bill credit amount is negative (it must be a positive amount)"),
    (dict(bill_credit=one_credit(-1, 125.0)), "bill credit threshold is negative"),
    (dict(bill_credit=BillCredit(additive=True, bill_credit_tiers=[])), "bill credit has no tiers"),
    (dict(min_usage_fee=MinUsageFee(up_to_kwh=0, fee_dollars=4.99)), "minimum usage fee threshold is not above 0 kWh"),
    (dict(min_usage_fee=MinUsageFee(up_to_kwh=400, fee_dollars=-4.99)), "minimum usage fee is negative"),
    (dict(processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=-2.0)), "processing fee is negative"),
    (dict(processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=200.0)),
     "percent processing fee of 200% is not plausible"),
    (dict(term_wide_transaction=one_time(months_passed=-1)), "one-time amount lands before the contract starts"),
    (dict(term_wide_transaction=one_time(label_spread_months=0)), "one-time amount is spread over less than 1 month"),
    (dict(printed_prices=ValidationValues(kwh_500=24.0, kwh_1000=0.0, kwh_2000=22.2)), "printed price is zero or negative"),
])
def test_wrong_signs_and_impossible_values_are_rejected(overrides, expected):
    assert check_structure(make_plan(**overrides)) == [expected]


def test_plausible_rules_pass():
    plan = make_plan(
        bill_credit=one_credit(1000, 125.0),
        min_usage_fee=MinUsageFee(up_to_kwh=400, fee_dollars=4.99),
        processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=2.0),
        term_wide_transaction=one_time(label_spread_months=12) + one_time(amount_dollars=-100.0, claim_required=True),
    )
    assert check_structure(plan) == []


def test_omitted_tdu_without_values_is_fine():
    plan = make_plan(tdu_values_source=TDUValuesSource.OMITTED,
                     tdu_base_charge_dollars=None, tdu_usage_charge_cents=None)
    assert check_structure(plan) == []


def test_duplicate_credit_thresholds():
    credit = BillCredit(additive=True, bill_credit_tiers=[
        BillCreditTier(from_kwh=1000, cred_amt_dollars=35.0),
        BillCreditTier(from_kwh=1000, cred_amt_dollars=15.0),
    ])
    assert check_structure(make_plan(bill_credit=credit)) == ["bill credit has duplicate thresholds"]


def test_missing_printed_prices():
    problems = check_structure(make_plan(printed_prices=ValidationValues(kwh_500=24.0)))
    assert problems == ["printed prices missing; can't validate"]


# extract_all, with a fake client instead of the API

def ptc_plan(name: str) -> PtcPlan:
    return PtcPlan(provider_name="REP", plan_name=name, utility="ONCOR ELECTRIC DELIVERY COMPANY",
                   term_months=12, renewable_percentage=None, efl_url=name, export_prices=ValidationValues())


class FakeClient:
    """Answers each PDF with the result queued under its bytes."""

    def __init__(self, results: dict[bytes, object]):
        self.results = results
        self.messages = self
        self.requests: list[dict] = []

    def parse(self, *, messages, **kwargs):
        import base64
        self.requests.append({"messages": messages, **kwargs})
        pdf = base64.standard_b64decode(messages[0]["content"][0]["source"]["data"])
        result = self.results[pdf]
        if isinstance(result, Exception):
            raise result
        return result


USAGE = SimpleNamespace(input_tokens=5000, output_tokens=700)


def ok(plan: ExtractedPlan):
    return SimpleNamespace(stop_reason="end_turn", parsed_output=plan, usage=USAGE)


def test_extract_all_sorts_successes_and_failures():
    client = FakeClient({
        b"good": ok(make_plan()),
        b"bad structure": ok(make_plan(energy_charge_tiers=tiers((0, 1000, 10.0)))),
        b"truncated": SimpleNamespace(stop_reason="max_tokens", parsed_output=None, usage=USAGE),
        b"api error": RuntimeError("overloaded"),
    })
    efls = [DownloadedEfl(plan=ptc_plan(name.decode()), pdf=name) for name in client.results]

    extracted, failures = extract_all(efls, client=client)

    assert [e.plan.plan_name for e in extracted] == ["good"]
    by_name = {f.plan.plan_name: f for f in failures}
    assert set(by_name) == {"bad structure", "truncated", "api error"}
    assert by_name["bad structure"].raw_output is not None  # kept for debugging
    assert all(f.step == "extract" for f in failures)


def test_extract_one_sends_the_pdf_first_and_asks_for_the_schema():
    client = FakeClient({b"%PDF label": ok(make_plan())})
    tally = TokenTally()

    result = extract_one(client, b"%PDF label", tally)

    assert result == make_plan()
    request = client.requests[0]
    assert request["model"] == MODEL
    assert request["output_format"] is ExtractedPlan
    assert request["max_tokens"] >= 16000  # room for the model's thinking; see extract.py
    document, text = request["messages"][0]["content"]
    assert document["type"] == "document" and document["source"]["media_type"] == "application/pdf"
    assert text["type"] == "text"
    assert (tally.input_tokens, tally.output_tokens) == (5000, 700)
    assert tally.cost_dollars == pytest.approx(5000 * 2 / 1e6 + 700 * 10 / 1e6)


def test_a_refusal_is_a_failure_not_a_plan():
    refusal = SimpleNamespace(stop_reason="refusal", parsed_output=None, usage=USAGE)
    extracted, failures = extract_all([DownloadedEfl(plan=ptc_plan("r"), pdf=b"r")], client=FakeClient({b"r": refusal}))
    assert extracted == []
    assert "refusal" in failures[0].reasons[0]


def test_rules_that_cannot_be_checked_against_the_label_are_carried_as_quote_problems():
    # The fake "PDF" has no readable text, so the credit's quote can't be confirmed.
    credit = BillCredit(additive=True, bill_credit_tiers=[
        BillCreditTier(from_kwh=1000, cred_amt_dollars=125.0, source_quote="$125 credit at 1,000 kWh")])
    client = FakeClient({b"plain": ok(make_plan()), b"credit": ok(make_plan(bill_credit=credit))})
    efls = [DownloadedEfl(plan=ptc_plan(name.decode()), pdf=name) for name in client.results]

    extracted, failures = extract_all(efls, client=client)

    assert failures == []
    problems = {e.plan.plan_name: e.quote_problems for e in extracted}
    assert problems["plain"] == []
    assert problems["credit"] == ["PDF text not readable; quotes could not be checked against the label"]
