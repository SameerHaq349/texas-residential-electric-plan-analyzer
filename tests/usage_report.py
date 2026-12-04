"""A made-up Smart Meter Texas report in the real file's layout, for tests. Not anyone's usage."""

from datetime import date

from models import BillingPeriod

ONCOR_METER = "10443720001234567"
OTHER_METER = "10089010001234567"

# Twelve billing periods back to back, each from the 5th of a month to the 5th of the next.
KWH = [800, 600, 700, 800, 1000, 900, 1900, 2600, 2800, 3500, 2200, 900]
STARTS = [date(2025, 11, 5), date(2025, 12, 5)] + [date(2026, month, 5) for month in range(1, 12)]
PERIODS = [
    BillingPeriod(start=start, end=end, usage_kwh=kwh) for start, end, kwh in zip(STARTS, STARTS[1:], KWH)
]

HEADER = "ESIID,Start date,End date,Actual kWh,Metered KW,Metered KVA,Billed KW,Billed KVA,REV_TS"


def report(periods=PERIODS, meter=ONCOR_METER, header=HEADER) -> bytes:
    """The report as Smart Meter Texas writes it: a byte-order mark, and an apostrophe before the meter id."""
    lines = [header]
    for period in periods:
        lines.append(
            f"'{meter},{period.start:%m/%d/%Y},{period.end:%m/%d/%Y},{period.usage_kwh:.3f},"
            f"0.000,0.000,0.000,0.000,{period.end:%m/%d/%Y} 09:41:00"
        )
    return ("\ufeff" + "\r\n".join(lines) + "\r\n").encode("utf-8")
