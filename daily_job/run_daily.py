"""The daily job, start to finish.

    uv run python -m daily_job.run_daily

1. Download the Power to Choose export and keep the rows we want      (ptc.py)
2. For each plan: download its label                                  (download.py)
3.                send the label to Claude                            (extract.py)
4.                hold the plan if the answer flags the label,
                  or does not make sense on its own                   (validate.py)
5.                check the label's printed prices are the ones
                  Power to Choose lists                               (validate.py)
6.                check the label's words that each rule quotes are
                  in the text of the PDF                              (validate.py)
7. Work out Oncor's current delivery charges from today's labels
8. Price check: recalculate each label's three printed prices         (calculation.py)
9. Replace yesterday's plans in Postgres with today's, and add
   today's plans for review to the review table                       (store.py)

A plan that fails at any point goes to the review table with the reason, and the job carries on
with the next plan.

When a label cannot be downloaded (decided 2026-12-04): if the plan is already stored from an
earlier day, that day's reading of its label stands in for today's and goes through the same
checks against today's export row. If it passes, the plan stays stored with the date its label was
read, and it is also listed in the review table so a person can see the download failed. Its quoted
wording is not checked again: there is no PDF to check it against.
"""

import os
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import psycopg
from dotenv import load_dotenv

from calculation import PRICE_TOLERANCE_CENTS, check_prices
from daily_job.download import DownloadError, label_downloader
from daily_job.extract import ExtractionError, extract_label, make_client
from daily_job.ptc import ONCOR, download_export, read_export
from daily_job.store import load_stored_plans, replace_all
from daily_job.validate import (
    export_price_problems,
    flag_problems,
    label_text,
    structure_problems,
    wording_problems,
)
from models import (
    DeliveryCharges,
    DeliveryTreatment,
    LabelExtraction,
    Plan,
    PlanForReview,
    PriceCheck,
    PtcRow,
    ReviewStage,
)


# The pair of delivery numbers that sets today's rate must be on at least this share of the labels
# that print delivery numbers. Below that, the labels disagree too much to trust any one pair.
MIN_DELIVERY_AGREEMENT = 0.8
# It must also be on at least this many labels. On a day when most labels fail, two or three that
# happen to agree would otherwise set the rate for every plan.
MIN_DELIVERY_LABELS = 5

TEXAS_TIME = ZoneInfo("America/Chicago")


def current_delivery_charges(labels: list[LabelExtraction]) -> DeliveryCharges:
    """The utility's current delivery charges: the pair of numbers printed on the most labels today."""
    pairs = Counter(
        (label.delivery_fixed_dollars, label.delivery_per_kwh_cents)
        for label in labels
        if label.delivery_treatment == DeliveryTreatment.PRINTED
    )
    if not pairs:
        raise ValueError("No label printed delivery charges today, so the current charges are unknown.")
    (fixed_dollars, per_kwh_cents), count = pairs.most_common(1)[0]
    if count / pairs.total() < MIN_DELIVERY_AGREEMENT:
        raise ValueError(
            f"Labels disagree on delivery charges: the most common pair is on only {count} of {pairs.total()}."
        )
    if count < MIN_DELIVERY_LABELS:
        raise ValueError(
            f"Too few labels to set delivery charges: the most common pair is on only {count}, "
            f"and it takes {MIN_DELIVERY_LABELS}."
        )
    return DeliveryCharges(fixed_dollars=fixed_dollars, per_kwh_cents=per_kwh_cents)


def price_check_problems(check: PriceCheck) -> list[str]:
    """One sentence for each usage level where the calculated price is not the printed one."""
    levels = [
        (500, check.printed.kwh_500, check.calculated.kwh_500),
        (1000, check.printed.kwh_1000, check.calculated.kwh_1000),
        (2000, check.printed.kwh_2000, check.calculated.kwh_2000),
    ]
    return [
        f"at {kwh} kWh the label prints {printed}¢ but the extracted values give {round(calculated, 2)}¢"
        for kwh, printed, calculated in levels
        if abs(calculated - printed) > PRICE_TOLERANCE_CENTS
    ]


