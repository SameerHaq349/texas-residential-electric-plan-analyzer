// A made-up API answer for tests: two plans priced on a made-up year of usage.

import type { CalculationResponse, PlanResult } from "./api";

function plan(changes: Partial<PlanResult>): PlanResult {
  return {
    ptc_id: "1",
    provider: "Reliant",
    plan_name: "Reliant Power On 7 plan",
    term_months: 2,
    efl_url: "https://example.com/label.pdf",
    enroll_url: "https://example.com/enroll",
    renewable_percent: 22.5,
    cancellation_fee: "150.00",
    printed_prices: { kwh_500: 13.7, kwh_1000: 12.8, kwh_2000: 12.3 },
    requires_autopay: false,
    requires_paperless: false,
    label_read_on: "2026-12-04",
    total_cost_dollars: 172.78,
    average_monthly_cost_dollars: 86.39,
    average_price_cents: 13.29,
    bills: [
      { bill_number: 1, period_start: "2026-12-05", period_end: "2027-01-05", usage_kwh: 600, cost_dollars: 80.44 },
      { bill_number: 2, period_start: "2027-01-05", period_end: "2027-02-05", usage_kwh: 700, cost_dollars: 92.34 },
    ],
    disclaimers: [],
    ...changes,
  };
}

export const RELIANT = plan({});
export const BUDGET = plan({
  ptc_id: "2",
  provider: "Budget Power",
  plan_name: "Prime 12",
  term_months: 3,
  enroll_url: null,
  renewable_percent: null,
  requires_paperless: true,
  total_cost_dollars: 399.36,
  average_monthly_cost_dollars: 133.12,
  average_price_cents: null,
  bills: [
    { bill_number: 1, period_start: "2026-12-05", period_end: "2027-01-05", usage_kwh: 600, cost_dollars: 114.68 },
    { bill_number: 2, period_start: "2027-01-05", period_end: "2027-02-05", usage_kwh: 700, cost_dollars: 133.12 },
    { bill_number: 3, period_start: "2027-02-05", period_end: "2027-03-05", usage_kwh: 800, cost_dollars: 151.56 },
  ],
  disclaimers: ["Credit of $125.00 on a bill of 1,000 kWh or more: earned on 0 of your 3 bills."],
});

export const RESPONSE: CalculationResponse = {
  utility: "ONCOR ELECTRIC DELIVERY COMPANY",
  delivery_charges: { fixed_dollars: 4.06, per_kwh_cents: 6.8673 },
  start_date: "2026-12-15",
  usage: [
    { start: "2025-11-05", end: "2025-12-05", usage_kwh: 800 },
    { start: "2025-12-05", end: "2026-11-05", usage_kwh: 17900 },
  ],
  plans: [RELIANT, BUDGET],
};
