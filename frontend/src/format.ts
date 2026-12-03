export function dollars(value: number): string {
  const amount = Math.abs(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return value < 0 ? `-$${amount}` : `$${amount}`;
}

export function wholeNumber(value: number): string {
  return Math.round(value).toLocaleString("en-US");
}

// Dates arrive as "2026-01-20" or a full timestamp. A date with no time is built from its parts so
// that it shows as the same calendar day in every time zone.
function toDate(value: string): Date {
  const [year, month, day] = value.slice(0, 10).split("-").map(Number);
  return value.length === 10 ? new Date(year, month - 1, day) : new Date(value);
}

export function shortDate(value: string): string {
  return toDate(value).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export function longDate(value: string): string {
  return toDate(value).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export function todayIso(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}
