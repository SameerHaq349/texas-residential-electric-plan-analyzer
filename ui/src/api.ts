// What the calculation API sends back. These mirror the pydantic models in models.py
// (CalculationResponse, PlanResult, Bill, BillingPeriod); if one changes there, it changes here.

export interface BillingPeriod {
  start: string; // YYYY-MM-DD
  end: string;
  usage_kwh: number;
}

export interface Bill {
  bill_number: number;
  period_start: string;
  period_end: string;
  usage_kwh: number;
  cost_dollars: number;
}

export interface PlanResult {
  ptc_id: string;
  provider: string;
  plan_name: string;
  term_months: number;
  efl_url: string;
  enroll_url: string | null;
  renewable_percent: number | null;
  cancellation_fee: string | null;
  printed_prices: { kwh_500: number; kwh_1000: number; kwh_2000: number };
  requires_autopay: boolean;
  requires_paperless: boolean;
  label_read_on: string;
  total_cost_dollars: number;
  average_monthly_cost_dollars: number;
  average_price_cents: number | null;
  bills: Bill[];
  disclaimers: string[];
}

export interface CalculationResponse {
  utility: string;
  delivery_charges: { fixed_dollars: number; per_kwh_cents: number };
  start_date: string;
  usage: BillingPeriod[];
  plans: PlanResult[];
}

/** Send the shopper's usage file and start date to the API. An Error's message is written for the shopper. */
export async function calculate(file: File, startDate: string): Promise<CalculationResponse> {
  const form = new FormData();
  form.append("usage_file", file);
  form.append("start_date", startDate);

  let response: Response;
  try {
    response = await fetch("/calculate", { method: "POST", body: form });
  } catch {
    throw new Error("The calculation service could not be reached. Check that it is running and try again.");
  }
  if (response.ok) {
    return response.json();
  }
  const body = await response.json().catch(() => null);
  // The API's own messages (a file it cannot use, no plans stored) come as plain text in `detail`.
  if (typeof body?.detail === "string") {
    throw new Error(body.detail);
  }
  if (response.status === 422) {
    throw new Error("Choose the usage file and a valid start date.");
  }
  throw new Error(`The calculation failed (error ${response.status}).`);
}
