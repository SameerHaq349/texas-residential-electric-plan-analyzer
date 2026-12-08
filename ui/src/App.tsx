import { type FormEvent, useState } from "react";

import { calculate, type CalculationResponse } from "./api";
import { day, kwh, money, monthAndYear, today } from "./format";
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

      <ReportInstructions />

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

/** How to get the report from Smart Meter Texas. Open at first; closing it leaves a link that opens it again. */
function ReportInstructions() {
  const [open, setOpen] = useState(true);
  if (!open) {
    return (
      <p className="instructions-closed">
        <button type="button" className="link-button" onClick={() => setOpen(true)}>
          How to get your Smart Meter Texas report
        </button>
      </p>
    );
  }
  return (
    <aside className="instructions">
      <button type="button" className="close-button" aria-label="Close" onClick={() => setOpen(false)}>
        ×
      </button>
      <h2>How to get your Smart Meter Texas report</h2>
      <ol>
        <li>
          Create an account on{" "}
          <a href="https://www.smartmetertexas.com/" target="_blank" rel="noreferrer">
            smartmetertexas.com
          </a>
          . It asks for three things:
          <ul>
            <li>
              Your ESIID, the number for your home&rsquo;s electric connection. Look it up from your address at{" "}
              <a href="https://www.energybot.com/esid-lookup.html" target="_blank" rel="noreferrer">
                https://www.energybot.com/esid-lookup.html
              </a>
              .
            </li>
            <li>
              Your meter number. It is printed on the front of your electric meter, the device that measures how much
              electricity your home uses. For a house, the meter is usually on the side of the house. For an apartment,
              it is in a shared meter room. The number is usually on your electricity bill too.
            </li>
            <li>
              Your retail electricity provider. This is just the company that bills you for your electricity, for
              example Reliant.
            </li>
          </ul>
        </li>
        <li>
          Sign in and go to{" "}
          <a href="https://www.smartmetertexas.com/dashboard/" target="_blank" rel="noreferrer">
            https://www.smartmetertexas.com/dashboard/
          </a>
          .
        </li>
        <li>Set Report Type to &ldquo;Monthly Billing Information&rdquo;.</li>
        <li>
          Set the start and end dates to cover the past 12 months. For example, start date {monthAndYear(1)} and end
          date {monthAndYear()}.
        </li>
        <li>Click &ldquo;Submit Update&rdquo;.</li>
        <li>Click &ldquo;Export My Report&rdquo; to generate a file called MonthlyData.csv.</li>
      </ol>
    </aside>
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
