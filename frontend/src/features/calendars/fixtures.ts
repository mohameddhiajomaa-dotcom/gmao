import { SITE_SFX } from "@/test/fixtures";

export const TEAM_ID = "0193a1b2-0000-7000-8000-000000000e01";
export const CALENDAR_ID = "0193a1b2-0000-7000-8000-000000000e02";
export const EMPLOYEE_ID = "0193a1b2-0000-7000-8000-000000000e03";
export const WO_ID = "0193a1b2-0000-7000-8000-000000000e04";
export const OVERTIME_ID = "0193a1b2-0000-7000-8000-000000000e05";

export const shiftTypes = [
  {
    id: "s-j",
    site: SITE_SFX,
    site_code: "SFX",
    code: "J",
    label: "Journée",
    start_time: "08:00:00",
    end_time: "16:00:00",
    paid_hours: "8.00",
  },
  {
    id: "s-n",
    site: SITE_SFX,
    site_code: "SFX",
    code: "N",
    label: "Nuit",
    start_time: "21:00:00",
    end_time: "05:00:00",
    paid_hours: "8.00",
  },
];

export const calendar = {
  id: CALENDAR_ID,
  site: SITE_SFX,
  site_code: "SFX",
  name: "Nuits ELA",
  regime: "CUSTOM" as const,
  cycle_days: 3,
  pattern: ["N", "N", "OFF"],
};

export const preview = {
  days: ["2026-11-02", "2026-11-03", "2026-11-04"],
  rows: [{ target: "team", id: TEAM_ID, name: "Équipe électricité", codes: ["N", "N", "OFF"] }],
};

export const schedule = {
  has_calendar: true,
  days: [
    { day: "2026-11-02", hours: "8.00" },
    { day: "2026-11-03", hours: "0.00" },
    { day: "2026-11-04", hours: "0.00" },
  ],
  total: "8.00",
  slots: [
    {
      day: "2026-11-02",
      code: "J",
      starts_at: "2026-11-02T08:00:00+01:00",
      ends_at: "2026-11-02T16:00:00+01:00",
      hours: "8.00",
    },
  ],
  absences: [
    {
      id: "a1",
      employee: EMPLOYEE_ID,
      employee_name: "Amine Mansour",
      starts_at: "2026-11-03T00:00:00+01:00",
      ends_at: "2026-11-04T00:00:00+01:00",
      absence_type: "LEAVE",
      comment: "",
      to_reassign: [],
    },
  ],
  overtime: [
    {
      id: OVERTIME_ID,
      employee: EMPLOYEE_ID,
      employee_name: "Amine Mansour",
      starts_at: "2026-11-04T08:00:00+01:00",
      ends_at: "2026-11-04T12:00:00+01:00",
      reason: "Arrêt ligne",
      status: "PENDING",
      decided_by_name: null,
      decided_at: null,
    },
  ],
  holidays: [{ day: "2026-11-04", name: "Fête locale" }],
  on_call: [
    {
      id: "oc1",
      starts_at: "2026-11-02T08:00:00+01:00",
      ends_at: "2026-11-09T08:00:00+01:00",
      phone: "+216 74 401 107",
    },
  ],
};
