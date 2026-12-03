import type { Plan, RankResult } from "./api";
import { dollars, longDate, shortDate, wholeNumber } from "./format";

function PlanDetails({ plan }: { plan: Plan }) {
  return (
    <details>
      <summary>Bills and plan details</summary>
      <table>
        <thead>
          <tr>
            <th>Bill</th><th>Your usage period last year</th><th className="num">kWh</th><th className="num">Cost</th>
          </tr>
        </thead>
        <tbody>
          {plan.bills.map((bill, i) => (
            <tr key={i}>
              <td>{i + 1}</td>
              <td>{shortDate(bill.start)} to {longDate(bill.end)}</td>
              <td className="num">{wholeNumber(bill.kwh)}</td>
              <td className="num">{dollars(bill.cost)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <ul>
        {plan.rules.map((rule, i) => (
          <li key={i}>
            {rule.text}
            {rule.quote && <blockquote>Label: “{rule.quote}”</blockquote>}
          </li>
        ))}
      </ul>
      <p>
        Cancellation fee: {plan.cancellation_fee ?? "not stated on the label"}<br />
        Renewable: {plan.renewable_percentage !== null ? `${plan.renewable_percentage}%` : "not stated"}<br />
        Label dated: {plan.label_date ? longDate(plan.label_date) : "not stated"}<br />
        {plan.efl_url && (
          <a href={plan.efl_url} rel="noopener noreferrer" target="_blank">Electricity Facts Label</a>
        )}
      </p>
    </details>
  );
}

// `cheapest` is the lowest total in the table, or null for a table that isn't a ranking.
function PlanTable({ plans, totalHeading, cheapest }: { plans: Plan[]; totalHeading: string; cheapest: number | null }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th className="num">#</th><th>Plan</th><th className="num">Term</th>
            <th className="num">{totalHeading}</th><th className="num">Per month</th><th className="num">Per kWh</th>
            {cheapest !== null && <th className="num">vs cheapest</th>}
          </tr>
        </thead>
        <tbody>
          {plans.map((plan, i) => (
            <tr key={i} className={cheapest !== null && i === 0 ? "best" : undefined}>
              <td className="num">{i + 1}</td>
              <td>
                <strong>{plan.provider_name}</strong><br />{plan.plan_name}
                {plan.warnings.map((warning, w) => <div key={w} className="warn">⚠ {warning}</div>)}
                <PlanDetails plan={plan} />
              </td>
              <td className="num">{plan.term_months} mo</td>
              <td className="num"><strong>{dollars(plan.total_cost)}</strong></td>
              <td className="num">{dollars(plan.cost_per_month)}</td>
              <td className="num">{plan.cents_per_kwh !== null && `${plan.cents_per_kwh.toFixed(1)}¢`}</td>
              {cheapest !== null && (
                <td className="num">{i === 0 ? "cheapest" : `+${dollars(plan.total_cost - cheapest)}`}</td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Results({ result, onBack }: { result: RankResult; onBack: () => void }) {
  const { months, ranked, shorter, tdu_rate: rate, not_verified: notVerified } = result;
  const one = notVerified === 1;

  return (
    <>
      <p><button type="button" className="link" onClick={onBack}>← Change usage or timeframe</button></p>
      <h1>Plans ranked by what you would pay</h1>
      <p>
        {months} bill{months !== 1 && "s"} from {longDate(result.start)}, using {wholeNumber(result.total_kwh)} kWh
        from your usage last year. Plan data updated {longDate(result.updated)}.
      </p>

      {ranked.length > 0 ? (
        <PlanTable plans={ranked} totalHeading={`Total for ${months} mo`} cheapest={ranked[0].total_cost} />
      ) : (
        <p className="error">No plan has a term of at least {months} months. Try a shorter timeframe.</p>
      )}

      {shorter.length > 0 && (
        <>
          <h2>Plans shorter than {months} months</h2>
          <p className="muted">
            Not ranked above because they end before your timeframe does. Priced over their own term, lowest cost
            per kWh first (they cover different months, so totals and monthly costs don't compare).
          </p>
          <PlanTable plans={shorter} totalHeading="Total for the term" cheapest={null} />
        </>
      )}

      <h2>What these numbers assume</h2>
      <ul>
        <li>Your usage repeats last year's billing periods. Whole bills only.</li>
        <li>Autopay and paperless billing are on, and you claim every credit that has to be claimed.</li>
        <li>
          Oncor's delivery charges are the ones printed on each plan's label
          {rate && ` (most print ${dollars(rate.base_dollars)} per bill + ${rate.usage_cents}¢ per kWh)`} and
          stay the same for the whole timeframe.
        </li>
        <li>Not included: taxes, late fees, optional add-ons. They are the same for every plan or can't be predicted.</li>
        <li>Leaving a plan early can cost a cancellation fee and any credits not yet paid. The fee is waived if you move.</li>
        {notVerified > 0 && (
          <li>
            {notVerified} plan{!one && "s"} from today's Power to Choose list could not be verified against{" "}
            {one ? "its label" : "their labels"} and {one ? "is" : "are"} not shown.
          </li>
        )}
      </ul>
    </>
  );
}
