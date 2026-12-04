import { expect, test } from "vitest";

import { billsRowHeight, gridRows, keepBillsUnderTheirPlan, type Row, rowId } from "./rows";
import { BUDGET, RELIANT } from "./sample";

test("each plan is one row until it is opened", () => {
  expect(gridRows([RELIANT, BUDGET], new Set())).toEqual([RELIANT, BUDGET]);
});

test("an opened plan gets a bills row straight below it", () => {
  const rows = gridRows([RELIANT, BUDGET], new Set([RELIANT.ptc_id]));
  expect(rows).toEqual([{ ...RELIANT, billsOpen: true }, { ...RELIANT, showsBills: true }, BUDGET]);
  expect(rows.map(rowId)).toEqual(["1", "1:bills", "2"]);
});

test("after a sort, a bills row is put back under its own plan", () => {
  const reliant = { data: RELIANT as Row };
  const reliantBills = { data: { ...RELIANT, showsBills: true } as Row };
  const budget = { data: BUDGET as Row };
  const nodes = [reliantBills, budget, reliant]; // as a sort with ties might leave them
  keepBillsUnderTheirPlan(nodes);
  expect(nodes).toEqual([budget, reliant, reliantBills]);
});

test("the bills row is as tall as its lines of six bills", () => {
  expect(billsRowHeight(3)).toBe(60 + 84);
  expect(billsRowHeight(12)).toBe(60 + 2 * 84);
  expect(billsRowHeight(13)).toBe(60 + 3 * 84);
  expect(billsRowHeight(60)).toBe(60 + 10 * 84);
});