def process_plans(
    rows: list[PtcRow],
    download: Callable[[str], bytes],
    extract: Callable[[bytes, str], LabelExtraction],
    stored: dict[str, Plan] | None = None,
    read_text: Callable[[bytes], str] = label_text,
) -> tuple[list[Plan], list[PlanForReview], DeliveryCharges]:
    """Steps 2 to 8 for every plan. Returns the plans that passed, the ones for review, and the
    delivery charges used. `download(url)`, `extract(pdf, utility)` and `read_text(pdf)` are passed
    in so tests can replace them. `stored` is the plans already in Postgres, by id: the fallback
    for a plan whose label cannot be downloaded today."""
    stored = stored or {}
    for_review = []

    def review(row, stage, reasons, label=None, price_check=None, kept_in_plans=False):
        for_review.append(
            PlanForReview(
                **row.model_dump(),
                stage=stage,
                reasons=reasons,
                label=label,
                price_check=price_check,
                kept_in_plans=kept_in_plans,
            )
        )

    now = datetime.now(timezone.utc)
    # (row, label, when the label was read, why today's download failed or None)
    extracted: list[tuple[PtcRow, LabelExtraction, datetime, str | None]] = []
    for number, row in enumerate(rows, start=1):
        print(f"[{number}/{len(rows)}] {row.provider} / {row.plan_name}", flush=True)
        try:
            pdf = download(row.efl_url)
        except DownloadError as error:
            earlier = stored.get(row.ptc_id)
            if earlier is None:
                review(row, ReviewStage.DOWNLOAD, [str(error)])
                continue
            # The earlier reading must still agree with today's export row.
            problems = structure_problems(earlier.label, row) + export_price_problems(earlier.label, row)
            if problems:
                review(row, ReviewStage.DOWNLOAD, [str(error), not_kept(earlier, problems)], earlier.label)
                continue
            extracted.append((row, earlier.label, earlier.extracted_at, str(error)))
            continue
        try:
            label = extract(pdf, row.utility)
        except ExtractionError as error:
            review(row, ReviewStage.EXTRACTION, [str(error)])
            continue
        problems = flag_problems(label) + structure_problems(label, row) + export_price_problems(label, row)
        problems += wording_problems(label, read_text(pdf))
        if problems:
            review(row, ReviewStage.VALIDATION, problems, label)
            continue
        extracted.append((row, label, now, None))

    # Today's rate comes only from labels downloaded today.
    delivery = current_delivery_charges([label for _, label, _, failed in extracted if failed is None])

    plans = []
    for row, label, read_at, download_error in extracted:
        check = check_prices(label, delivery)
        if download_error is None:
            if check.passed:
                plans.append(Plan(**row.model_dump(), label=label, price_check=check, extracted_at=read_at))
            else:
                review(row, ReviewStage.VALIDATION, price_check_problems(check), label, check)
        elif check.passed:
            plans.append(Plan(**row.model_dump(), label=label, price_check=check, extracted_at=read_at))
            reason = f"the label read on {read_on(read_at)} is kept"
            review(row, ReviewStage.DOWNLOAD, [download_error, reason], kept_in_plans=True)
        else:
            reason = f"the label read on {read_on(read_at)} is not kept: " + "; ".join(price_check_problems(check))
            review(row, ReviewStage.DOWNLOAD, [download_error, reason], label, check)
    return plans, for_review, delivery


def read_on(read_at: datetime) -> str:
    """The day a label was read, as a Texas date."""
    return read_at.astimezone(TEXAS_TIME).date().isoformat()


def not_kept(earlier: Plan, problems: list[str]) -> str:
    return f"the label read on {read_on(earlier.extracted_at)} is not kept: " + "; ".join(problems)


def main() -> None:
    load_dotenv()
    rows = read_export(download_export())
    print(f"Power to Choose plans to process: {len(rows)}")

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        stored = load_stored_plans(conn)

    client = make_client()
    with label_downloader() as download:
        plans, for_review, delivery = process_plans(
            rows, download, lambda pdf, utility: extract_label(client, pdf, utility), stored
        )

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        replace_all(conn, plans, for_review, ONCOR, delivery)

    kept = sum(item.kept_in_plans for item in for_review)
    print(f"Stored: {len(plans)} plans, {len(for_review)} for review.")
    print(f"Of the stored plans, {kept} are kept from an earlier day because their label did not download.")
    print(f"Oncor delivery charges: ${delivery.fixed_dollars} per bill + {delivery.per_kwh_cents}¢ per kWh")
    for item in for_review:
        print(f"  REVIEW ({item.stage}) {item.provider} / {item.plan_name}: {'; '.join(item.reasons)}")


if __name__ == "__main__":
    main()
