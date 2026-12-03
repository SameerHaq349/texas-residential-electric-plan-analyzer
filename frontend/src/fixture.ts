// A made-up API response, in the shape api.py returns, for the tests.
import type { Plan, RankResult } from "./api";

function plan(overrides: Partial<Plan>): Plan {
  return {
    provider_name: "REP", plan_name: "Plan", term_months: 12, total_cost: 1200, cost_per_month: 100,
    cents_per_kwh: 12.04, warnings: [], cancellation_fee: "$150", renewable_percentage: 24,
    label_date: "2026-11-12", efl_url: "https://example.com/efl.pdf",
    bills: [
      { start: "2025-12-18", end: "2026-01-19", kwh: 1210.4, cost: 96.21 },
      { start: "2026-01-20", end: "2026-02-17", kwh: 1105, cost: -3.5 },
    ],
    rules: [
      { text: "Energy charge: 9¢ per kWh", quote: "Energy Charge 9.0¢ per kWh" },
      { text: "Oncor delivery, passed through: $4.06 per bill + 6.8673¢ per kWh", quote: null },
    ],
    ...overrides,
  };
}

export const RESULT: RankResult = {
  start: "2027-01-01", months: 12, total_kwh: 13495, updated: "2026-12-01T22:26:18.536000Z",
  tdu_rate: { base_dollars: 4.06, usage_cents: 6.8673 }, not_verified: 6,
  ranked: [
    plan({ provider_name: "Cheap Power", plan_name: "Cheap 12", total_cost: 2190.01, cost_per_month: 182.5 }),
    plan({
      provider_name: "Dear Power", plan_name: "<script>alert(1)</script>", total_cost: 2864.76, cost_per_month: 238.73,
      term_months: 24, warnings: ["Check the label before choosing: export prices differ from the label"],
      cancellation_fee: null, renewable_percentage: null, label_date: null, efl_url: null,
    }),
  ],
  shorter: [plan({ provider_name: "Short Power", plan_name: "Short 3", term_months: 3, total_cost: 397.82 })],
};
