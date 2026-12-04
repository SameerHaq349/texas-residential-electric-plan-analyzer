"""The pydantic models. Approved by the owner on 2026-12-02; ask before changing them.
(The three flag fields at the end of `LabelExtraction` were added on the owner's say, 2026-12-03.
The same day the owner set the rule for a claimed credit's bill number: claimed as soon as it can be,
and approved `card_required` and `first_bill_without_autopay` on `AutopayCredit` for the Octopus labels.
On 2026-12-04 the owner approved `paperless_required` on `AutopayCredit`, for the Energy Texas and
Rhythm labels, and `on_paperless` on `Shopper`. The same day the owner asked for `kept_in_plans` on
`PlanForReview`, and approved the Step 7 models: `BillingPeriod`, `Bill`, `PlanResult` and
`CalculationResponse`.)

Three models, as the spec asks:

1. `LabelExtraction`: what is read off one label (EFL). This is what the daily job asks Claude to
   fill in, and the only model Claude sees.
2. `Plan`: one stored plan. The Power to Choose row + the `LabelExtraction` + the price check.
   It goes into Postgres and comes back out as the same model. A plan that fails along the way is
   stored as a `PlanForReview` instead.
3. `PlanResult`: a plan with the costs calculated for one shopper. This is what the API sends the UI,
   inside a `CalculationResponse`.

Standard rules for every value (the field descriptions repeat them, because the descriptions are
what Claude is shown):

- Rates are cents per kWh. A label that prints "$0.0879 per kWh" is stored as 8.79.
- Fixed amounts are dollars, always positive. The field name says whether it is a fee or a credit.
- A usage threshold is a whole kWh number checked with "usage >= threshold".
  "greater than 999", "exceeds 999", ">= 1000" and "1000 or more" are all 1000.
  "greater than 1000" is 1001.
  A fee "when usage is less than 400" is stored as waived at 400.
- A line that prints $0.00 or N/A is not a rule: leave it out.
- Bill numbers start at 1 (the first bill of the term).
- Every rule beyond the basic charges carries `label_wording`: the label's own words for it, copied
  exactly. It is shown to people (review, disclaimers) and never used in a calculation.
- A label the model cannot fully hold is flagged, not forced to fit: `flagged`, `flag_reason` and
  `unhandled_rules`. A flagged label goes to the review table and is never priced. Together with
  `label_wording`, these are the only free text Claude writes.
"""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Small pieces
# ---------------------------------------------------------------------------


class AveragePrices(BaseModel):
    """Average price in cents per kWh at the three usage levels every label prints."""

    kwh_500: float
    kwh_1000: float
    kwh_2000: float


class DeliveryCharges(BaseModel):
    """The utility's delivery charges: a fixed amount per bill plus a rate per kWh."""

    fixed_dollars: float
    per_kwh_cents: float


class DeliveryTreatment(StrEnum):
    """How a label deals with the utility's delivery charges."""

    PRINTED = "printed"  # the label prints the fixed amount and the per-kWh rate
    PASSED_THROUGH_NOT_PRINTED = "passed_through_not_printed"  # passed through, but no numbers on the label
    INCLUDED_IN_PLAN_CHARGES = "included_in_plan_charges"  # already inside the plan's own charges


class EnergyTier(BaseModel):
    from_kwh: int = Field(description="The rate applies to kWh above this number. The first tier starts at 0.")
    to_kwh: int | None = Field(description="The rate applies up to this number of kWh. null on the last tier.")
    rate_cents: float = Field(description="Cents per kWh. Convert a rate printed in dollars ($0.0879 is 8.79).")


class UsageCredit(BaseModel):
    min_kwh: int = Field(
        description="The credit applies on a bill when usage >= this. '> 999' and '>= 1000' are 1000; '> 1000' is 1001."
    )
    amount_dollars: float = Field(description="Dollars taken off the bill, as a positive number.")
    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")


