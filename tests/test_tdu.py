from models import EnergyChargeTier, ExtractedPlan, ValidationValues, TDUValuesSource
from pipeline.extract import ExtractedEfl
from pipeline.ptc import PtcPlan
from pipeline.tdu import consensus_tdu, resolve_tdu

ONCOR = (4.06, 6.8673)


def efl(name: str, source: TDUValuesSource, base=None, usage=None) -> ExtractedEfl:
    return ExtractedEfl(
        plan=PtcPlan(provider_name="REP", plan_name=name, utility="ONCOR ELECTRIC DELIVERY COMPANY",
                     term_months=12, renewable_percentage=None, efl_url=name,
                     export_prices=ValidationValues()),
        extracted=ExtractedPlan(
            base_charge_dollars=0.0, tdu_values_source=source,
            tdu_base_charge_dollars=base, tdu_usage_charge_cents=usage,
            energy_charge_tiers=[EnergyChargeTier(from_kwh=0, rate_cents=15.0)],
            printed_prices=ValidationValues(),
        ),
    )


def listed(n: int, pair=ONCOR, prefix="L"):
    return [efl(f"{prefix}{i}", TDUValuesSource.LISTED, *pair) for i in range(n)]


# consensus_tdu

def test_consensus_when_most_agree():
    assert consensus_tdu([ONCOR] * 9 + [(4.0, 6.0)]) == ONCOR


def test_no_consensus_below_share():
    assert consensus_tdu([ONCOR] * 7 + [(4.0, 6.0)] * 3) is None


def test_no_consensus_with_too_few_labels():
    assert consensus_tdu([ONCOR] * 4) is None


def test_no_consensus_with_no_labels():
    assert consensus_tdu([]) is None


# resolve_tdu

def test_each_source_resolves():
    efls = listed(5) + [efl("B", TDUValuesSource.BUNDLED), efl("O", TDUValuesSource.OMITTED)]
    resolved, failures, reference = resolve_tdu(efls)
    by_name = {r.plan.plan_name: (r.tdu_base_charge_dollars, r.tdu_usage_charge_cents) for r in resolved}
    assert reference == ONCOR
    assert failures == []
    assert by_name["B"] == (0.0, 0.0)
    assert by_name["O"] == ONCOR


def test_listed_plan_keeps_its_own_values_even_if_different():
    efls = listed(9) + listed(1, pair=(4.0, 6.0), prefix="odd")
    resolved, _, _ = resolve_tdu(efls)
    odd = next(r for r in resolved if r.plan.plan_name == "odd0")
    assert (odd.tdu_base_charge_dollars, odd.tdu_usage_charge_cents) == (4.0, 6.0)


def test_omitted_fails_without_reference():
    efls = listed(2) + [efl("O", TDUValuesSource.OMITTED), efl("B", TDUValuesSource.BUNDLED)]
    resolved, failures, reference = resolve_tdu(efls)
    assert reference is None
    assert [f.plan.plan_name for f in failures] == ["O"]
    assert failures[0].step == "tdu"
    assert {r.plan.plan_name for r in resolved} == {"L0", "L1", "B"}


def test_quote_problems_are_carried_to_validation():
    efls = listed(5)
    efls[0] = efls[0].model_copy(update={"quote_problems": ["2% fee: quote not found"]})
    resolved, _, _ = resolve_tdu(efls)
    assert [r.quote_problems for r in resolved] == [["2% fee: quote not found"], [], [], [], []]
