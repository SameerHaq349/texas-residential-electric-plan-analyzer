// The grid's columns. One row is one plan; see PlanResult in api.ts.

import type { ColDef, ColGroupDef, ICellRendererParams, ValueFormatterParams } from "ag-grid-community";

import type { PlanResult } from "./api";
import { cents, day, money, yesNo } from "./format";
import type { Row } from "./rows";

type Column = ColDef<Row> | ColGroupDef<Row>;

const asMoney = (params: ValueFormatterParams<Row, number | null>) =>
  params.value == null ? "" : money(params.value);
const asCents = (params: ValueFormatterParams<Row, number | null>) =>
  params.value == null ? "" : cents(params.value);

const number: ColDef<Row> = { filter: "agNumberColumnFilter", type: "rightAligned" };
const text: ColDef<Row> = { filter: "agTextColumnFilter" };

/** The day each bill's period starts. It is the same for every plan, because every plan starts on the same day. */
export function billStarts(plans: PlanResult[]): string[] {
  const longest = plans.reduce((best, plan) => (plan.bills.length > best.length ? plan.bills : best), plans[0]?.bills ?? []);
  return longest.map((bill) => bill.period_start);
}

function Link({ value, colDef }: ICellRendererParams<Row, string | null>) {
  if (!value) return null;
  return (
    <a href={value} target="_blank" rel="noreferrer">
      {colDef?.headerName === "Sign up" ? "Sign up" : "View label"}
    </a>
  );
}

function ThingsToKnow({ data }: ICellRendererParams<Row>) {
  if (!data?.disclaimers.length) return null;
  return (
    <ul className="things-to-know">
      {data.disclaimers.map((line) => (
        <li key={line}>{line}</li>
      ))}
    </ul>
  );
}

export function columns(plans: PlanResult[]): Column[] {
  const bills: ColDef<Row>[] = billStarts(plans).map((start, index) => ({
    ...number,
    headerName: `Bill ${index + 1}`,
    headerTooltip: `Billing period starting ${day(start)}`,
    columnGroupShow: "open",
    valueGetter: (params) => params.data?.bills[index]?.cost_dollars ?? null,
    valueFormatter: asMoney,
    width: 110,
  }));

  return [
    {
      headerName: "Plan (click one to see each bill)",
      children: [
        {
          headerName: "",
          headerTooltip: "Click a plan to see each bill",
          valueGetter: (params) => (params.data?.billsOpen ? "▾" : "▸"),
          pinned: "left",
          sortable: false,
          filter: false,
          resizable: false,
          cellClass: "bills-arrow",
          width: 44,
        },
        { ...text, headerName: "Provider", field: "provider", pinned: "left", width: 190 },
        { ...text, headerName: "Plan", field: "plan_name", pinned: "left", width: 230 },
      ],
    },
    {
      headerName: "Your cost over the term (open to see each bill)",
      children: [
        { ...number, headerName: "Term (months)", field: "term_months", width: 140 },
        { ...number, headerName: "Total", field: "total_cost_dollars", valueFormatter: asMoney, width: 120 },
        {
          ...number,
          headerName: "Monthly average",
          field: "average_monthly_cost_dollars",
          valueFormatter: asMoney,
          sort: "asc",
          width: 175,
        },
        { ...number, headerName: "Your price per kWh", field: "average_price_cents", valueFormatter: asCents, width: 160 },
        ...bills,
      ],
    },
    {
      headerName: "Printed on the label, per kWh",
      children: [
        { ...number, headerName: "At 500 kWh", field: "printed_prices.kwh_500", valueFormatter: asCents, width: 120 },
        { ...number, headerName: "At 1,000 kWh", field: "printed_prices.kwh_1000", valueFormatter: asCents, width: 130 },
        { ...number, headerName: "At 2,000 kWh", field: "printed_prices.kwh_2000", valueFormatter: asCents, width: 130 },
      ],
    },
    {
      headerName: "Things to know",
      children: [
        {
          ...text,
          headerName: "About this plan's price",
          valueGetter: (params) => params.data?.disclaimers.join(" ") ?? "",
          cellRenderer: ThingsToKnow,
          wrapText: true,
          autoHeight: true,
          sortable: false,
          width: 460,
        },
        {
          ...text,
          headerName: "Requires autopay",
          valueGetter: (params) => (params.data ? yesNo(params.data.requires_autopay) : ""),
          width: 150,
        },
        {
          ...text,
          headerName: "Requires paperless",
          valueGetter: (params) => (params.data ? yesNo(params.data.requires_paperless) : ""),
          width: 160,
        },
        { ...text, headerName: "Cancellation fee ($)", field: "cancellation_fee", width: 190 },
        {
          ...number,
          headerName: "Renewable",
          field: "renewable_percent",
          valueFormatter: (params) => (params.value == null ? "" : `${params.value}%`),
          width: 120,
        },
      ],
    },
    {
      headerName: "Links",
      children: [
        { headerName: "Label", field: "efl_url", cellRenderer: Link, sortable: false, filter: false, width: 110 },
        { headerName: "Sign up", field: "enroll_url", cellRenderer: Link, sortable: false, filter: false, width: 100 },
      ],
    },
  ];
}