class MinimumUsageFee(BaseModel):
    waived_at_kwh: int = Field(
        description="The fee is NOT charged when usage >= this. 'less than 400 kWh' is 400; '999 or less' is 1000."
    )
    amount_dollars: float = Field(description="Dollars added to the bill, as a positive number.")
    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")


class OneTimeFee(BaseModel):
    amount_dollars: float = Field(description="The whole fee in dollars, as a positive number.")
    bill_number: int = Field(description="The bill it is charged on. 1 for a fee at enrollment.")
    label_spread_months: int | None = Field(
        description="If the label says a fraction of the fee is in its average prices (1/12), the number of months "
        "(12). null if the label does not include the fee in its average prices."
    )
    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")


class OneTimeCredit(BaseModel):
    amount_dollars: float = Field(description="The whole credit in dollars, as a positive number.")
    bill_number: int = Field(
        description="The bill it lands on. 'After 6 months' is bill 7. For a credit that must be claimed: the "
        "earliest bill it can land on, as if the customer claims it as soon as the label allows."
    )
    must_be_claimed: bool = Field(description="True when the customer has to ask for it (call, email or send a form).")
    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")


class AutopayCredit(BaseModel):
    amount_dollars: float = Field(description="Dollars taken off each bill while on autopay, as a positive number.")
    card_required: bool = Field(
        description="True when the label says the credit is kept only while a credit or debit card is registered "
        "for autopay (a bank account does not count). False when the label does not say so."
    )
    first_bill_without_autopay: bool = Field(
        description="True when the label says every new account gets the credit on its first bill, on autopay or "
        "not. False when the label does not say so."
    )
    paperless_required: bool = Field(
        description="True when the label says the credit is given only while the customer is also on paperless "
        "billing or paperless communications. False when the label does not say so."
    )
    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")


class NoAutopayFee(BaseModel):
    amount_dollars: float = Field(description="Dollars added to each bill while NOT on autopay, as a positive number.")
    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")


class CardFee(BaseModel):
    percent: float = Field(description="Fee for paying by card, as a percent of the bill: 2 for 2%.")
    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")


# ---------------------------------------------------------------------------
# 1. What is read off one label
# ---------------------------------------------------------------------------


class LabelExtraction(BaseModel):
    """Everything read from one Electricity Facts Label. Residential values only."""

    term_months: int = Field(description="Contract term in months, as printed on the label.")
    printed_prices: AveragePrices = Field(description="The label's average price per kWh, in cents, at 500/1000/2000.")

    base_charge_dollars: float = Field(description="The provider's fixed charge per bill. 0 if the label has none.")
    energy_tiers: list[EnergyTier] = Field(description="The energy charge. One tier for a single rate.")

    delivery_treatment: DeliveryTreatment
    delivery_fixed_dollars: float | None = Field(description="Only when delivery_treatment is 'printed'; else null.")
    delivery_per_kwh_cents: float | None = Field(description="Only when delivery_treatment is 'printed'; else null.")

    usage_credits: list[UsageCredit] = Field(description="Credits for reaching a usage level. Empty if none.")
    minimum_usage_fee: MinimumUsageFee | None = Field(description="null if none, or if the fee printed is $0.")

    autopay_credit: AutopayCredit | None = Field(description="Credit per bill for being on autopay. null if none.")
    no_autopay_fee: NoAutopayFee | None = Field(description="Fee per bill for NOT being on autopay. null if none.")

    one_time_fees: list[OneTimeFee] = Field(description="Fees charged once in the term. Empty if none.")
    one_time_credits: list[OneTimeCredit] = Field(description="Credits given once in the term. Empty if none.")

    card_fee: CardFee | None = Field(description="Fee for paying by card. null if none.")

    requires_autopay: bool = Field(description="True when the label says the plan requires autopay.")
    requires_paperless: bool = Field(description="True when the label says the plan requires paperless billing.")

    flagged: bool = Field(description="True when a person should review this label before its values are used.")
    flag_reason: str | None = Field(description="Why it is flagged, in one or two plain sentences. null if not flagged.")
    unhandled_rules: list[str] = Field(
        description="Sentences copied exactly from the label for rules that change the bill and fit no field. Empty if none."
    )


