import { type FormEvent, useState } from "react";

import { calculate, type CalculationResponse } from "./api";
import { day, kwh, money, today } from "./format";
import { PlanGrid } from "./PlanGrid";

export function App() {
  const [file, setFile] = useState<File | null>(null);
  const [startDate, setStartDate] = useState(today());
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CalculationResponse | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) {
      setError("Choose your Smart Meter Texas report first.");
      return;
    }
    setWorking(true);
    setError(null);
    try {
      setResult(await calculate(file, startDate));
    } catch (problem) {
      setResult(null);
      setError(problem instanceof Error ? problem.message : "Something went wrong.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <main>
      <h1>Texas residential electric plan analyzer</h1>
      <p className="lede">
        See what every plan would cost for your own electricity use. Upload the &ldquo;Monthly Billing
        Information&rdquo; report from Smart Meter Texas covering the last 12 months. This version covers homes served
        by Oncor.
      </p>

      <form onSubmit={submit}>
        <label>
          Smart Meter Texas report (CSV file)
          <input type="file" accept=".csv,text/csv" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        </label>
        <label>
          Start date of the new plan
          <input type="date" required value={startDate} onChange={(event) => setStartDate(event.target.value)} />
        </label>
        <button type="submit" disabled={working}>
          {working ? "Working…" : "Compare plans"}
        </button>
      </form>

      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      {result && <Results result={result} />}
    </main>
  );
}

function Results({ result }: { result: CalculationResponse }) {
  const { usage, plans, delivery_charges: delivery } = result;
  const totalKwh = usage.reduce((sum, period) => sum + period.usage_kwh, 0);
  return (
    <section aria-label="Results">
      <p className="summary">
        <strong>{plans.length} plans</strong> priced on your {usage.length} billing periods, {day(usage[0].start)} to{" "}
        {day(usage[usage.length - 1].end)} ({kwh(totalKwh)}), for a plan starting {day(result.start_date)}.
      </p>

      <details className="assumptions" open>
        <summary>How these prices were worked out</summary>
        <ul>
          <li>
            You are assumed to be on autopay and paperless billing, to pay by card, and to claim every credit a plan
            offers. &ldquo;Things to know&rdquo; says where that changes a plan&rsquo;s price.
          </li>
          <li>
            Each bill is one of your billing periods, used as it is. A plan that starts part-way through a period is
            priced with a whole first bill. For a plan longer than 12 months, your year of usage is repeated.
          </li>
          <li>
            Oncor&rsquo;s delivery charges on every bill: {money(delivery.fixed_dollars)} plus{" "}
            {delivery.per_kwh_cents}¢ per kWh. Taxes are not included.
          </li>
          <li>
            Only fixed-rate plans listed on Power to Choose for Oncor that are not time-of-use and not prepaid. A plan
            whose label could not be read or checked is left out.
          </li>
          <li>Green Mountain Energy plans are not included, because the links to their labels do not work.</li>
        </ul>
      </details>

      <PlanGrid plans={plans} />
    </section>
  );
}
