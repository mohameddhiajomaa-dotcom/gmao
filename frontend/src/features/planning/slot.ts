function today(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

const pad = (value: number) => String(value).padStart(2, "0");

/** Jour et heure de départ du panneau : ceux du dépôt, sinon aujourd'hui à 8 h. */
export function initialSlot(start: Date | undefined): { day: string; time: string } {
  if (!start) return { day: today(), time: "08:00" };
  return {
    day: `${start.getFullYear()}-${pad(start.getMonth() + 1)}-${pad(start.getDate())}`,
    time: `${pad(start.getHours())}:${pad(start.getMinutes())}`,
  };
}
