"""The daily job, start to finish.

    uv run python -m daily_job.run_daily

1. Download the Power to Choose export and keep the rows we want      (ptc.py)
2. For each plan: download its label                                  (download.py)
3.                send the label to Claude                            (extract.py)
4.                hold the plan if the answer flags the label,
                  or does not make sense on its own                   (validate.py)
5.                check the label's printed prices are the ones
                  Power to Choose lists                               (validate.py)
6. Work out Oncor's current delivery charges from today's labels
7. Price check: recalculate each label's three printed prices         (calculation.py)
8. Replace yesterday's rows in Postgres with today's                  (store.py)

A plan that fails at any point goes to the review table with the reason, and the job carries on
with the next plan.
"""

import os
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv

from calculation import PRICE_TOLERANCE_CENTS, check_prices
from daily_job.download import DownloadError, label_downloader
from daily_job.extract import ExtractionError, extract_label, make_client
from daily_job.ptc import ONCOR, download_export, read_export
from daily_job.store import replace_all
from daily_job.validate import export_price_problems, flag_problems, structure_problems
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
) -> tuple[list[Plan], list[PlanForReview], DeliveryCharges]:
    """Steps 2 to 7 for every plan. Returns the plans that passed, the ones for review, and the
    delivery charges used. `download(url)` and `extract(pdf, utility)` are passed in so tests can
    replace them."""
    for_review = []

    def review(row, stage, reasons, label=None, price_check=None):
        for_review.append(
            PlanForReview(**row.model_dump(), stage=stage, reasons=reasons, label=label, price_check=price_check)
        )

    extracted: list[tuple[PtcRow, LabelExtraction]] = []
    for number, row in enumerate(rows, start=1):
        print(f"[{number}/{len(rows)}] {row.provider} / {row.plan_name}", flush=True)
        try:
            pdf = download(row.efl_url)
        except DownloadError as error:
            review(row, ReviewStage.DOWNLOAD, [str(error)])
            continue
        try:
            label = extract(pdf, row.utility)
        except ExtractionError as error:
            review(row, ReviewStage.EXTRACTION, [str(error)])
            continue
        problems = flag_problems(label) + structure_problems(label, row) + export_price_problems(label, row)
        if problems:
            review(row, ReviewStage.VALIDATION, problems, label)
            continue
        extracted.append((row, label))

    delivery = current_delivery_charges([label for _, label in extracted])

    plans = []
    now = datetime.now(timezone.utc)
    for row, label in extracted:
        check = check_prices(label, delivery)
        if check.passed:
            plans.append(Plan(**row.model_dump(), label=label, price_check=check, extracted_at=now))
        else:
            review(row, ReviewStage.VALIDATION, price_check_problems(check), label, check)
    return plans, for_review, delivery


def main() -> None:
    load_dotenv()
    rows = read_export(download_export())
    print(f"Power to Choose plans to process: {len(rows)}")

    client = make_client()
    with label_downloader() as download:
        plans, for_review, delivery = process_plans(
            rows, download, lambda pdf, utility: extract_label(client, pdf, utility)
        )

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        replace_all(conn, plans, for_review, ONCOR, delivery)

    print(f"Stored: {len(plans)} plans, {len(for_review)} for review.")
    print(f"Oncor delivery charges: ${delivery.fixed_dollars} per bill + {delivery.per_kwh_cents}¢ per kWh")
    for item in for_review:
        print(f"  REVIEW ({item.stage}) {item.provider} / {item.plan_name}: {'; '.join(item.reasons)}")


if __name__ == "__main__":
    main()
