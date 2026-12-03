import { useEffect, useState } from "react";

import { getStatus, rankPlans, type RankResult, type Status } from "./api";
import { todayIso } from "./format";
import { Results } from "./Results";
import { UsageForm } from "./UsageForm";

export function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [start, setStart] = useState(todayIso);
  const [months, setMonths] = useState("12");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<RankResult | null>(null);

  useEffect(() => {
    getStatus().then(setStatus).catch((e: Error) => setError(e.message));
  }, []);

  async function submit() {
    if (!file) {
      setError("Choose your Smart Meter Texas usage file.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setResult(await rankPlans(file, start, months));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {result ? (
        <Results result={result} onBack={() => setResult(null)} />
      ) : (
        <UsageForm
          status={status} file={file} start={start} months={months} error={error} busy={busy}
          onFile={setFile} onStart={setStart} onMonths={setMonths} onSubmit={submit}
        />
      )}
      <footer className="muted">
        Plans come from Power to Choose (powertochoose.org): fixed-rate plans in the Oncor area. Green Mountain
        Energy's plans are not included because its label links there do not open.{" "}
        Estimates only, worked out from each plan's Electricity Facts Label. Check the label before you sign up.
        Not affiliated with Power to Choose, the Public Utility Commission of Texas or any electricity provider.
      </footer>
    </>
  );
}
