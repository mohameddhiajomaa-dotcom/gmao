/** Heures affichées « 9 h », « 1,5 h » ; zéro (ou valeur illisible) donne `empty`. */
export function formatHours(value: string | number | null | undefined, empty = "0 h"): string {
  const number = Number(value);
  return Number.isFinite(number) && number !== 0
    ? `${number.toLocaleString("fr", { maximumFractionDigits: 2 })} h`
    : empty;
}

/** Valeur numérique sûre (0 pour une chaîne vide ou illisible). */
export function toHours(value: string | number | null | undefined): number {
  const number = Number(value);
  return Number.isFinite(number) ? number : 0;
}

/** Plage d'une semaine (lundi « AAAA-MM-JJ ») : « 23 – 29 nov. 2026 », « 30 nov. – 6 déc. 2026 »,
 *  « 28 déc. 2026 – 3 janv. 2027 ». */
export function weekRange(monday: string, language: string): string {
  const start = new Date(`${monday}T12:00:00`);
  const end = new Date(start);
  end.setDate(start.getDate() + 6);
  const full: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" };
  const last = end.toLocaleDateString(language, full);
  if (start.getFullYear() !== end.getFullYear()) {
    return `${start.toLocaleDateString(language, full)} – ${last}`;
  }
  if (start.getMonth() !== end.getMonth()) {
    return `${start.toLocaleDateString(language, { day: "numeric", month: "short" })} – ${last}`;
  }
  return `${start.getDate()} – ${last}`;
}
