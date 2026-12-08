import { render, screen } from "@testing-library/react";
import type { ICellRendererParams } from "ag-grid-community";
import { expect, test } from "vitest";

import { BillsDetail } from "./BillsDetail";
import type { Row } from "./rows";
import { BUDGET } from "./sample";

test("the bills row lists every bill with its period, kWh and cost", () => {
  render(<BillsDetail {...({ data: { ...BUDGET, showsBills: true } } as ICellRendererParams<Row>)} />);

  expect(screen.getByText(/each of the 3 bills/)).toHaveTextContent(
    "Budget Power, Prime 12: each of the 3 bills. Total $399.36, monthly average $133.12.",
  );
  const bills = screen.getAllByRole("listitem");
  expect(bills).toHaveLength(3);
  expect(bills[0]).toHaveTextContent("Bill 1");
  expect(bills[0]).toHaveTextContent("Dec 5, 2026 to Jan 5, 2027");
  expect(bills[0]).toHaveTextContent("600 kWh");
  expect(bills[0]).toHaveTextContent("$114.68");
  expect(bills[2]).toHaveTextContent("$151.56");
});
