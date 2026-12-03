from datetime import date, datetime, timezone

import pytest

from calculation import total_cost
from models import (
    AutoPayRule, BillCredit, BillCreditTier, EnergyChargeTier, ExtractedPlan, MinUsageFee, Plan,
    ProcessingFee, ProcessingFeeType, TDUValuesSource, TermWideTransaction, Validated, Validation,
    ValidationValues,
)
from ranking import current_tdu, describe_rules, price, rank
from usage import BillingPeriod

ONCOR = (4.06, 6.8673)


def stored(name: str, rate_cents: float = 10.0, term: int = 12, tdu=ONCOR,
           source: TDUValuesSource = TDUValuesSource.LISTED, status: Validated = Validated.PASSED,
           reasons: list[str] | None = None, **rules) -> Plan:
    listed = source == TDUValuesSource.LISTED
    v = ValidationValues()
    return Plan(
        provider_name="REP", plan_name=name, utility="ONCOR ELECTRIC DELIVERY COMPANY", efl_url="https://x/efl.pdf",
        term_months=term, renewable_percentage=None,
        extracted=ExtractedPlan(
            base_charge_dollars=0.0, tdu_values_source=source,
            tdu_base_charge_dollars=tdu[0] if listed else None, tdu_usage_charge_cents=tdu[1] if listed else None,
            energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=rate_cents)], printed_prices=v, **rules,
        ),
        tdu_base_charge_dollars=tdu[0], tdu_usage_charge_cents=tdu[1],
        validation=Validation(validated=status, export_values=v, extracted_values=v, calculated_values=v,
                              reasons=reasons or []),
        extracted_at=datetime.now(timezone.utc),
    )


def periods(*kwh: float) -> list[BillingPeriod]:
    return [BillingPeriod(start=date(2026, 1 + i % 12, 1), end=date(2026, 1 + i % 12, 28), kwh=k)
            for i, k in enumerate(kwh)]


def names(items) -> list[str]:
    return [r.plan.plan_name for r in items]


def test_bill_credit_plan_wins_or_loses_on_the_customers_own_usage():
    # The point of the project. At 1,000 kWh the credit plan looks far cheaper: 16¢ energy less
    # $125 is 3.5¢ a kWh against the flat plan's 12¢.
    flat = stored("flat 12¢", rate_cents=12.0)
    credit = stored("16¢ with $125 credit at 1,000", rate_cents=16.0, bill_credit=BillCredit(
        additive=True, bill_credit_tiers=[BillCreditTier(from_kwh=1000, cred_amt_dollars=125.0)]))

    always_over = rank([flat, credit], periods(1000, 1100, 1200))
    just_under = rank([flat, credit], periods(999, 950, 900))

    assert names(always_over.ranked) == ["16¢ with $125 credit at 1,000", "flat 12¢"]
    assert names(just_under.ranked) == ["flat 12¢", "16¢ with $125 credit at 1,000"]
    # 999 kWh: (16 - 12)¢ x 2,849 kWh dearer, with no credit on any bill
    assert just_under.ranked[1].total_cost - just_under.ranked[0].total_cost == pytest.approx(0.04 * 2849)


def test_total_is_the_sum_of_the_bills_and_matches_total_cost():
    plan = stored("p", term_wide_transaction=[
        TermWideTransaction(amount_dollars=49.99, months_passed=0, claim_required=False, label_spread_months=12)])
    usage = [800.0, 1200.0, 1000.0]
    r = price(plan, periods(*usage))
    assert [b.period.kwh for b in r.bills] == usage
    assert r.total_cost == pytest.approx(sum(b.cost for b in r.bills))
    assert r.total_cost == pytest.approx(total_cost(plan, usage, customer_autopay=True))
    assert r.bills[0].cost - 49.99 == pytest.approx(4.06 + 6.8673 * 8 + 80)
    assert r.cost_per_month == pytest.approx(r.total_cost / 3)
    assert r.cents_per_kwh == pytest.approx(r.total_cost / 3000 * 100)


def test_shorter_plans_are_sorted_by_cost_per_kwh_not_per_month():
    # Winter bills are small and summer bills large. The 2-month plan ends before summer, so it costs
    # less per month even though its rate is higher. Per kWh, the 4-month plan is the cheaper one.
    plans = [stored("2 month, dearer rate", rate_cents=12.0, term=2), stored("4 month, cheaper rate", rate_cents=9.0, term=4)]
    result = rank(plans, periods(500, 500, 3000, 3000, 500, 500))
    assert result.shorter[0].cost_per_month > result.shorter[1].cost_per_month
    assert names(result.shorter) == ["4 month, cheaper rate", "2 month, dearer rate"]


