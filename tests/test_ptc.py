import pytest

from pipeline.ptc import parse_ptc_csv

HEADER = (
    '"[idKey]","[TduCompanyName]","[RepCompany]","[Product]","[kwh500]","[kwh1000]","[kwh2000]",'
    '"[PrePaid]","[TimeOfUse]","[RateType]","[Renewable]","[TermValue]","[FactsURL]","[Language]"\n'
)


def row(id_="1", tdu="ONCOR ELECTRIC DELIVERY COMPANY", product="Plan A", lang="English",
        rate_type="Fixed", prepaid="False", tou="False", term="12", rep="Some REP"):
    return (f'"{id_}","{tdu}","{rep}","{product}","0.1560","0.1450","0.1400",'
            f'"{prepaid}","{tou}","{rate_type}","22","{term}","https://x/efl.pdf","{lang}"\n')


EOF_ROW = '"END OF FILE","","","","","","","","","","","","",""\n'


def test_keeps_matching_plan_and_converts_prices_to_cents():
    plans = parse_ptc_csv(HEADER + row() + EOF_ROW)
    assert len(plans) == 1
    assert plans[0].export_prices.kwh_1000 == 14.5
    assert plans[0].term_months == 12


@pytest.mark.parametrize("override", [
    {"tdu": "AEP TEXAS CENTRAL"},
    {"lang": "Spanish"},
    {"rate_type": "Variable"},
    {"prepaid": "True"},
    {"tou": "True"},
])
def test_filters_out_non_matching(override):
    plans = parse_ptc_csv(HEADER + row() + row(id_="2", product="Plan B", **override) + EOF_ROW)
    assert [p.plan_name for p in plans] == ["Plan A"]


def test_green_mountain_is_left_out():
    # Its label links never answer, so none of its plans can be checked. The name is the export's own.
    plans = parse_ptc_csv(
        HEADER + row()
        + row(id_="2", product="Pollution Free e-Plus 12 Choice", rep="GREEN MOUNTAIN ENERGY COMPANY")
        + row(id_="3", product="Pollution Free e-Plus 24 Choice", rep="Green Mountain Energy Company ")
        + row(id_="4", product="Plan C", rep="GREEN ENERGY EXCHANGE") + EOF_ROW)
    assert [(p.provider_name, p.plan_name) for p in plans] == [("Some REP", "Plan A"), ("GREEN ENERGY EXCHANGE", "Plan C")]


def test_drops_duplicates():
    plans = parse_ptc_csv(HEADER + row() + row(id_="2") + EOF_ROW)
    assert len(plans) == 1


def test_zero_plans_stops_the_run():
    with pytest.raises(RuntimeError):
        parse_ptc_csv(HEADER + row(tdu="AEP TEXAS CENTRAL") + EOF_ROW)
