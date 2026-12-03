"""The Power to Choose export: which rows are kept, and how a row becomes a PtcRow."""

import csv
import io

from daily_job.ptc import ONCOR, read_export

COLUMNS = [
    "[idKey]", "[TduCompanyName]", "[RepCompany]", "[Product]", "[kwh500]", "[kwh1000]", "[kwh2000]",
    "[PrePaid]", "[TimeOfUse]", "[RateType]", "[Renewable]", "[TermValue]", "[CancelFee]",
    "[FactsURL]", "[EnrollURL]", "[Language]",
]  # fmt: skip

WANTED = {
    "[idKey]": "39673",
    "[TduCompanyName]": ONCOR,
    "[RepCompany]": "EXAMPLE ENERGY",
    "[Product]": "Simple 12",
    "[kwh500]": "0.1430",
    "[kwh1000]": "0.1385",
    "[kwh2000]": "0.1362",
    "[PrePaid]": "False",
    "[TimeOfUse]": "False",
    "[RateType]": "Fixed",
    "[Renewable]": "22",
    "[TermValue]": "12",
    "[CancelFee]": "20.00 per month remaining",
    "[FactsURL]": "https://example.com/efl.pdf",
    "[EnrollURL]": "https://example.com/enroll",
    "[Language]": "English",
}


def export_text(*rows: dict) -> str:
    """An export file with these rows, ending the way the real one does."""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, quoting=csv.QUOTE_ALL)
    writer.writeheader()
    writer.writerows(rows)
    return "\ufeff"[:0] + out.getvalue() + "END OF FILE\r\n"


def test_a_wanted_row_becomes_a_ptc_row_with_prices_in_cents():
    [row] = read_export(export_text(WANTED))
    assert row.ptc_id == "39673"
    assert row.utility == ONCOR
    assert row.provider == "EXAMPLE ENERGY"
    assert row.plan_name == "Simple 12"
    assert row.term_months == 12
    assert row.efl_url == "https://example.com/efl.pdf"
    assert row.enroll_url == "https://example.com/enroll"
    assert row.renewable_percent == 22
    assert row.cancellation_fee == "20.00 per month remaining"
    assert (row.ptc_prices.kwh_500, row.ptc_prices.kwh_1000, row.ptc_prices.kwh_2000) == (14.3, 13.85, 13.62)


def test_only_oncor_fixed_postpaid_not_time_of_use_english_rows_are_kept():
    unwanted = [
        WANTED | {"[idKey]": "1", "[TduCompanyName]": "CENTERPOINT ENERGY HOUSTON ELECTRIC LLC"},
        WANTED | {"[idKey]": "2", "[RateType]": "Variable"},
        WANTED | {"[idKey]": "3", "[PrePaid]": "True"},
        WANTED | {"[idKey]": "4", "[TimeOfUse]": "True"},
        WANTED | {"[idKey]": "5", "[Language]": "Spanish"},
    ]
    rows = read_export(export_text(*unwanted, WANTED))
    assert [row.ptc_id for row in rows] == ["39673"]


def test_green_mountain_is_left_out():
    green_mountain = WANTED | {"[idKey]": "7", "[RepCompany]": "GREEN MOUNTAIN ENERGY COMPANY"}
    rows = read_export(export_text(green_mountain, WANTED))
    assert [row.ptc_id for row in rows] == ["39673"]


def test_empty_optional_columns_become_none():
    [row] = read_export(export_text(WANTED | {"[EnrollURL]": "", "[Renewable]": "", "[CancelFee]": " "}))
    assert row.enroll_url is None
    assert row.renewable_percent is None
    assert row.cancellation_fee is None
