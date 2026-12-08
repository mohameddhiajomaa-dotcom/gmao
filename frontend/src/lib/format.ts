/** Montant en TND à trois décimales, au format de la langue (18,500). */
export function formatCost(value: string | number, language: string): string {
  return new Intl.NumberFormat(language, {
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  }).format(Number(value));
}

/** Date « AAAA-MM-JJ » de l'API au format court de la langue, sans décalage de fuseau. */
export function formatDay(value: string, language: string): string {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat(language, { dateStyle: "short" }).format(
    new Date(year, month - 1, day),
  );
}

/** Saisie d'un montant (« 24,5 » ou « 24.5 ») → chaîne décimale attendue par l'API. */
export function toDecimal(raw: string): string {
  return raw.replace(/\s/g, "").replace(",", ".");
}
