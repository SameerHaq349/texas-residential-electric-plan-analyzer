"""The customer's usage: read a Smart Meter Texas monthly billing export and pick the billing
periods a timeframe covers.

The export is an Excel workbook (.xlsx), whatever the file is named. A CSV with the same columns
is read too.

v1 assumptions (docs/PROJECT_CONTEXT.md section 3): usage repeats last year's billing periods
one-to-one, whole periods only, no proration.
"""

import csv
import io
import re
from datetime import date, datetime

from openpyxl import load_workbook
from pydantic import BaseModel

PERIODS_NEEDED = 12
DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y")
# Column names as they appear in the export, compared with case, spaces and punctuation removed.
COLUMNS = {"start": "startdate", "end": "enddate", "kwh": "actualkwh"}
XLSX_START = b"PK\x03\x04"  # an .xlsx file is a zip archive


class UsageError(ValueError):
    """The uploaded file can't be used. The message is shown to the customer."""


class BillingPeriod(BaseModel):
    start: date
    end: date
    kwh: float


def _key(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


def _date(value: str, row_number: int) -> date:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    raise UsageError(f"Row {row_number}: can't read the date {value!r}")


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):  # a real Excel date rather than text
        return value.strftime("%Y-%m-%d")
    return str(value)


def _xlsx_rows(data: bytes) -> list[list[str]]:
    try:
        sheet = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
        return [[_cell(value) for value in row] for row in sheet.iter_rows(values_only=True)]
    except Exception:
        raise UsageError(
            "The Excel file can't be opened. Download the export from Smart Meter Texas again."
        ) from None


def parse_smt_file(data: bytes) -> list[BillingPeriod]:
    """The latest 12 billing periods in an uploaded export: an Excel workbook, or CSV text.

    Decided by the file's content, not its name: Smart Meter Texas exports arrive as .xlsx even
    when the file is called .csv.
    """
    if data.startswith(XLSX_START):
        return _periods(_xlsx_rows(data))
    try:
        return parse_smt_csv(data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise UsageError(
            "The file isn't an Excel or CSV export. Download the monthly billing export from Smart Meter Texas."
        ) from None


def parse_smt_csv(text: str) -> list[BillingPeriod]:
    """The latest 12 billing periods in CSV text, oldest first."""
    return _periods(list(csv.reader(io.StringIO(text.lstrip("\ufeff")))))


def _periods(rows: list[list[str]]) -> list[BillingPeriod]:
    """The latest 12 billing periods in the rows (header first), oldest first.

    Uses the Start date, End date and Actual kWh columns and ignores the rest.
    """
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        raise UsageError("The file is empty")

    header = [_key(h) for h in rows[0]]
    missing = [name for name in COLUMNS.values() if name not in header]
    if missing:
        raise UsageError(
            "This doesn't look like a Smart Meter Texas monthly billing export. It needs the columns "
            f"Start date, End date and Actual kWh; the file has: {', '.join(h.strip() for h in rows[0])}"
        )
    at = {field: header.index(name) for field, name in COLUMNS.items()}

    periods: list[BillingPeriod] = []
    for row_number, row in enumerate(rows[1:], start=2):
        if len(row) <= max(at.values()):
            raise UsageError(f"Row {row_number}: columns are missing")
        try:
            kwh = float(row[at["kwh"]].replace(",", "").strip())
        except ValueError:
            raise UsageError(f"Row {row_number}: can't read the kWh value {row[at['kwh']]!r}") from None
        period = BillingPeriod(
            start=_date(row[at["start"]], row_number), end=_date(row[at["end"]], row_number), kwh=kwh,
        )
        if kwh < 0:
            raise UsageError(f"Row {row_number}: kWh is negative")
        if period.end < period.start:
            raise UsageError(f"Row {row_number}: the end date is before the start date")
        periods.append(period)

    periods.sort(key=lambda p: p.start)
    if len(periods) < PERIODS_NEEDED:
        raise UsageError(
            f"The file has {len(periods)} billing periods; {PERIODS_NEEDED} are needed (a full year of usage)"
        )
    return periods[-PERIODS_NEEDED:]


def periods_for_timeframe(periods: list[BillingPeriod], start: date, months: int) -> list[BillingPeriod]:
    """Last year's billing periods that stand in for a timeframe of `months` bills from `start`.

    The first bill is the first period that starts on or after the start date's month and day
    (a partial first bill is ignored). The rest follow in order, wrapping round the year, so a
    timeframe longer than 12 months reuses the same periods.
    """
    if months < 1:
        raise UsageError("The timeframe must be at least 1 month")
    if not periods:
        raise UsageError("No billing periods")

    def month_day(d: date) -> tuple[int, int]:
        return (d.month, d.day)

    on_or_after = [i for i, p in enumerate(periods) if month_day(p.start) >= month_day(start)]
    candidates = on_or_after or range(len(periods))  # nothing later in the year: wrap to the earliest
    first = min(candidates, key=lambda i: month_day(periods[i].start))
    return [periods[(first + k) % len(periods)] for k in range(months)]
