-- Postgres tables. Each one holds a pydantic model from models.py.
-- Nested parts of a model are JSONB columns; they read straight back into the model.
-- Every table has record_create_timestamp: when the row was inserted. A run writes all its rows in
-- one transaction, so every row from one run carries the same time.
-- plans and delivery_charges hold the latest run only: their rows are deleted and inserted each run.
-- plans_for_review keeps every run's rows.

-- Plans that passed the price check. One row per Power to Choose plan. Model: Plan.
CREATE TABLE plans (
    ptc_id            TEXT PRIMARY KEY,          -- [idKey] in the export
    utility           TEXT        NOT NULL,
    provider          TEXT        NOT NULL,
    plan_name         TEXT        NOT NULL,
    term_months       INT         NOT NULL,
    efl_url           TEXT        NOT NULL,
    enroll_url        TEXT,
    renewable_percent NUMERIC,
    cancellation_fee  TEXT,
    ptc_prices        JSONB       NOT NULL,      -- AveragePrices, cents per kWh
    label             JSONB       NOT NULL,      -- LabelExtraction
    price_check       JSONB       NOT NULL,      -- PriceCheck
    extracted_at      TIMESTAMPTZ NOT NULL,      -- when the label was read; earlier than the row for a kept plan
    record_create_timestamp TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Plans the daily job could not store, for a person to review. Model: PlanForReview.
-- Rows are never deleted: each run adds its own, so a plan held on three days has three rows.
-- The latest run's rows are the ones whose record_create_timestamp is the one on the rows in plans.
-- One exception: a plan whose label did not download today and whose earlier reading is kept is in
-- both tables, so a person can see the download failed. kept_in_plans is true for those rows only.
CREATE TABLE plans_for_review (
    ptc_id            TEXT        NOT NULL,
    utility           TEXT        NOT NULL,
    provider          TEXT        NOT NULL,
    plan_name         TEXT        NOT NULL,
    term_months       INT         NOT NULL,
    efl_url           TEXT        NOT NULL,
    enroll_url        TEXT,
    renewable_percent NUMERIC,
    cancellation_fee  TEXT,
    ptc_prices        JSONB       NOT NULL,
    stage             TEXT        NOT NULL,      -- download | extraction | validation
    reasons           JSONB       NOT NULL,      -- list of plain-language reasons
    label             JSONB,                     -- what was extracted, when it got that far
    price_check       JSONB,
    kept_in_plans     BOOLEAN     NOT NULL,      -- true: also in plans, from an earlier day's reading
    record_create_timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ptc_id, record_create_timestamp)
);

-- The utility's current delivery charges, used for every shopper's bill. Model: DeliveryCharges.
CREATE TABLE delivery_charges (
    utility           TEXT PRIMARY KEY,
    fixed_dollars     NUMERIC     NOT NULL,
    per_kwh_cents     NUMERIC     NOT NULL,
    record_create_timestamp TIMESTAMPTZ NOT NULL DEFAULT now()
);
