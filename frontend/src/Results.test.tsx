import { render, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { RESULT } from "./fixture";
import { Results } from "./Results";

function show(result = RESULT) {
  return render(<Results result={result} onBack={vi.fn()} />);
}

function rows(table: HTMLElement): HTMLElement[] {
  // Only the plan rows: each plan's bill table has rows of its own.
  return Array.from(table.querySelectorAll<HTMLElement>(":scope > tbody > tr"));
}

test("says what was ranked", () => {
  show();
  expect(screen.getByText(/12 bills from Jan 1, 2027, using 13,495 kWh/)).toBeInTheDocument();
  expect(screen.getByText(/Plan data updated Dec 1, 2026/)).toBeInTheDocument();
});

test("ranked plans are listed in the order given, with the gap to the cheapest", () => {
  show();
  const [ranked] = screen.getAllByRole("table").filter((t) => within(t).queryByText("vs cheapest"));
  const [first, second] = rows(ranked);
  expect(first).toHaveClass("best");
  expect(first).toHaveTextContent("Cheap Power");
  expect(first).toHaveTextContent("$2,190.01");
  expect(first).toHaveTextContent("12.0¢");
  expect(first).toHaveTextContent("cheapest");
  expect(second).toHaveTextContent("Dear Power");
  expect(second).toHaveTextContent("24 mo");
  expect(second).toHaveTextContent("+$674.75");
  expect(second).not.toHaveClass("best");
});

test("shorter plans are a separate table with no comparison to the cheapest", () => {
  show();
  expect(screen.getByRole("heading", { name: "Plans shorter than 12 months" })).toBeInTheDocument();
  const shorter = screen.getAllByRole("table").find((t) => within(t).queryByText("Total for the term"))!;
  expect(rows(shorter)).toHaveLength(1);
  expect(shorter).toHaveTextContent("Short 3");
  expect(within(shorter).queryByText("vs cheapest")).toBeNull();
  expect(within(shorter).queryByText("cheapest")).toBeNull();
});

test("a plan name that looks like HTML is shown as text, not run", () => {
  const { container } = show();
  expect(screen.getByText("<script>alert(1)</script>")).toBeInTheDocument();
  expect(container.querySelector("script")).toBeNull();
});

test("each plan shows its bills, its rules with the label's words, and its warnings", () => {
  show();
  const first = screen.getAllByText("Bills and plan details")[0].closest("details")!;
  expect(first).toHaveTextContent("Dec 18 to Jan 19, 2026");
  expect(first).toHaveTextContent("1,210");
  expect(first).toHaveTextContent("$96.21");
  expect(first).toHaveTextContent("-$3.50");
  expect(first).toHaveTextContent("Energy charge: 9¢ per kWh");
  expect(first).toHaveTextContent("Label: “Energy Charge 9.0¢ per kWh”");
  expect(first).toHaveTextContent("Cancellation fee: $150");
  expect(first).toHaveTextContent("Renewable: 24%");
  expect(first).toHaveTextContent("Label dated: Nov 12, 2026");
  expect(screen.getByText(/Check the label before choosing: export prices differ/)).toHaveClass("warn");
});

test("the label link opens safely in a new tab, and is left out when there is none", () => {
  show();
  // The first ranked plan and the shorter plan have a link; the second ranked plan has none, and
  // must not get an empty one.
  const links = screen.getAllByText("Electricity Facts Label");
  expect(links).toHaveLength(2);
  expect(links[0]).toHaveAttribute("href", "https://example.com/efl.pdf");
  expect(links[0]).toHaveAttribute("rel", "noopener noreferrer");
  expect(links[0]).toHaveAttribute("target", "_blank");
});

test("missing details say so instead of showing nothing", () => {
  show();
  const second = screen.getAllByText("Bills and plan details")[1].closest("details")!;
  expect(second).toHaveTextContent("Cancellation fee: not stated on the label");
  expect(second).toHaveTextContent("Renewable: not stated");
  expect(second).toHaveTextContent("Label dated: not stated");
});

test("the assumptions say delivery charges come from each label, and how many plans are not shown", () => {
  show();
  expect(screen.getByText(
    /delivery charges are the ones printed on each plan's label \(most print \$4\.06 per bill \+ 6\.8673¢ per kWh\) and stay the same/,
  )).toBeInTheDocument();
  expect(screen.getByText(/6 plans from today's Power to Choose list could not be verified against their labels and are not shown/)).toBeInTheDocument();
});

test("one plan not shown is worded in the singular, and none is not mentioned", () => {
  const { unmount } = show({ ...RESULT, not_verified: 1 });
  expect(screen.getByText(/1 plan from today's Power to Choose list could not be verified against its label and is not shown/)).toBeInTheDocument();
  unmount();
  show({ ...RESULT, not_verified: 0 });
  expect(screen.queryByText(/could not be verified/)).toBeNull();
});

test("no plan long enough is said plainly", () => {
  show({ ...RESULT, months: 60, ranked: [] });
  expect(screen.getByText("No plan has a term of at least 60 months. Try a shorter timeframe.")).toBeInTheDocument();
});
