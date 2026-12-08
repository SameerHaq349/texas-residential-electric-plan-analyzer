// How values are shown. Dates arrive as YYYY-MM-DD and are never passed through a time zone.

export function money(dollars: number): string {
  return dollars.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export function cents(value: number): string {
  return `${value.toFixed(2)}¢`;
}

export function kwh(value: number): string {
  return `${Math.round(value).toLocaleString("en-US")} kWh`;
}

export function day(isoDate: string): string {
  const [year, month, dayOfMonth] = isoDate.split("-").map(Number);
  return new Date(year, month - 1, dayOfMonth).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

/** The current month, or the same month a number of years back, shown like "Dec 2026". */
export function monthAndYear(yearsBack = 0, now: Date = new Date()): string {
  return new Date(now.getFullYear() - yearsBack, now.getMonth(), 1).toLocaleDateString("en-US", {
    month: "short",
    year: "numeric",
  });
}

export function yesNo(value: boolean): string {
  return value ? "Yes" : "No";
}

/** Today in the shopper's own time zone, as YYYY-MM-DD. */
export function today(now: Date = new Date()): string {
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const dayOfMonth = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${dayOfMonth}`;
}
