import { expect, test } from "vitest";

import { cents, day, kwh, money, today, yesNo } from "./format";

test("money, cents and kWh are shown the way a bill shows them", () => {
  expect(money(1074.66)).toBe("$1,074.66");
  expect(money(80.4)).toBe("$80.40");
  expect(cents(12.6)).toBe("12.60¢");
  expect(kwh(18700)).toBe("18,700 kWh");
});

test("a date is shown as written, whatever the time zone", () => {
  expect(day("2026-12-05")).toBe("Dec 5, 2026");
  expect(day("2027-01-01")).toBe("Jan 1, 2027");
});

test("today is the shopper's own date", () => {
  expect(today(new Date(2026, 11, 4, 23, 30))).toBe("2026-12-04");
  expect(today(new Date(2027, 0, 9, 0, 5))).toBe("2027-01-09");
});

test("yes and no", () => {
  expect(yesNo(true)).toBe("Yes");
  expect(yesNo(false)).toBe("No");
});