def test_plans_shorter_than_the_timeframe_are_listed_separately_over_their_own_term():
    result = rank([stored("12 month", term=12), stored("3 month", term=3), stored("6 month", term=6)],
                  periods(*[1000] * 6))
    assert names(result.ranked) == ["12 month", "6 month"]
    assert names(result.shorter) == ["3 month"]
    assert len(result.shorter[0].bills) == 3


def test_autopay_is_assumed_on():
    # Octopus-style $5 credit when on; Direct Energy-style $5 fee when off.
    credit_on = stored("credit when on", autopay_rules=[AutoPayRule(autopay_enabled=True, bill_impact=-5.0)])
    fee_off = stored("fee when off", autopay_rules=[AutoPayRule(autopay_enabled=False, bill_impact=5.0)])
    result = rank([fee_off, credit_on], periods(1000))
    one_bill = 4.06 + 68.673 + 100
    costs = {r.plan.plan_name: r.total_cost for r in result.ranked}
    assert costs["credit when on"] == pytest.approx(one_bill - 5.0)   # the credit applies
    assert costs["fee when off"] == pytest.approx(one_bill)           # the fee doesn't


# Delivery charges: each plan is billed at what its own label prints

OCTOPUS = (4.06, 6.97)       # every Octopus label, December 2026
OLD_LABEL = (4.06, 6.0295)   # GoodEnergy 24, whose label still prints an earlier Oncor rate


def test_current_tdu_is_the_pair_most_labels_print():
    plans = [stored(f"p{i}") for i in range(9)] + [stored("old label", tdu=OLD_LABEL)]
    assert current_tdu(plans) == ONCOR


def test_current_tdu_only_counts_labels_that_print_delivery_charges():
    # Bundled plans carry 0 and 0; they must not dilute the share of labels that agree.
    plans = [stored(f"p{i}") for i in range(5)] + [
        stored(f"b{i}", source=TDUValuesSource.BUNDLED, tdu=(0.0, 0.0)) for i in range(5)]
    assert current_tdu(plans) == ONCOR


def test_no_current_tdu_without_enough_labels():
    assert current_tdu([stored("a"), stored("b")]) is None


def test_a_plan_is_billed_at_the_delivery_charges_its_own_label_prints():
    # Same 10¢ energy rate. Octopus prints 6.97¢ per kWh where most labels print 6.8673¢, so each
    # 1,000 kWh bill is 1,000 x 0.1027¢ = $1.027 more, and the plan ranks last.
    common = [stored(f"p{i}") for i in range(9)]
    result = rank(common + [stored("octopus", tdu=OCTOPUS)], periods(1000, 1000))
    costs = {r.plan.plan_name: r.total_cost for r in result.ranked}
    assert result.tdu_reference == ONCOR
    assert costs["p0"] == pytest.approx(2 * (4.06 + 68.673 + 100))
    assert costs["octopus"] == pytest.approx(2 * (4.06 + 69.70 + 100))
    assert costs["octopus"] - costs["p0"] == pytest.approx(2 * 1.027)
    assert names(result.ranked)[-1] == "octopus"


def test_a_label_with_different_delivery_charges_is_billed_as_printed_and_says_so():
    # The old rate makes the plan $8.378 cheaper per 1,000 kWh bill than the customer will probably
    # pay, since delivery is passed through. The label is still the authority; the warning says so.
    common = [stored(f"p{i}") for i in range(9)]
    result = rank(common + [stored("old label", tdu=OLD_LABEL)], periods(1000))
    by_name = {r.plan.plan_name: r for r in result.ranked}
    assert names(result.ranked)[0] == "old label"
    assert by_name["old label"].total_cost == pytest.approx(4.06 + 60.295 + 100)
    assert by_name["old label"].warnings == [
        "Its label prints delivery charges of $4.06 per bill + 6.0295¢ per kWh; most labels print "
        "$4.06 + 6.8673¢. The total uses the label's numbers."]
    assert by_name["p0"].warnings == []


def test_a_shorter_plan_gets_the_same_delivery_warning_with_both_of_its_labels_numbers():
    # A 3-month plan in a 6-month comparison is listed separately; the warning must follow it there.
    # This label differs in the monthly charge as well as the per-kWh charge.
    common = [stored(f"p{i}") for i in range(9)]
    result = rank(common + [stored("short", term=3, tdu=(3.42, 5.6032))], periods(*[1000] * 6))
    assert names(result.shorter) == ["short"]
    assert result.shorter[0].total_cost == pytest.approx(3 * (3.42 + 56.032 + 100))
    assert result.shorter[0].warnings == [
        "Its label prints delivery charges of $3.42 per bill + 5.6032¢ per kWh; most labels print "
        "$4.06 + 6.8673¢. The total uses the label's numbers."]


