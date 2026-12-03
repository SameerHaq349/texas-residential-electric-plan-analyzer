"""A plan that dropped out of the daily job at some step. Becomes a row in extraction_failures."""

from typing import Any

from pydantic import BaseModel

from pipeline.ptc import PtcPlan


class PlanFailure(BaseModel):
    plan: PtcPlan
    step: str  # "download", "extract", "validate"
    reasons: list[str]
    raw_output: dict[str, Any] | None = None  # the LLM's output, when there was one
