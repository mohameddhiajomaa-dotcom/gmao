/** Nombre sans zéros inutiles (« 180.0000 » → « 180 »). */
export function num(value: string | number | null | undefined, language = "fr"): string {
  if (value === null || value === undefined || value === "") return "—";
  return new Intl.NumberFormat(language, { maximumFractionDigits: 4 }).format(Number(value));
}

export function tolerance(
  row: { min_value?: string | null; max_value?: string | null },
  language: string,
) {
  if (row.min_value == null && row.max_value == null) return "";
  return `${num(row.min_value, language)} – ${num(row.max_value, language)}`;
}
