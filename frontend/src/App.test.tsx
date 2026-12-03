import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "./App";
import { RESULT } from "./fixture";

const STATUS = { plan_count: 144, updated: "2026-12-01T22:26:18.536000Z", max_months: 60 };
const SOURCE_NOTICE = /Plans come from Power to Choose \(powertochoose\.org\): fixed-rate plans in the Oncor area\. Green Mountain Energy's plans are not included because its label links there do not open\./;
const FILE = new File(["made-up usage"], "Smart_Meter_Texas_Export.csv");

function reply(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

// Answers /api/status with STATUS and /api/rank with whatever the test queues.
let rankReply: () => Promise<Response>;
const fetchMock = vi.fn(async (path: string, _init?: RequestInit) =>
  path === "/api/status" ? reply(STATUS) : rankReply(),
);

beforeEach(() => {
  rankReply = async () => reply(RESULT);
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

async function fillAndSubmit() {
  const user = userEvent.setup();
  render(<App />);
  await user.upload(screen.getByLabelText(/Your Smart Meter Texas usage/), FILE);
  const start = screen.getByLabelText("When would the new plan start?");
  await user.clear(start);
  await user.type(start, "2027-01-01");
  const months = screen.getByLabelText("How many months do you want to compare over?");
  await user.clear(months);
  await user.type(months, "18");
  await user.click(screen.getByRole("button", { name: "Rank plans" }));
  return user;
}

test("the form says how many plans are loaded and that the file is never saved", async () => {
  render(<App />);
  expect(await screen.findByText(/144 plans checked against their Electricity Facts Labels, last updated Dec 1, 2026/)).toBeInTheDocument();
  expect(screen.getByText(/read once to work out the ranking, and never saved/)).toBeInTheDocument();
  expect(screen.getByText(/Not affiliated with Power to Choose/)).toBeInTheDocument();
  expect(screen.getByText(SOURCE_NOTICE)).toBeInTheDocument();
});

test("the results screen also says where plans come from and that Green Mountain is not included", async () => {
  await fillAndSubmit();
  expect(await screen.findByRole("heading", { name: "Plans ranked by what you would pay" })).toBeInTheDocument();
  expect(screen.getByText(SOURCE_NOTICE)).toBeInTheDocument();
});

test("submitting sends the file, the start date and the months to the API, then shows the ranking", async () => {
  await fillAndSubmit();
  expect(await screen.findByRole("heading", { name: "Plans ranked by what you would pay" })).toBeInTheDocument();

  const [path, init] = fetchMock.mock.calls.find(([p]) => p === "/api/rank")!;
  expect(path).toBe("/api/rank");
  expect(init!.method).toBe("POST");
  const form = init!.body as FormData;
  expect((form.get("usage") as File).name).toBe("Smart_Meter_Texas_Export.csv");
  expect(form.get("start")).toBe("2027-01-01");
  expect(form.get("months")).toBe("18");
});

test("a refusal from the API is shown on the form in its own words", async () => {
  rankReply = async () => reply({ error: "The file has 11 billing periods; 12 are needed (a full year of usage)" }, 400);
  await fillAndSubmit();
  expect(await screen.findByRole("alert")).toHaveTextContent("The file has 11 billing periods; 12 are needed");
  expect(screen.getByRole("button", { name: "Rank plans" })).toBeEnabled();
});

test("an unreachable API is reported plainly", async () => {
  rankReply = async () => { throw new TypeError("Failed to fetch"); };
  await fillAndSubmit();
  expect(await screen.findByRole("alert")).toHaveTextContent("The plan service can't be reached right now");
});

test("going back keeps the file and timeframe so they can be changed", async () => {
  const user = await fillAndSubmit();
  await user.click(await screen.findByRole("button", { name: "← Change usage or timeframe" }));
  expect(screen.getByText("Using Smart_Meter_Texas_Export.csv")).toBeInTheDocument();
  expect(screen.getByLabelText("How many months do you want to compare over?")).toHaveValue(18);
  await user.click(screen.getByRole("button", { name: "Rank plans" }));
  await waitFor(() => expect(fetchMock.mock.calls.filter(([p]) => p === "/api/rank")).toHaveLength(2));
});

test("an empty database is said on the form", async () => {
  fetchMock.mockImplementationOnce(async () => reply({ plan_count: 0, updated: null, max_months: 60 }));
  render(<App />);
  expect(await screen.findByText(/There are no plans to rank yet/)).toBeInTheDocument();
});
