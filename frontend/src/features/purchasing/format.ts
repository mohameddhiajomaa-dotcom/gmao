import { EMPTY } from "@/features/kpis/format";

/** Prix d'achat : 3 à 4 décimales et la devise (« 18,500 TND », « 4,2150 EUR »). */
export function formatPrice(
  value: string | number | null | undefined,
  language: string,
  currency: string,
): string {
  if (value == null || value === "") return EMPTY;
  const text = new Intl.NumberFormat(language, {
    minimumFractionDigits: 3,
    maximumFractionDigits: 4,
  }).format(Number(value));
  return currency ? `${text} ${currency}` : text;
}

/** Libellé d'une ligne de BC : code article et désignation, ou désignation libre. */
export function lineName(line: { item_code?: string | null; description?: string | null }): string {
  return line.item_code
    ? `${line.item_code} ${line.description ?? ""}`.trim()
    : (line.description ?? "");
}

/** Taux de 0 à 1 en pourcentage à une décimale (« 71,4 % ») ; « — » sans donnée. */
export function formatRate(value: number | null | undefined, language: string): string {
  if (value == null) return EMPTY;
  return new Intl.NumberFormat(language, {
    style: "percent",
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(value);
}

/** Couleur d'un taux de qualité : vert ≥ 95 %, ambre ≥ 80 %, rouge en dessous. */
export function rateTone(value: number | null | undefined): string {
  if (value == null) return "bg-muted text-muted-foreground";
  if (value >= 0.95) {
    return "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100";
  }
  if (value >= 0.8) return "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100";
  return "bg-destructive/10 text-destructive";
}

/** Note de 0 à 1 sur 100, à une décimale (« 92,5 »). */
export function formatScore(value: number, language: string): string {
  return new Intl.NumberFormat(language, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(value * 100);
}
