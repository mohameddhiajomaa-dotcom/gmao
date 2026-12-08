/** Données de test de la santé des machines (lot 28.2). */
export const PRESS = "0193a1b2-0000-7000-8000-00000000f281";
export const COMPRESSOR = "0193a1b2-0000-7000-8000-00000000f282";
export const LATHE = "0193a1b2-0000-7000-8000-00000000f283";

export function machineFixture(overrides: Record<string, unknown> = {}) {
  return {
    id: PRESS,
    code: "PR-400",
    name: "Presse 400 t",
    site_code: "SFX",
    criticality: "A",
    score: 32,
    band: "CRITICAL",
    previous_score: 55,
    ...overrides,
  };
}

export function healthFixture(overrides: Record<string, unknown> = {}) {
  return {
    asset: machineFixture({ score: 42, band: "WATCH", previous_score: 61 }),
    score: 42,
    band: "WATCH",
    weights: { measurements: 30, failures: 30, backlog: 20, wear: 20 },
    components: {
      measurements: {
        present: true,
        score: 50,
        alarm: [],
        warning: ["VIB-1"],
        normal: 2,
        stale: ["TEMP-9"],
      },
      failures: { present: true, count: 2, score: 70 },
      backlog: { present: true, open_correctives: 1, overdue_others: 1, score: 70 },
      wear: {
        present: true,
        score: 64,
        age_pct: 40,
        components_pct: 32,
        tracked_components: 3,
        most_worn: { code: "PR-400-VER", name: "Vérin principal", pct: 81 },
      },
      caps: ["WARNING"],
    },
    method_version: "1",
    history: [
      { day: "2026-06-01", score: 71 },
      { day: "2026-09-01", score: 61 },
      { day: "2026-11-22", score: 42 },
    ],
    ...overrides,
  };
}

/** Matrice : 2 machines A à traiter, 1 B à surveiller, 1 C (criticité vide) en bon état. */
export const matrixFixture = {
  cells: ["A", "B", "C"].flatMap((criticality) =>
    ["CRITICAL", "WATCH", "GOOD"].map((band) => ({
      criticality,
      band,
      count:
        criticality === "A" && band === "CRITICAL"
          ? 2
          : (criticality === "B" && band === "WATCH") || (criticality === "C" && band === "GOOD")
            ? 1
            : 0,
      priority:
        (criticality === "A" && band !== "GOOD") || (criticality === "B" && band === "CRITICAL"),
    })),
  ),
  machines: [
    machineFixture(),
    machineFixture({ id: COMPRESSOR, code: "CP-01", name: "Compresseur 1", score: 36 }),
    machineFixture({
      id: LATHE,
      code: "TR-12",
      name: "Tour 12",
      criticality: "B",
      score: 58,
      band: "WATCH",
      previous_score: null,
    }),
    machineFixture({
      id: "0193a1b2-0000-7000-8000-00000000f284",
      code: "CV-03",
      name: "Convoyeur 3",
      criticality: "",
      score: 88,
      band: "GOOD",
      previous_score: 90,
    }),
  ],
};
