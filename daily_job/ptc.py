"""Daily job, parts 1 and 2: download the Power to Choose export and keep the rows we want.

Version 1 keeps a plan when all of these are true:
- the utility is Oncor
- the rate is fixed
- it is not prepaid
- it is not time-of-use
- the row is the English listing (every plan is listed twice, once per language, with its own id)
- the provider is not one we leave out on purpose (EXCLUDED_PROVIDERS)
"""

import csv
import io

import httpx

from models import AveragePrices, PtcRow

# A public link that downloads a CSV of every plan listed on Power to Choose.
EXPORT_URL = "https://www.powertochoose.org/en-us/Plan/ExportToCsv"

ONCOR = "ONCOR ELECTRIC DELIVERY COMPANY"

# Providers left out on purpose, named as the export's [RepCompany] column gives them.
# Green Mountain: its label links do not work, so its plans can never be checked (owner's decision,
# 2026-12-03). The UI tells shoppers these plans are not included and why.
EXCLUDED_PROVIDERS = {"GREEN MOUNTAIN ENERGY COMPANY"}


def download_export() -> str:
    """Download the export and return it as text."""
    response = httpx.get(EXPORT_URL, timeout=60, follow_redirects=True)
    response.raise_for_status()
    return response.content.decode("utf-8-sig")


def is_wanted(row: dict) -> bool:
    return (
        row["[TduCompanyName]"] == ONCOR
        and row["[RateType]"] == "Fixed"
        and row["[PrePaid]"] == "False"
        and row["[TimeOfUse]"] == "False"
        and row["[Language]"] == "English"
        and row["[RepCompany]"].strip().upper() not in EXCLUDED_PROVIDERS
    )


def to_ptc_row(row: dict) -> PtcRow:
    """One export row as the PtcRow model. The export's prices are dollars per kWh; we keep cents."""

    def text(column: str) -> str | None:
        return row[column].strip() or None

    def cents(column: str) -> float:
        return round(float(row[column]) * 100, 4)

    renewable = text("[Renewable]")
    return PtcRow(
        ptc_id=row["[idKey]"].strip(),
        utility=row["[TduCompanyName]"].strip(),
        provider=row["[RepCompany]"].strip(),
        plan_name=row["[Product]"].strip(),
        term_months=int(row["[TermValue]"]),
        efl_url=row["[FactsURL]"].strip(),
        enroll_url=text("[EnrollURL]"),
        renewable_percent=float(renewable) if renewable else None,
        cancellation_fee=text("[CancelFee]"),
        ptc_prices=AveragePrices(kwh_500=cents("[kwh500]"), kwh_1000=cents("[kwh1000]"), kwh_2000=cents("[kwh2000]")),
    )


def read_export(text: str) -> list[PtcRow]:
    """The wanted rows of the export. The file ends with an "END OF FILE" line, which is skipped."""
    reader = csv.DictReader(io.StringIO(text, newline=""))
    return [to_ptc_row(row) for row in reader if row.get("[TduCompanyName]") and is_wanted(row)]
