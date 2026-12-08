/** Date et heure dans le fuseau de l'organisation (format court de la langue). */
export function formatTimestamp(value: string, language: string, timeZone: string): string {
  return new Intl.DateTimeFormat(language, {
    dateStyle: "short",
    timeStyle: "short",
    timeZone,
  }).format(new Date(value));
}
