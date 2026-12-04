// What opens below a plan when it is clicked: every bill of the term, with its billing period,
// the kWh used in it and what the bill comes to.

import type { ICellRendererParams } from "ag-grid-community";

import { day, kwh, money } from "./format";
import type { Row } from "./rows";

export function BillsDetail({ data }: ICellRendererParams<Row>) {
  if (!data) return null;
  return (
    <div className="bills-detail">
      <p className="bills-heading">
        {data.provider}, {data.plan_name}: each of the {data.bills.length} bills. Total{" "}
        {money(data.total_cost_dollars)}, monthly average {money(data.average_monthly_cost_dollars)}.
      </p>
      <ol className="bills">
        {data.bills.map((bill) => (
          <li key={bill.bill_number}>
            <span className="bill-number">Bill {bill.bill_number}</span>
            <span>
              {day(bill.period_start)} to {day(bill.period_end)}
            </span>
            <span>{kwh(bill.usage_kwh)}</span>
            <strong>{money(bill.cost_dollars)}</strong>
          </li>
        ))}
      </ol>
    </div>
  );
}
