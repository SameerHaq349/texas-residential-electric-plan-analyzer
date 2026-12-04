// The grid's rows. A plan is one row. When the shopper clicks a plan, a second row is added straight
// below it that spans the whole grid and shows each bill of the term.

import type { PlanResult } from "./api";

export type Row = PlanResult & {
  billsOpen?: true; // on a plan's row: its bills are showing below it
  showsBills?: true; // on the row below a plan: this is the row that shows the bills
};

/** One row per plan, and a bills row below each plan the shopper has opened. */
export function gridRows(plans: PlanResult[], open: ReadonlySet<string>): Row[] {
  return plans.flatMap((plan): Row[] =>
    open.has(plan.ptc_id) ? [{ ...plan, billsOpen: true }, { ...plan, showsBills: true }] : [plan],
  );
}

export function rowId(row: Row): string {
  return row.showsBills ? `${row.ptc_id}:bills` : row.ptc_id;
}

/**
 * After the grid sorts, put every bills row back under its own plan. A bills row carries its plan's
 * values, so it sorts next to the plan and passes the same filters, but a tie could separate them.
 * The grid asks for the list to be changed in place.
 */
export function keepBillsUnderTheirPlan(nodes: { data?: Row }[]): void {
  const billsRows = new Map(nodes.filter((node) => node.data?.showsBills).map((node) => [node.data!.ptc_id, node]));
  const planRows = nodes.filter((node) => !node.data?.showsBills);
  nodes.length = 0;
  for (const node of planRows) {
    nodes.push(node);
    const bills = node.data && billsRows.get(node.data.ptc_id);
    if (bills) nodes.push(bills);
  }
}

// The bills are laid out as boxes, six to a line. The grid has to be told a row's height up front.
export const BILLS_PER_LINE = 6;
const BILL_BOX_HEIGHT = 84; // one box and the gap under it, in pixels
const BILLS_ROW_EXTRA_HEIGHT = 60; // the heading and the space around the boxes

export function billsRowHeight(billCount: number): number {
  return BILLS_ROW_EXTRA_HEIGHT + Math.ceil(billCount / BILLS_PER_LINE) * BILL_BOX_HEIGHT;
}
