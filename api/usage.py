"""Read a shopper's Smart Meter Texas "Monthly Billing Information" report.

The report is a CSV with one row per billing period. The columns used are:

    ESIID        the meter id (the file writes it with a leading apostrophe)
    Start date   the first day of the billing period, MM/DD/YYYY
    End date     the day the meter was read; the next period starts on it
    Actual kWh   the electricity used in the period

Decided 2026-12-04: the utility comes from the meter id, not from an address, and version 1 covers
Oncor only. The file is read in memory and nothing from it is stored or logged.
"""

import csv
import io
from datetime import date, datetime

from daily_job.ptc import ONCOR
from models import BillingPeriod

# The first digits of a meter id say which utility the meter belongs to.
UTILITY_BY_METER_ID_START = {"1044372": ONCOR}

COLUMNS = ("ESIID", "Start date", "End date", "Actual kWh")
PERIODS_NEEDED = 12


class UsageFileError(Exception):
    """The file cannot be used. The message is written for the shopper."""


def read_usage_file(data: bytes) -> tuple[str, list[BillingPeriod]]:
    """The utility and the 12 billing periods, in date order, from the report's bytes."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UsageFileError(NOT_A_REPORT) from None
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or any(column not in rows[0] for column in COLUMNS):
        raise UsageFileError(NOT_A_REPORT)

    meter_ids = {(row["ESIID"] or "").strip().lstrip("'") for row in rows}
    if len(meter_ids) != 1:
        raise UsageFileError("The report has more than one meter in it. Download the report for one meter.")
    utility = utility_of(meter_ids.pop())

    try:
        periods = sorted(
            (
                BillingPeriod(
                    start=day(row["Start date"]), end=day(row["End date"]), usage_kwh=float(row["Actual kWh"])
                )
                for row in rows
            ),
            key=lambda period: period.start,
        )
    except (ValueError, TypeError):
        raise UsageFileError("The report has a date or a kWh value that cannot be read.") from None

    if len(periods) != PERIODS_NEEDED:
        raise UsageFileError(
            f"The report must cover {PERIODS_NEEDED} billing periods in a row. This one has {len(periods)}."
        )
    if any(period.usage_kwh < 0 or period.end <= period.start for period in periods):
        raise UsageFileError("The report has a billing period with a negative kWh value or dates out of order.")
    if any(earlier.end != later.start for earlier, later in zip(periods, periods[1:])):
        raise UsageFileError(
            f"The report must cover {PERIODS_NEEDED} billing periods in a row. This one has a gap or an overlap "
            "between two periods."
        )
    return utility, periods


NOT_A_REPORT = (
    'This is not a Smart Meter Texas "Monthly Billing Information" report. '
    "It needs the columns ESIID, Start date, End date and Actual kWh."
)


def utility_of(meter_id: str) -> str:
    for start, utility in UTILITY_BY_METER_ID_START.items():
        if meter_id.startswith(start):
            return utility
    raise UsageFileError(
        "This version only covers homes served by Oncor. The meter in this report is not an Oncor meter."
    )


def day(text: str) -> date:
    return datetime.strptime(text.strip(), "%m/%d/%Y").date()
