/** Données de test de la loi de Weibull (lot 29.2). */
import { SITE_SFX } from "@/test/fixtures";

export const PRESS_250 = "0193a1b2-0000-7000-8000-00000000b291";
export const ROBOTS = "0193a1b2-0000-7000-8000-00000000b292";
export const ANALYSIS = "0193a1b2-0000-7000-8000-00000000b293";
export const OTHER_ANALYSIS = "0193a1b2-0000-7000-8000-00000000b294";

export function analysisFixture(overrides: Record<string, unknown> = {}) {
  return {
    id: ANALYSIS,
    site: SITE_SFX,
    site_code: "SFX",
    asset: PRESS_250,
    asset_code: "PR-250",
    asset_name: "Presse 250 t",
    asset_class: null,
    asset_class_name: null,
    period_start: "2021-11-24",
    period_end: "2026-11-24",
    observed_from: "2025-05-13",
    method: "MLE",
    failure_count: 6,
    suspension_count: 1,
    beta: 1.3812,
    eta_hours: 824.31,
    r_squared: 0.8862,
    target_reliability: 0.9,
    recommended_interval_hours: 161.7,
    interval_days: 13.4,
    interpretation: "WEAR_OUT",
    mtbf_hours: 752.2,
    observed_mtbf_hours: 964.3,
    few_failures: true,
    points: [
      { t: 221.0, f: 0.0946 },
      { t: 289.0, f: 0.2297 },
      { t: 413.0, f: 0.3649 },
      { t: 585.0, f: 0.5 },
      { t: 891.0, f: 0.6351 },
      { t: 1977.0, f: 0.7703 },
    ],
    machines: ["PR-250"],
    created_by_name: "Karim Haddad",
    computed_at: "2026-11-24T08:00:00Z",
    ...overrides,
  };
}

export function robotsFixture() {
  return analysisFixture({
    id: OTHER_ANALYSIS,
    asset: null,
    asset_code: null,
    asset_name: null,
    asset_class: ROBOTS,
    asset_class_name: "Robot de soudure",
    failure_count: 6,
    suspension_count: 16,
    beta: 0.6112,
    eta_hours: 37702,
    r_squared: 0.857,
    recommended_interval_hours: null,
    interval_days: null,
    interpretation: "INFANT",
    mtbf_hours: 55760.9,
    observed_mtbf_hours: 9817.8,
    machines: ["RS-01", "RS-02", "RS-03"],
    computed_at: "2026-11-23T08:00:00Z",
  });
}
