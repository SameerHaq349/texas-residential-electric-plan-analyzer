import type { FormEvent } from "react";

import type { Status } from "./api";
import { longDate } from "./format";

interface Props {
  status: Status | null;
  file: File | null;
  start: string;
  months: string;
  error: string | null;
  busy: boolean;
  onFile: (file: File | null) => void;
  onStart: (value: string) => void;
  onMonths: (value: string) => void;
  onSubmit: () => void;
}

export function UsageForm({ status, file, start, months, error, busy, onFile, onStart, onMonths, onSubmit }: Props) {
  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <>
      <h1>Which electricity plan costs you the least?</h1>
      <p className="muted">
        Prices every Oncor fixed-rate plan against your own month-by-month usage, not the advertised rate.
      </p>

      {error && <p className="error" role="alert">{error}</p>}

      {status && status.plan_count > 0 && status.updated && (
        <p>
          {status.plan_count} plans checked against their Electricity Facts Labels, last updated{" "}
          {longDate(status.updated)}.
        </p>
      )}
      {status && status.plan_count === 0 && (
        <p className="error">There are no plans to rank yet. Try again after the next daily update.</p>
      )}

      <form onSubmit={submit}>
        <label htmlFor="usage">
          Your Smart Meter Texas usage (the monthly billing export, at least 12 billing periods)
        </label>
        <input
          type="file" id="usage" accept=".xlsx,.csv" required={!file}
          onChange={(event) => onFile(event.target.files?.[0] ?? null)}
        />
        {file && <div className="muted">Using {file.name}</div>}

        <label htmlFor="start">When would the new plan start?</label>
        <input type="date" id="start" value={start} required onChange={(event) => onStart(event.target.value)} />

        <label htmlFor="months">How many months do you want to compare over?</label>
        <input
          type="number" id="months" min={1} max={status?.max_months ?? 60} value={months} required
          onChange={(event) => onMonths(event.target.value)}
        />

        <div>
          <button type="submit" disabled={busy}>{busy ? "Ranking…" : "Rank plans"}</button>
        </div>
      </form>

      <p className="muted">
        Your file is sent over an encrypted connection, read once to work out the ranking, and never saved.
      </p>
    </>
  );
}
