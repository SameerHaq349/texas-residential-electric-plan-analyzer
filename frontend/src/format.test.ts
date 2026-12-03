import { expect, test } from "vitest";

import { dollars, longDate, shortDate, wholeNumber } from "./format";

test("dollars shows cents, thousands separators and a leading minus", () => {
  expect(dollars(2190.008)).toBe("$2,190.01");
  expect(dollars(-3.5)).toBe("-$3.50");
  expect(dollars(0)).toBe("$0.00");
});

test("a date with no time shows as that calendar day, whatever the time zone", () => {
  expect(shortDate("2026-01-01")).toBe("Jan 1");
  expect(longDate("2026-12-31")).toBe("Dec 31, 2026");
});

test("kWh are shown as whole numbers", () => {
  expect(wholeNumber(13495.4)).toBe("13,495");
});
