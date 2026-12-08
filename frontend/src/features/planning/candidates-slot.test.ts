import { describe, expect, it } from "vitest";
import { initialSlot } from "./slot";

describe("créneau proposé aux candidats (audit, défaut 139)", () => {
  it("reprend le jour et l'heure d'un dépôt dans la vue Semaine", () => {
    expect(initialSlot(new Date(2026, 10, 24, 9, 30))).toEqual({
      day: "2026-11-24",
      time: "09:30",
    });
  });
  it("propose 8 h aujourd'hui sans dépôt", () => {
    expect(initialSlot(undefined).time).toBe("08:00");
  });
});
