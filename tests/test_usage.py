import io
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from usage import BillingPeriod, UsageError, parse_smt_csv, parse_smt_file, periods_for_timeframe

# Made-up usage in the documented shape of the Smart Meter Texas monthly billing export:
# Start date, End date, Actual kWh, plus demand columns that are ignored.
HEADER = "ESIID,Start date,End date,Actual kWh,Metered KW,Billed KW\n"
YEAR = [  # (start, end, kWh): 12 billing periods, meter read to meter read
    ("12/18/2025", "01/19/2026", 1210), ("01/20/2026", "02/17/2026", 1105), ("02/18/2026", "03/18/2026", 820),
    ("03/19/2026", "04/17/2026", 640), ("04/18/2026", "05/18/2026", 780), ("05/19/2026", "06/17/2026", 1320),
    ("06/18/2026", "07/17/2026", 1890), ("07/18/2026", "08/18/2026", 2040), ("08/19/2026", "09/17/2026", 1710),
    ("09/18/2026", "10/16/2026", 990), ("10/17/2026", "11/17/2026", 610), ("11/18/2026", "12/17/2026", 380),
]


def smt(rows=YEAR, header=HEADER) -> str:
    return header + "".join(f"1044372000000000,{s},{e},{k},4.2,0\n" for s, e, k in rows)


def test_reads_the_three_columns_and_ignores_the_rest():
    periods = parse_smt_csv(smt())
    assert len(periods) == 12
    assert periods[0] == BillingPeriod(start=date(2025, 12, 18), end=date(2026, 1, 19), kwh=1210)
    assert periods[-1].kwh == 380


def test_header_match_ignores_case_spacing_and_a_byte_order_mark():
    text = "﻿" + smt(header='"ESIID","START DATE","END DATE","ACTUAL KWH","METERED KW","BILLED KW"\n')
    assert len(parse_smt_csv(text)) == 12


def test_sorts_newest_first_files_and_keeps_the_latest_twelve():
    older = [("11/18/2025", "12/17/2025", 999)]
    periods = parse_smt_csv(smt(list(reversed(older + YEAR))))
    assert [p.start for p in periods] == sorted(p.start for p in periods)
    assert periods[0].start == date(2025, 12, 18)  # the 13th, oldest period is dropped


def test_reads_thousands_separators_and_iso_dates():
    rows = [("2025-12-18", "2026-01-19", '"1,210"')] + YEAR[1:]
    assert parse_smt_csv(smt(rows))[0].kwh == 1210


@pytest.mark.parametrize("text, message", [
    ("", "empty"),
    ("Date,Usage\n01/01/2026,5\n", "needs the columns Start date, End date and Actual kWh; the file has: Date, Usage"),
    (smt(YEAR[:11]), "has 11 billing periods; 12 are needed"),
    (smt([("13/45/2026", "01/19/2026", 5)] + YEAR[1:]), "Row 2: can't read the date '13/45/2026'"),
    (smt([("12/18/2025", "01/19/2026", "n/a")] + YEAR[1:]), "Row 2: can't read the kWh value 'n/a'"),
    (smt([("12/18/2025", "01/19/2026", -5)] + YEAR[1:]), "Row 2: kWh is negative"),
    (smt([("01/19/2026", "12/18/2025", 5)] + YEAR[1:]), "Row 2: the end date is before the start date"),
])
def test_unusable_files_say_why(text, message):
    with pytest.raises(UsageError, match=message.replace("(", r"\(").replace(")", r"\)")):
        parse_smt_csv(text)


# The real export is an Excel workbook: these columns, dates as text, kWh as numbers.

XLSX_HEADER = ["Start date", "End date", "Actual kWh", "Metered KW", "Billed KW", "Metered KVA", "Billed KVA"]


def xlsx(rows=YEAR, header=XLSX_HEADER) -> bytes:
    book = Workbook()
    book.active.title = "Exported Table"
    book.active.append(header)
    for start, end, kwh in rows:
        book.active.append([start, end, kwh, 0, 0, 0, 0])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_reads_the_excel_export():
    assert parse_smt_file(xlsx()) == parse_smt_csv(smt())


def test_excel_export_with_two_years_keeps_the_latest_twelve():
    earlier = [(s[:-4] + str(int(s[-4:]) - 1), e[:-4] + str(int(e[-4:]) - 1), 1) for s, e, _ in YEAR]
    periods = parse_smt_file(xlsx(earlier + YEAR))
    assert len(periods) == 12
    assert periods[0].start == date(2025, 12, 18) and all(p.kwh > 1 for p in periods)


def test_excel_date_cells_are_read_as_well_as_text_dates():
    first = (datetime(2025, 12, 18), datetime(2026, 1, 19), 1210.0)
    assert parse_smt_file(xlsx([first] + YEAR[1:])) == parse_smt_csv(smt())


def test_csv_bytes_are_still_read():
    assert parse_smt_file(("\ufeff" + smt()).encode()) == parse_smt_csv(smt())


@pytest.mark.parametrize("data, message", [
    (xlsx(header=["Date", "Usage", "a", "b", "c", "d", "e"]), "needs the columns Start date, End date and Actual kWh"),
    (xlsx(YEAR[:11]), "has 11 billing periods; 12 are needed"),
    (b"PK\x03\x04 not really a workbook", "The Excel file can't be opened"),
    (b"\xff\xfe\x00\x81 not text", "isn't an Excel or CSV export"),
])
def test_unusable_uploads_say_why(data, message):
    with pytest.raises(UsageError, match=message):
        parse_smt_file(data)


# periods_for_timeframe

PERIODS = parse_smt_csv(smt())


def kwh(periods: list[BillingPeriod]) -> list[float]:
    return [p.kwh for p in periods]


def test_starts_with_the_first_period_on_or_after_the_start_date():
    # Starting Mar 1: the Feb 18 period is already under way, so the first whole bill is Mar 19.
    assert kwh(periods_for_timeframe(PERIODS, date(2027, 3, 1), 3)) == [640, 780, 1320]


def test_a_period_starting_on_the_start_date_counts():
    assert kwh(periods_for_timeframe(PERIODS, date(2027, 3, 19), 1)) == [640]


def test_wraps_round_the_year():
    assert kwh(periods_for_timeframe(PERIODS, date(2027, 11, 1), 3)) == [380, 1210, 1105]


def test_start_after_the_last_period_of_the_year_wraps_to_january():
    # Nothing starts on or after Dec 20, so the first whole bill is the Jan 20 period.
    assert kwh(periods_for_timeframe(PERIODS, date(2026, 12, 20), 2)) == [1105, 820]


def test_a_timeframe_longer_than_a_year_reuses_the_periods():
    used = kwh(periods_for_timeframe(PERIODS, date(2027, 1, 1), 24))
    assert len(used) == 24
    assert used[:12] == used[12:]
    assert sorted(used[:12]) == sorted(k for _, _, k in YEAR)


def test_timeframe_must_be_at_least_one_month():
    with pytest.raises(UsageError):
        periods_for_timeframe(PERIODS, date(2027, 1, 1), 0)
