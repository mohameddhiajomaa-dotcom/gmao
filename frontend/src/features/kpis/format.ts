/** Mise en forme des indicateurs : « 97,7 h », « 98,0 % », « 1 234,500 TND », « — » si vide. */
export const EMPTY = "—";

function number(language: string, digits: number) {
  return new Intl.NumberFormat(language, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatHours(value: number | null | undefined, language: string): string {
  return value == null ? EMPTY : `${number(language, 1).format(value)} h`;
}

export function formatRatio(value: number | null | undefined, language: string): string {
  return value == null ? EMPTY : `${number(language, 1).format(value * 100)} %`;
}

export function formatAmount(value: string | number | null | undefined, language: string): string {
  return value == null ? EMPTY : number(language, 3).format(Number(value));
}

export function formatMoney(
  value: string | number | null | undefined,
  language: string,
  currency: string,
): string {
  return value == null ? EMPTY : `${formatAmount(value, language)} ${currency}`;
}

export function formatMonth(month: string, language: string): string {
  return new Intl.DateTimeFormat(language, { month: "short", year: "numeric" }).format(
    new Date(`${month}T00:00:00`),
  );
}
