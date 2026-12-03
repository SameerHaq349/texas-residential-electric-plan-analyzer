CREATE TABLE plans (
    id                       BIGSERIAL PRIMARY KEY,
    provider_name            TEXT        NOT NULL,
    plan_name                TEXT        NOT NULL,
    utility                  TEXT        NOT NULL,
    efl_url                  TEXT        NOT NULL,
    term_months              INT         NOT NULL,
    renewable_percentage     NUMERIC,
    tdu_base_charge_dollars  NUMERIC     NOT NULL,
    tdu_usage_charge_cents   NUMERIC     NOT NULL,
    validation_status        TEXT        NOT NULL,
    extracted                JSONB       NOT NULL,
    export_prices            JSONB       NOT NULL,
    validation               JSONB       NOT NULL,
    extracted_at             TIMESTAMPTZ NOT NULL,
    UNIQUE (utility, provider_name, plan_name, term_months)
);

CREATE INDEX plans_utility_term_idx ON plans (utility, term_months);

CREATE TABLE extraction_failures (
    id             BIGSERIAL PRIMARY KEY,
    provider_name  TEXT        NOT NULL,
    plan_name      TEXT        NOT NULL,
    utility        TEXT        NOT NULL,
    efl_url        TEXT        NOT NULL,
    step           TEXT        NOT NULL,
    raw_output     JSONB,
    reasons        JSONB,
    attempted_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