def test_bundled_delivery_is_zero_and_needs_no_warning():
    # Texans Choice-style: delivery is inside the plan's own charges.
    common = [stored(f"p{i}") for i in range(9)]
    bundled = stored("bundled", source=TDUValuesSource.BUNDLED, tdu=(0.0, 0.0))
    result = rank(common + [bundled], periods(1000))
    by_name = {r.plan.plan_name: r for r in result.ranked}
    assert by_name["bundled"].total_cost == pytest.approx(100.0)
    assert by_name["bundled"].warnings == []


def test_a_label_that_prints_no_delivery_numbers_is_billed_at_the_value_stored_for_it():
    # The daily job stores today's common pair for these plans (pipeline/tdu.py).
    common = [stored(f"p{i}") for i in range(9)]
    result = rank(common + [stored("omitted", source=TDUValuesSource.OMITTED)], periods(1000))
    by_name = {r.plan.plan_name: r for r in result.ranked}
    assert by_name["omitted"].total_cost == pytest.approx(4.06 + 68.673 + 100)
    assert by_name["omitted"].warnings == []


def test_no_delivery_warning_when_too_few_labels_agree_on_a_rate():
    result = rank([stored("a"), stored("b", tdu=OCTOPUS)], periods(1000))
    assert result.tdu_reference is None
    assert [r.warnings for r in result.ranked] == [[], []]


# Warnings

def test_flagged_plan_carries_its_reasons():
    flagged = stored("f", status=Validated.PASS_FLAGGED, reasons=["export prices differ from the label"])
    assert price(flagged, periods(1000)).warnings == [
        "Check the label before choosing: export prices differ from the label"]


def test_claim_required_credits_inside_the_timeframe_are_called_out():
    # SmartEnergy: $100 at the start and $100 after month 6, both to be claimed.
    plan = stored("s", term_wide_transaction=[
        TermWideTransaction(amount_dollars=-100, months_passed=0, claim_required=True),
        TermWideTransaction(amount_dollars=-100, months_passed=6, claim_required=True),
    ])
    six = price(plan, periods(*[1000] * 6))
    twelve = price(plan, periods(*[1000] * 12))
    assert six.warnings == ["The total includes $100.00 in credits you have to claim yourself."]
    assert twelve.warnings == ["The total includes $200.00 in credits you have to claim yourself."]
    assert six.total_cost == pytest.approx(6 * (4.06 + 68.673 + 100) - 100)


def test_a_credit_that_is_applied_automatically_needs_no_warning():
    plan = stored("auto", term_wide_transaction=[
        TermWideTransaction(amount_dollars=-50, months_passed=0, claim_required=False)])
    assert price(plan, periods(1000)).warnings == []


def test_plain_plan_has_no_warnings():
    assert price(stored("p"), periods(1000)).warnings == []


def test_describe_rules_puts_every_rule_in_words():
    plan = stored(
        "everything", rate_cents=15.5,
        bill_credit=BillCredit(additive=True, bill_credit_tiers=[
            BillCreditTier(from_kwh=1000, cred_amt_dollars=125.0, source_quote="$125 at 1,000 kWh")]),
        min_usage_fee=MinUsageFee(up_to_kwh=400, fee_dollars=4.99),
        autopay_rules=[AutoPayRule(autopay_enabled=True, bill_impact=-5.0)],
        term_wide_transaction=[TermWideTransaction(amount_dollars=-100, months_passed=6, claim_required=True)],
        processing_fee=ProcessingFee(type=ProcessingFeeType.PERCENT, value=2.0),
    )
    assert describe_rules(plan) == [
        ("Energy charge: 15.5¢ per kWh", None),
        ("Oncor delivery, passed through: $4.06 per bill + 6.8673¢ per kWh", None),
        ("Bill credit: $125.00 off a bill with usage of at least 1,000 kWh", "$125 at 1,000 kWh"),
        ("Minimum usage fee: $4.99 on a bill with usage below 400 kWh", None),
        ("Autopay: $5.00 credit per bill when autopay is on", None),
        ("One-time credit: $100.00 on bill 7, only if you claim it", None),
        ("Payment processing fee: 2% of each bill", None),
    ]