# ---------------------------------------------------------------------------
# 2. One stored plan
# ---------------------------------------------------------------------------


class PriceCheck(BaseModel):
    """The validation: prices calculated from the extraction, next to the prices printed on the label."""

    printed: AveragePrices
    calculated: AveragePrices
    passed: bool


class PtcRow(BaseModel):
    """One row of the Power to Choose export, after filtering. Column names are in brackets."""

    ptc_id: str  # [idKey]
    utility: str  # [TduCompanyName]
    provider: str  # [RepCompany]
    plan_name: str  # [Product]
    term_months: int  # [TermValue]
    efl_url: str  # [FactsURL]
    enroll_url: str | None  # [EnrollURL]
    renewable_percent: float | None  # [Renewable]
    cancellation_fee: str | None  # [CancelFee], kept as text: "150.00" or "20.00 per month remaining"
    ptc_prices: AveragePrices  # [kwh500] [kwh1000] [kwh2000], converted from dollars to cents


class Plan(PtcRow):
    """One plan as stored in the `plans` table: the export row, what the label says, and the check."""

    label: LabelExtraction
    price_check: PriceCheck
    extracted_at: datetime


class ReviewStage(StrEnum):
    """Where in the daily job a plan stopped."""

    DOWNLOAD = "download"  # the label could not be downloaded
    EXTRACTION = "extraction"  # Claude's answer could not be read into LabelExtraction
    VALIDATION = "validation"  # the label is flagged, its values are inconsistent, or a price check failed


class PlanForReview(PtcRow):
    """A plan the daily job could not store, kept in `plans_for_review` for a person to look at.

    One exception: when a label cannot be downloaded and the plan's earlier reading is kept, the plan
    is in `plans` and also here, with `kept_in_plans` true, so a person can see the download failed.
    """

    stage: ReviewStage
    reasons: list[str]
    kept_in_plans: bool  # True: the plan is also in `plans`, from an earlier day's reading of its label
    label: LabelExtraction | None  # what was extracted, when it got that far
    price_check: PriceCheck | None


# ---------------------------------------------------------------------------
# 3. A plan priced for one shopper (sent to the UI)
# ---------------------------------------------------------------------------


class Shopper(BaseModel):
    """What is assumed about the shopper. Each one that changes a plan's numbers gets a disclaimer."""

    on_autopay: bool = True
    claims_credits: bool = True
    pays_by_card: bool = True
    on_paperless: bool = True


class BillingPeriod(BaseModel):
    """One row of the shopper's Smart Meter Texas report: a billing period and the kWh used in it."""

    start: date
    end: date  # the meter is read on this day, and the next period starts on it
    usage_kwh: float


class Bill(BaseModel):
    """One bill of a plan's term, priced on one of the shopper's billing periods."""

    bill_number: int  # 1 is the first bill of the term
    period_start: date  # the shopper's billing period, moved forward to when this bill would fall
    period_end: date
    usage_kwh: float
    cost_dollars: float


class PlanResult(BaseModel):
    # Plan details, copied from Plan
    ptc_id: str
    provider: str
    plan_name: str
    term_months: int
    efl_url: str
    enroll_url: str | None
    renewable_percent: float | None
    cancellation_fee: str | None
    printed_prices: AveragePrices
    requires_autopay: bool
    requires_paperless: bool
    label_read_on: date  # the Texas date the plan's label was read

    # Calculated for this shopper. Dollar amounts are rounded to cents.
    total_cost_dollars: float  # the sum of the bills
    average_monthly_cost_dollars: float  # total cost / number of bills
    average_price_cents: float | None  # total cost / total kWh over the term; null if no kWh was used
    bills: list[Bill]
    disclaimers: list[str]


class CalculationResponse(BaseModel):
    """What the API sends back for one shopper."""

    utility: str
    delivery_charges: DeliveryCharges  # the utility's current charges, used on every bill
    start_date: date
    usage: list[BillingPeriod]  # the shopper's 12 billing periods, as read from their file
    plans: list[PlanResult]
