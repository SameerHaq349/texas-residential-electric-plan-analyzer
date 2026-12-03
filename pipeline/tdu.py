"""Step 4 of the daily job: fill in every plan's TDU (delivery) charges.

Runs after all extractions. Today's Oncor reference values come from the labels themselves:
the pair most plans print. No LLM involved.
"""

import logging
from collections import Counter

from pydantic import BaseModel

from models import ExtractedPlan, TDUValuesSource
from pipeline.extract import ExtractedEfl
from pipeline.failures import PlanFailure
from pipeline.ptc import PtcPlan

log = logging.getLogger(__name__)

MIN_SHARE = 0.8   # the top pair must appear on at least 80% of listed labels
MIN_LISTED = 5    # and on at least this many labels, so a tiny sample can't set the reference

TduPair = tuple[float, float]  # (base charge in dollars per month, usage charge in cents per kWh)


class ResolvedPlan(BaseModel):
    plan: PtcPlan
    extracted: ExtractedPlan
    tdu_base_charge_dollars: float
    tdu_usage_charge_cents: float
    quote_problems: list[str] = []  # carried from extraction to validation


def _pair(extracted: ExtractedPlan) -> TduPair:
    # Round so 6.8673 and 6.86730000001 count as the same value.
    return (round(extracted.tdu_base_charge_dollars, 4), round(extracted.tdu_usage_charge_cents, 4))


def consensus_tdu(pairs: list[TduPair]) -> TduPair | None:
    """The most common pair, if enough labels agree on it. Otherwise None."""
    if not pairs:
        return None
    pair, count = Counter(pairs).most_common(1)[0]
    if count < MIN_LISTED or count / len(pairs) < MIN_SHARE:
        return None
    return pair


def resolve_tdu(
    efls: list[ExtractedEfl],
) -> tuple[list[ResolvedPlan], list[PlanFailure], TduPair | None]:
    """Returns the resolved plans, the failures, and the reference used (for the run report).

    listed  -> the label's own values
    bundled -> 0 and 0
    omitted -> today's reference. If there's no reference today, the plan fails rather than
               using an old value.
    """
    listed = [_pair(e.extracted) for e in efls if e.extracted.tdu_values_source == TDUValuesSource.LISTED]
    reference = consensus_tdu(listed)
    if reference is None:
        log.warning("No TDU consensus today (%d listed labels); omitted plans will fail", len(listed))
    else:
        log.info("TDU reference: $%.2f/month + %.4f¢/kWh, from %d listed labels", *reference, len(listed))

    resolved: list[ResolvedPlan] = []
    failures: list[PlanFailure] = []

    for e in efls:
        source = e.extracted.tdu_values_source
        if source == TDUValuesSource.LISTED:
            base, usage = _pair(e.extracted)
            if reference is not None and (base, usage) != reference:
                # Keep the label's values; step 5 will catch it if they were misread.
                log.warning("%s / %s lists TDU %s, reference is %s",
                            e.plan.provider_name, e.plan.plan_name, (base, usage), reference)
        elif source == TDUValuesSource.BUNDLED:
            base, usage = 0.0, 0.0
        else:  # OMITTED
            if reference is None:
                failures.append(PlanFailure(
                    plan=e.plan, step="tdu", reasons=["TDU omitted on label and no reference today"],
                    raw_output=e.extracted.model_dump(mode="json"),
                ))
                continue
            base, usage = reference

        resolved.append(ResolvedPlan(
            plan=e.plan, extracted=e.extracted,
            tdu_base_charge_dollars=base, tdu_usage_charge_cents=usage,
            quote_problems=e.quote_problems,
        ))

    return resolved, failures, reference
