"""Step 3 of the daily job: send each EFL PDF to Claude and get back an ExtractedPlan."""

import base64
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import anthropic
from pydantic import BaseModel

from models import ExtractedPlan, ProcessingFeeType, TDUValuesSource
from pipeline.efl_download import DownloadedEfl
from pipeline.failures import PlanFailure
from pipeline.prompt import SYSTEM_PROMPT, USER_PROMPT
from pipeline.ptc import PtcPlan
from pipeline.quotes import check_quotes, pdf_text

log = logging.getLogger(__name__)

MODEL = "claude-sonnet-5-5"
INPUT_USD_PER_MTOK = 2.0    # MODEL's list prices, only used to log what a run cost
OUTPUT_USD_PER_MTOK = 10.0
# The model thinks before answering and that thinking counts against this cap, so it needs
# headroom: too low and the reply is cut off (stop_reason "max_tokens") and the plan fails.
MAX_TOKENS = 16000
MAX_WORKERS = 4  # labels extracted in parallel
MAX_PERCENT_FEE = 25.0  # a percent processing fee above this is a misread, not a real fee


class ExtractedEfl(BaseModel):
    plan: PtcPlan
    extracted: ExtractedPlan
    quote_problems: list[str] = []  # from check_quotes; flags the plan in step 5


class TokenTally:
    """Adds up the tokens used across the worker threads, so a run can report its cost."""

    def __init__(self) -> None:
        self.input_tokens = 0
        self.output_tokens = 0
        self._lock = threading.Lock()

    def add(self, usage) -> None:
        with self._lock:
            self.input_tokens += usage.input_tokens
            self.output_tokens += usage.output_tokens

    @property
    def cost_dollars(self) -> float:
        return (self.input_tokens * INPUT_USD_PER_MTOK + self.output_tokens * OUTPUT_USD_PER_MTOK) / 1e6


class ExtractionError(Exception):
    pass


def extract_one(
    client: anthropic.Anthropic, pdf: bytes, tally: TokenTally | None = None,
) -> ExtractedPlan:
    """Send one PDF to Claude. Structured outputs make the reply match ExtractedPlan's schema."""
    response = client.messages.parse(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": base64.standard_b64encode(pdf).decode(),
                    },
                },
                {"type": "text", "text": USER_PROMPT},
            ],
        }],
        output_format=ExtractedPlan,
    )
    if tally is not None:
        tally.add(response.usage)
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise ExtractionError(f"no usable output (stop_reason: {response.stop_reason})")
    return response.parsed_output


def check_structure(plan: ExtractedPlan) -> list[str]:
    """Checks the schema can't express. Returns the problems found; empty means OK."""
    problems: list[str] = []

    tiers = plan.energy_charge_tiers
    if not tiers:
        problems.append("no energy charge tiers")
    else:
        if tiers[0].from_kwh != 0:
            problems.append("first energy tier doesn't start at 0 kWh")
        for prev, curr in zip(tiers, tiers[1:]):
            if prev.to_kwh is None or prev.to_kwh != curr.from_kwh:
                problems.append(f"energy tiers not contiguous at {prev.to_kwh} -> {curr.from_kwh}")
        for t in tiers:
            if t.to_kwh is not None and t.to_kwh <= t.from_kwh:
                problems.append(f"energy tier {t.from_kwh}-{t.to_kwh} is empty or reversed")
        if tiers[-1].to_kwh is not None:
            problems.append("last energy tier has an upper limit")

        if any(t.rate_cents < 0 for t in tiers):
            problems.append("energy rate is negative")

    if plan.base_charge_dollars < 0:
        problems.append("base charge is negative")

    tdu_values = (plan.tdu_base_charge_dollars, plan.tdu_usage_charge_cents)
    if plan.tdu_values_source == TDUValuesSource.LISTED:
        if None in tdu_values:
            problems.append("TDU marked listed but values are missing")
        elif min(tdu_values) < 0:
            problems.append("TDU charge is negative")
    elif plan.tdu_values_source == TDUValuesSource.OMITTED:
        if tdu_values != (None, None):
            problems.append("TDU marked omitted but values are given")
    elif any(v for v in tdu_values):  # BUNDLED: null or 0 are both fine
        problems.append("TDU marked bundled but non-zero values are given")

    if plan.bill_credit is not None:
        thresholds = [t.from_kwh for t in plan.bill_credit.bill_credit_tiers]
        if not thresholds:
            problems.append("bill credit has no tiers")
        if len(thresholds) != len(set(thresholds)):
            problems.append("bill credit has duplicate thresholds")
        if any(t < 0 for t in thresholds):
            problems.append("bill credit threshold is negative")
        if any(t.cred_amt_dollars < 0 for t in plan.bill_credit.bill_credit_tiers):
            problems.append("bill credit amount is negative (it must be a positive amount)")

    if plan.min_usage_fee is not None:
        if plan.min_usage_fee.up_to_kwh <= 0:
            problems.append("minimum usage fee threshold is not above 0 kWh")
        if plan.min_usage_fee.fee_dollars < 0:
            problems.append("minimum usage fee is negative")

    if plan.processing_fee is not None:
        fee = plan.processing_fee
        if fee.value < 0:
            problems.append("processing fee is negative")
        if fee.type == ProcessingFeeType.PERCENT and fee.value > MAX_PERCENT_FEE:
            problems.append(f"percent processing fee of {fee.value:g}% is not plausible")

    for t in plan.term_wide_transaction:
        if t.months_passed < 0:
            problems.append("one-time amount lands before the contract starts")
        if t.label_spread_months is not None and t.label_spread_months < 1:
            problems.append("one-time amount is spread over less than 1 month")

    p = plan.printed_prices
    printed = (p.kwh_500, p.kwh_1000, p.kwh_2000)
    if None in printed:
        problems.append("printed prices missing; can't validate")
    elif min(printed) <= 0:
        problems.append("printed price is zero or negative")

    return problems


def _extract_and_check(
    client: anthropic.Anthropic, efl: DownloadedEfl, tally: TokenTally | None = None,
) -> ExtractedEfl | PlanFailure:
    try:
        extracted = extract_one(client, efl.pdf, tally)
    except Exception as e:
        log.warning("Extraction failed for %s / %s: %s", efl.plan.provider_name, efl.plan.plan_name, e)
        return PlanFailure(plan=efl.plan, step="extract", reasons=[f"{type(e).__name__}: {e}"])

    problems = check_structure(extracted)
    if problems:
        return PlanFailure(
            plan=efl.plan, step="extract", reasons=problems,
            raw_output=extracted.model_dump(mode="json"),
        )
    quote_problems = check_quotes(extracted, pdf_text(efl.pdf))
    return ExtractedEfl(plan=efl.plan, extracted=extracted, quote_problems=quote_problems)


def extract_all(
    efls: list[DownloadedEfl],
    client: anthropic.Anthropic | None = None,
    max_workers: int = MAX_WORKERS,
) -> tuple[list[ExtractedEfl], list[PlanFailure]]:
    """Extract every label. A failure for one plan never stops the others."""
    client = client or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

    tally = TokenTally()

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        results = list(pool.map(lambda efl: _extract_and_check(client, efl, tally), efls))

    extracted = [r for r in results if isinstance(r, ExtractedEfl)]
    failures = [r for r in results if isinstance(r, PlanFailure)]
    log.info("Extraction: %d succeeded, %d failed", len(extracted), len(failures))
    log.info("Extraction tokens: %d in, %d out, about $%.2f",
             tally.input_tokens, tally.output_tokens, tally.cost_dollars)
    return extracted, failures
