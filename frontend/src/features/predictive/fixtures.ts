/** Données de test du prédictif (lot 29.1). */
import { PRESS } from "@/features/health/fixtures";

export const VIB = "0193a1b2-0000-7000-8000-00000000a291";
export const TEMP = "0193a1b2-0000-7000-8000-00000000a292";
export const PRESSURE = "0193a1b2-0000-7000-8000-00000000a293";
export const AMP = "0193a1b2-0000-7000-8000-00000000a294";
export { PRESS };

function days(count: number, anomalous: number) {
  const start = new Date("2026-09-26T12:00:00Z");
  return Array.from({ length: count }, (_, index) => {
    const day = new Date(start);
    day.setUTCDate(start.getUTCDate() + index);
    return {
      day: day.toISOString().slice(0, 10),
      mean: 2.4 + index * 0.05,
      score: index >= count - anomalous ? 0.71 : 0.45,
      is_anomaly: index >= count - anomalous,
    };
  });
}

const EMPTY_RUL = {
  status: "NOT_COMPUTED",
  day: null,
  days: null,
  low: null,
  high: null,
  threshold: null,
  model: null,
  r2: null,
};

function point(id: string, code: string, name: string, unit: string, alarmHigh: string | null) {
  return { id, code, name, unit, asset_code: "PR-400", alarm_low: null, alarm_high: alarmHigh };
}

export function predictionsFixture(overrides: Record<string, unknown> = {}) {
  return {
    computed_at: "2026-11-24T04:30:00Z",
    summary: {
      points: 4,
      anomalous_points: 1,
      shortest_rul: {
        point: TEMP,
        code: "TEMP-1",
        status: "ESTIMATED",
        days: 17.6,
        low: 12.2,
        high: 27.4,
      },
    },
    points: [
      {
        point: point(VIB, "VIB-1", "Vibration palier moteur", "mm/s", "7.1000"),
        anomaly: {
          status: "ANOMALY",
          since: "2026-11-10",
          recent: 6,
          score: 0.71,
          threshold: 0.6,
          train_from: "2026-04-28",
          train_to: "2026-10-25",
          train_days: 180,
        },
        rul: {
          ...EMPTY_RUL,
          status: "ESTIMATED",
          day: "2026-11-24",
          days: 312.4,
          low: 201.5,
          high: null,
          threshold: 7.1,
          model: "LINEAR",
          r2: 0.62,
        },
        series: days(60, 12),
        projection: [
          { day: "2026-11-04", value: 5.2 },
          { day: "2026-11-24", value: 5.6 },
          { day: "2027-10-02", value: 7.1 },
        ],
      },
      {
        point: point(TEMP, "TEMP-1", "Température huile hydraulique", "°C", "70.0000"),
        anomaly: {
          status: "NORMAL",
          since: null,
          recent: 1,
          score: 0.48,
          threshold: 0.6,
          train_from: "2026-04-28",
          train_to: "2026-10-25",
          train_days: 180,
        },
        rul: {
          ...EMPTY_RUL,
          status: "ESTIMATED",
          day: "2026-11-24",
          days: 17.6,
          low: 12.2,
          high: 27.4,
          threshold: 70,
          model: "EXPONENTIAL",
          r2: 0.81,
        },
        series: days(60, 0),
        projection: [],
      },
      {
        point: point(PRESSURE, "PRESS-1", "Pression hydraulique", "bar", "190.0000"),
        anomaly: {
          status: "INSUFFICIENT_DATA",
          since: null,
          recent: 0,
          score: null,
          threshold: null,
          train_from: null,
          train_to: null,
          train_days: 12,
        },
        rul: {
          ...EMPTY_RUL,
          status: "REACHED",
          day: "2026-11-24",
          days: 0,
          low: 0,
          high: 0,
          threshold: 190,
        },
        series: [],
        projection: [],
      },
      {
        point: point(AMP, "AMP-1", "Courant moteur", "A", null),
        anomaly: {
          status: "NOT_COMPUTED",
          since: null,
          recent: 0,
          score: null,
          threshold: null,
          train_from: null,
          train_to: null,
          train_days: 0,
        },
        rul: { ...EMPTY_RUL, status: "NO_THRESHOLD" },
        series: [],
        projection: [],
      },
    ],
    ...overrides,
  };
}
