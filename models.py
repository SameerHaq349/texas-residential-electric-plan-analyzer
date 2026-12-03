from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field


class EnergyChargeTier(BaseModel):
    from_kwh: int
    to_kwh: int | None = None
    rate_cents: float
    source_quote: str | None = None


class BillCreditTier(BaseModel):
    from_kwh: int
    cred_amt_dollars: float
    source_quote: str | None = None


class BillCredit(BaseModel):
    additive: bool
    bill_credit_tiers: list[BillCreditTier]


class MinUsageFee(BaseModel):
    up_to_kwh: int
    fee_dollars: float
    source_quote: str | None = None


class ProcessingFeeType(str, Enum):
    PERCENT = "percent"
    FLAT_DOLLARS = "flat_dollars"


class ProcessingFee(BaseModel):
    type: ProcessingFeeType
    value: float
    source_quote: str | None = None


class AutoPayRule(BaseModel):
    autopay_enabled: bool
    bill_impact: float
    source_quote: str | None = None


class TermWideTransaction(BaseModel):
    amount_dollars: float
    months_passed: int
    claim_required: bool
    label_spread_months: int | None = None
    source_quote: str | None = None


class TDUValuesSource(str, Enum):
    LISTED = "listed"
    BUNDLED = "bundled"
    OMITTED = "omitted"


class ValidationValues(BaseModel):
    """Average price per kWh in cents at 500 / 1,000 / 2,000 kWh."""
    kwh_500: float | None = None
    kwh_1000: float | None = None
    kwh_2000: float | None = None


class Validated(str, Enum):
    PASSED = "passed"
    PASS_FLAGGED = "pass_flagged"
    FAIL = "fail"


class Validation(BaseModel):
    validated: Validated
    export_values: ValidationValues
    extracted_values: ValidationValues
    calculated_values: ValidationValues
    reasons: list[str] = Field(default_factory=list)


class ExtractedPlan(BaseModel):
    """Everything the LLM reads off the label, and nothing else. This is the schema it's given."""
    base_charge_dollars: float
    tdu_values_source: TDUValuesSource
    tdu_base_charge_dollars: float | None = None   # only when LISTED
    tdu_usage_charge_cents: float | None = None    # only when LISTED
    energy_charge_tiers: list[EnergyChargeTier]
    bill_credit: BillCredit | None = None
    min_usage_fee: MinUsageFee | None = None
    processing_fee: ProcessingFee | None = None
    autopay_rules: list[AutoPayRule] = Field(default_factory=list)
    term_wide_transaction: list[TermWideTransaction] = Field(default_factory=list)
    printed_prices: ValidationValues
    issue_date: date | None = None
    cancellation_fee: str | None = None


class Plan(BaseModel):
    """A plan as stored: Power to Choose fields + what the LLM extracted + what the pipeline resolved."""
    provider_name: str
    plan_name: str
    utility: str
    efl_url: str
    term_months: int
    renewable_percentage: float | None
    extracted: ExtractedPlan
    tdu_base_charge_dollars: float   # resolved in step 4, always filled
    tdu_usage_charge_cents: float
    validation: Validation
    extracted_at: datetime
