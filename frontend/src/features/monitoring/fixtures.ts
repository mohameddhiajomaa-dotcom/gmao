import { SITE_SFX } from "@/test/fixtures";

/** Données de test de la surveillance (lot 27.1). */
export const MACHINE = "0193a1b2-0000-7000-8000-00000000f201";
export const POINT = "0193a1b2-0000-7000-8000-00000000f202";
export const POINT_2 = "0193a1b2-0000-7000-8000-00000000f203";
export const ALERT = "0193a1b2-0000-7000-8000-00000000f204";
export const VIB = "0193a1b2-0000-7000-8000-00000000f205";
export const MM_S = "0193a1b2-0000-7000-8000-00000000f206";
export const REQUEST = "0193a1b2-0000-7000-8000-00000000f207";

export function pointFixture(overrides: Record<string, unknown> = {}) {
  return {
    id: POINT,
    asset: MACHINE,
    asset_code: "PR-250",
    asset_name: "Presse hydraulique 250 t",
    site: SITE_SFX,
    code: "VIB-1",
    name: "Vibration palier moteur",
    measure_type: VIB,
    measure_type_label: "Vibration",
    unit: MM_S,
    unit_code: "mm/s",
    alarm_low: null,
    warning_low: null,
    warning_high: "4.5000",
    alarm_high: "7.1000",
    alarm_action: "ALERT_AND_WR",
    external_tag: "",
    is_active: true,
    last_value: "8.2000",
    last_status: "ALARM",
    last_measured_at: "2026-11-22T07:00:00Z",
    open_alert: { id: ALERT, level: "ALARM", status: "OPEN" },
    ...overrides,
  };
}

export const seriesFixture = {
  bucket: "day",
  unit: "mm/s",
  thresholds: { alarm_low: null, warning_low: null, warning_high: "4.5000", alarm_high: "7.1000" },
  points: [
    { at: "2026-11-20T00:00:00Z", avg: "3.1000", min: "2.9000", max: "3.4000", status: "NORMAL" },
    { at: "2026-11-21T00:00:00Z", avg: "5.2000", min: "4.1000", max: "6.0000", status: "WARNING" },
    { at: "2026-11-22T00:00:00Z", avg: "8.2000", min: "8.2000", max: "8.2000", status: "ALARM" },
  ],
};

export function alertFixture(overrides: Record<string, unknown> = {}) {
  return {
    id: ALERT,
    site: SITE_SFX,
    point: POINT,
    point_code: "VIB-1",
    point_name: "Vibration palier moteur",
    asset: MACHINE,
    asset_code: "PR-250",
    asset_name: "Presse hydraulique 250 t",
    unit_code: "mm/s",
    level: "ALARM",
    status: "OPEN",
    raised_at: "2026-11-22T06:00:00Z",
    raised_value: "7.5000",
    peak_value: "8.2000",
    last_value: "8.2000",
    escalated_at: "2026-11-22T06:00:00Z",
    cleared_at: null,
    work_request: REQUEST,
    work_request_code: "DI-2026-00099",
    request_note: "",
    acknowledged_by_name: null,
    acknowledged_at: null,
    closed_by_name: null,
    closed_at: null,
    close_comment: "",
    ...overrides,
  };
}
