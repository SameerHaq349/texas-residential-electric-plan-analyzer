// The shapes the API returns (see api.py) and the two calls the page makes.

export interface Status {
  plan_count: number;
  updated: string | null;
  max_months: number;
}

export interface Bill {
  start: string; // YYYY-MM-DD
  end: string;
  kwh: number;
  cost: number;
}

export interface Rule {
  text: string;
  quote: string | null;
}

export interface Plan {
  provider_name: string;
  plan_name: string;
  term_months: number;
  total_cost: number;
  cost_per_month: number;
  cents_per_kwh: number | null;
  bills: Bill[];
  warnings: string[];
  rules: Rule[];
  cancellation_fee: string | null;
  renewable_percentage: number | null;
  label_date: string | null;
  efl_url: string | null;
}

export interface RankResult {
  start: string;
  months: number;
  total_kwh: number;
  updated: string;
  tdu_rate: { base_dollars: number; usage_cents: number } | null;
  not_verified: number;
  ranked: Plan[];
  shorter: Plan[];
}

const UNREACHABLE = "The plan service can't be reached right now. Try again in a minute.";

async function read<T>(response: Response): Promise<T> {
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new Error(UNREACHABLE);
  }
  if (!response.ok) {
    const message = (body as { error?: unknown }).error;
    throw new Error(typeof message === "string" ? message : UNREACHABLE);
  }
  return body as T;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error(UNREACHABLE);
  }
  return read<T>(response);
}

export function getStatus(): Promise<Status> {
  return call<Status>("/api/status");
}

export function rankPlans(file: File, start: string, months: string): Promise<RankResult> {
  const form = new FormData();
  form.append("usage", file);
  form.append("start", start);
  form.append("months", months);
  return call<RankResult>("/api/rank", { method: "POST", body: form });
}
