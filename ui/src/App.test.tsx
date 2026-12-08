import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";
import type { PlanResult } from "./api";
import { RESPONSE } from "./sample";

// The real grid needs a browser's layout to draw rows. Here a plain list stands in for it, so these
// tests cover the page around the grid: the form, the request, the summary and the messages.
vi.mock("./PlanGrid", () => ({
  PlanGrid: ({ plans }: { plans: PlanResult[] }) => (
    <ul aria-label="plans">
      {plans.map((plan) => (
        <li key={plan.ptc_id}>{plan.plan_name}</li>
      ))}
    </ul>
  ),
}));

afterEach(() => vi.unstubAllGlobals());

const REPORT = new File(["ESIID,Start date,End date,Actual kWh"], "report.csv", { type: "text/csv" });

function answerWith(status: number, body: unknown) {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

async function upload(file: File = REPORT) {
  const user = userEvent.setup();
  await user.upload(screen.getByLabelText(/Smart Meter Texas report/), file);
  await user.click(screen.getByRole("button", { name: "Compare plans" }));
}

test("the file and the start date are sent, and the plans and the summary are shown", async () => {
  const fetch = answerWith(200, RESPONSE);
  render(<App />);
  await upload();

  const [url, request] = fetch.mock.calls[0];
  expect(url).toBe("/calculate");
  expect(request.method).toBe("POST");
  expect(request.body.get("usage_file").name).toBe("report.csv");
  expect(request.body.get("start_date")).toMatch(/^\d{4}-\d{2}-\d{2}$/);

  expect(await screen.findByText("Prime 12")).toBeInTheDocument();
  expect(screen.getByText("Reliant Power On 7 plan")).toBeInTheDocument();
  const summary = screen.getByText(/priced on your 2 billing periods/);
  expect(summary).toHaveTextContent("2 plans priced on your 2 billing periods, Nov 5, 2025 to Nov 5, 2026 (18,700 kWh)");
  expect(summary).toHaveTextContent("for a plan starting Dec 15, 2026");
});

test("the page says what was assumed, and that Green Mountain is not included", async () => {
  answerWith(200, RESPONSE);
  render(<App />);
  await upload();

  const results = await screen.findByRole("region", { name: "Results" });
  expect(results).toHaveTextContent("on autopay and paperless billing, to pay by card, and to claim every credit");
  expect(results).toHaveTextContent("$4.06 plus 6.8673¢ per kWh");
  expect(results).toHaveTextContent("Green Mountain Energy plans are not included");
});

test("the steps for getting the report show at first, can be closed, and can be opened again", async () => {
  render(<App />);
  const user = userEvent.setup();

  const heading = screen.getByRole("heading", { name: "How to get your Smart Meter Texas report" });
  expect(heading).toBeInTheDocument();
  // Six steps, and three things under the first one that the account asks for.
  expect(screen.getAllByRole("listitem")).toHaveLength(9);
  expect(screen.getByRole("link", { name: "https://www.energybot.com/esid-lookup.html" })).toHaveAttribute(
    "href",
    "https://www.energybot.com/esid-lookup.html",
  );
  expect(screen.getByText(/Your meter number/)).toHaveTextContent(
    "printed on the front of your electric meter, the device that measures how much electricity your home uses",
  );
  expect(screen.getByText(/Your meter number/)).toHaveTextContent(
    "For a house, the meter is usually on the side of the house. For an apartment, it is in a shared meter room.",
  );
  expect(screen.getByText(/Your retail electricity provider/)).toHaveTextContent("the company that bills you");
  expect(screen.getByRole("link", { name: "https://www.smartmetertexas.com/dashboard/" })).toHaveAttribute(
    "href",
    "https://www.smartmetertexas.com/dashboard/",
  );
  expect(screen.getByText(/Export My Report/)).toHaveTextContent("MonthlyData.csv");

  await user.click(screen.getByRole("button", { name: "Close" }));
  expect(heading).not.toBeInTheDocument();
  expect(screen.queryByText(/Export My Report/)).not.toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "How to get your Smart Meter Texas report" }));
  expect(screen.getByText(/Export My Report/)).toBeInTheDocument();
});

test("a file the API cannot use shows the API's own message", async () => {
  answerWith(400, { detail: "This version only covers homes served by Oncor. The meter in this report is not an Oncor meter." });
  render(<App />);
  await upload();

  expect(await screen.findByRole("alert")).toHaveTextContent("This version only covers homes served by Oncor.");
  expect(screen.queryByRole("region", { name: "Results" })).not.toBeInTheDocument();
});

test("nothing is sent until a file is chosen", async () => {
  const fetch = answerWith(200, RESPONSE);
  render(<App />);
  await userEvent.setup().click(screen.getByRole("button", { name: "Compare plans" }));

  expect(screen.getByRole("alert")).toHaveTextContent("Choose your Smart Meter Texas report first.");
  expect(fetch).not.toHaveBeenCalled();
});

test("an API that cannot be reached is said plainly", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  render(<App />);
  await upload();

  expect(await screen.findByRole("alert")).toHaveTextContent("The calculation service could not be reached.");
});
