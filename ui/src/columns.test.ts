import type { ColDef, ColGroupDef } from "ag-grid-community";
import { expect, test } from "vitest";

import type { PlanResult } from "./api";
import type { Row } from "./rows";
import { billStarts, columns } from "./columns";
import { BUDGET, RELIANT } from "./sample";

type Group = ColGroupDef<Row>;
type Column = ColDef<Row>;

const groups = columns([RELIANT, BUDGET]) as Group[];
const all = groups.flatMap((group) => group.children as Column[]);
const named = (headerName: string) => all.find((column) => column.headerName === headerName)!;

/** What a column shows for a plan, using the column's own getter and formatter. */
function shown(column: Column, plan: PlanResult): unknown {
  const getter = column.valueGetter as ((params: { data: PlanResult }) => unknown) | undefined;
  const path = column.field as string | undefined;
  const value = getter
    ? getter({ data: plan })
    : path!.split(".").reduce<unknown>((at, key) => (at as Record<string, unknown>)[key], plan);
  const formatter = column.valueFormatter as ((params: { value: unknown }) => string) | undefined;
  return formatter ? formatter({ value }) : value;
}

test("there is one column for each bill of the longest term", () => {
  expect(billStarts([RELIANT, BUDGET])).toEqual(["2026-12-05", "2027-01-05", "2027-02-05"]);
  const bills = all.filter((column) => column.headerName?.startsWith("Bill "));
  expect(bills.map((column) => column.headerName)).toEqual(["Bill 1", "Bill 2", "Bill 3"]);
  expect(bills.every((column) => column.columnGroupShow === "open")).toBe(true); // hidden until the group is opened
  expect(bills[0].headerTooltip).toBe("Billing period starting Dec 5, 2026");
});

test("a bill column shows that bill's cost, and nothing for a plan with a shorter term", () => {
  expect(shown(named("Bill 3"), BUDGET)).toBe("$151.56");
  expect(shown(named("Bill 3"), RELIANT)).toBe("");
});

test("the calculated columns are formatted as money and cents", () => {
  expect(shown(named("Total"), RELIANT)).toBe("$172.78");
  expect(shown(named("Monthly average"), RELIANT)).toBe("$86.39");
  expect(shown(named("Your price per kWh"), RELIANT)).toBe("13.29¢");
  expect(shown(named("Your price per kWh"), BUDGET)).toBe(""); // no kWh used, so no price
  expect(shown(named("At 1,000 kWh"), RELIANT)).toBe("12.80¢");
});

test("the plans open sorted by monthly average, lowest first", () => {
  expect(all.filter((column) => column.sort).map((column) => [column.headerName, column.sort])).toEqual([
    ["Monthly average", "asc"],
  ]);
});

test("requirements are yes or no, and an empty value shows nothing", () => {
  expect(shown(named("Requires paperless"), BUDGET)).toBe("Yes");
  expect(shown(named("Requires autopay"), BUDGET)).toBe("No");
  expect(shown(named("Renewable"), RELIANT)).toBe("22.5%");
  expect(shown(named("Renewable"), BUDGET)).toBe("");
});

test("every column can be sorted and filtered except the links, and the notes cannot be sorted", () => {
  expect(named("Label").filter).toBe(false);
  expect(named("Sign up").sortable).toBe(false);
  expect(named("About this plan's price").sortable).toBe(false);
  expect(shown(named("About this plan's price"), BUDGET)).toContain("earned on 0 of your 3 bills");
  const others = all.filter((column) => !["", "Label", "Sign up"].includes(column.headerName!));
  expect(others.every((column) => typeof column.filter === "string")).toBe(true);
});

test("the first column shows whether a plan's bills are open", () => {
  expect(shown(named(""), RELIANT)).toBe("▸");
  expect(shown(named(""), { ...RELIANT, billsOpen: true } as Row)).toBe("▾");
});
