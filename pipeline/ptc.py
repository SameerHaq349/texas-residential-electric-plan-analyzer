"""Step 1 of the daily job: download the Power to Choose export and filter it to our plans."""

import csv
import io
import logging

import requests
from pydantic import BaseModel

from models import ValidationValues

log = logging.getLogger(__name__)

# Copy the "Export to CSV" link from powertochoose.org and confirm this matches.
PTC_CSV_URL = "https://www.powertochoose.org/en-us/Plan/ExportToCsv"

ONCOR = "ONCOR ELECTRIC DELIVERY COMPANY"

# Providers left out on purpose, named as the export's [RepCompany] column gives them.
# Green Mountain: its label links redirect to an address that never answers (December 2026), so
# none of its plans can be checked. The page's footer tells customers (frontend/src/App.tsx).
EXCLUDED_PROVIDERS = {"GREEN MOUNTAIN ENERGY COMPANY"}


class PtcPlan(BaseModel):
    """The fields we take from the export. Becomes the non-extracted half of Plan."""

    provider_name: str
    plan_name: str
    utility: str
    term_months: int
    renewable_percentage: float | None
    efl_url: str
    export_prices: ValidationValues  # cents per kWh, same units as the label's printed prices


def download_ptc_csv(url: str = PTC_CSV_URL, timeout: int = 60) -> str:
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    return response.content.decode("utf-8-sig")  # strip the BOM if there is one


def _dollars_to_cents(value: str) -> float | None:
    # The export gives average price in dollars per kWh ("0.1450"); labels print cents (14.5).
    return round(float(value) * 100, 2) if value else None


def _is_our_plan(row: dict[str, str]) -> bool:
    return (
        row["[TduCompanyName]"] == ONCOR
        and row["[Language]"] == "English"
        and row["[RateType]"] == "Fixed"
        and row["[PrePaid]"] == "False"
        and row["[TimeOfUse]"] == "False"
        and row["[RepCompany]"].strip().upper() not in EXCLUDED_PROVIDERS
    )


def _to_plan(row: dict[str, str]) -> PtcPlan:
    return PtcPlan(
        provider_name=row["[RepCompany]"].strip(),
        plan_name=row["[Product]"].strip(),
        utility=row["[TduCompanyName]"],
        term_months=int(float(row["[TermValue]"])),
        renewable_percentage=float(row["[Renewable]"]) if row["[Renewable]"] else None,
        efl_url=row["[FactsURL]"].strip(),
        export_prices=ValidationValues(
            kwh_500=_dollars_to_cents(row["[kwh500]"]),
            kwh_1000=_dollars_to_cents(row["[kwh1000]"]),
            kwh_2000=_dollars_to_cents(row["[kwh2000]"]),
        ),
    )


def parse_ptc_csv(text: str) -> list[PtcPlan]:
    """Filter the export to Oncor / English / fixed / not prepaid / not TOU, minus the excluded
    providers, one row per plan."""
    plans: list[PtcPlan] = []
    seen: set[tuple[str, str, str, int]] = set()

    for row in csv.DictReader(io.StringIO(text)):
        if row["[idKey]"] == "END OF FILE":  # the export ends with this marker row
            break
        if not _is_our_plan(row):
            continue

        plan = _to_plan(row)
        key = (plan.utility, plan.provider_name, plan.plan_name, plan.term_months)
        if key in seen:  # would break the UNIQUE constraint on insert
            log.warning("Duplicate plan in export, keeping the first: %s", key)
            continue
        seen.add(key)
        plans.append(plan)

    if not plans:
        raise RuntimeError("Power to Choose export produced zero plans; stopping the run")
    return plans


def get_plans() -> list[PtcPlan]:
    plans = parse_ptc_csv(download_ptc_csv())
    log.info("Power to Choose: %d plans after filtering", len(plans))
    return plans
