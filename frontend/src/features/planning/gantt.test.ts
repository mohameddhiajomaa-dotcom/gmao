import { describe, expect, it } from "vitest";
import {
  assignmentLook,
  coverage,
  loadLevel,
  PRIORITY_COLORS,
  snapToShift,
  teamDays,
  teamLoad,
  timeWindow,
} from "./gantt";

const local = (day: string, time: string) => new Date(`${day}T${time}`);
const iso = (day: string, time: string) => local(day, time).toISOString();

describe("loadLevel", () => {
  it("applique les seuils 60 % et 75 %", () => {
    expect(loadLevel(0, 0)).toBe("none");
    expect(loadLevel(4, 8)).toBe("low");
    expect(loadLevel(4.8, 8)).toBe("low");
    expect(loadLevel(5.5, 8)).toBe("mid");
    expect(loadLevel(6, 8)).toBe("mid");
    expect(loadLevel(6.5, 8)).toBe("high");
    expect(loadLevel(2, 0)).toBe("high");
  });
});

describe("timeWindow", () => {
  it("garde 5 h – 23 h sans poste", () => {
    expect(timeWindow([])).toEqual({ slotMinTime: "05:00:00", slotMaxTime: "23:00:00" });
  });

  it("se cale sur le plus tôt et le plus tard des postes", () => {
    expect(
      timeWindow([
        { start: iso("2026-11-23", "07:00"), end: iso("2026-11-23", "15:00") },
        { start: iso("2026-11-24", "06:00"), end: iso("2026-11-24", "14:00") },
      ]),
    ).toEqual({ slotMinTime: "06:00:00", slotMaxTime: "15:00:00" });
    expect(
      timeWindow([{ start: iso("2026-11-23", "14:30"), end: iso("2026-11-23", "22:15") }]),
    ).toEqual({ slotMinTime: "14:00:00", slotMaxTime: "23:00:00" });
  });

  it("montre la journée entière avec un poste de nuit", () => {
    expect(
      timeWindow([{ start: iso("2026-11-23", "22:00"), end: iso("2026-11-24", "06:00") }]),
    ).toEqual({ slotMinTime: "00:00:00", slotMaxTime: "24:00:00" });
  });
});

describe("snapToShift", () => {
  const shifts = [
    { start: iso("2026-11-23", "06:00"), end: iso("2026-11-23", "14:00"), code: "M" },
    { start: iso("2026-11-24", "22:00"), end: iso("2026-11-25", "06:00"), code: "N" },
  ];

  it("ne change rien dans le poste", () => {
    const start = local("2026-11-23", "09:00");
    const end = local("2026-11-23", "11:00");
    expect(snapToShift(start, end, shifts)).toEqual({ start, end, code: null });
  });

  it("recale au début du poste du jour en gardant la durée", () => {
    const result = snapToShift(local("2026-11-23", "04:00"), local("2026-11-23", "07:00"), shifts);
    expect(result.start).toEqual(local("2026-11-23", "06:00"));
    expect(result.end).toEqual(local("2026-11-23", "09:00"));
    expect(result.code).toBe("M");
  });

  it("laisse tel quel un jour sans poste", () => {
    const start = local("2026-11-26", "08:00");
    const end = local("2026-11-26", "10:00");
    expect(snapToShift(start, end, shifts)).toEqual({ start, end, code: null });
  });

  it("garde une heure couverte par un poste de nuit commencé la veille", () => {
    const start = local("2026-11-25", "03:00");
    const end = local("2026-11-25", "05:00");
    expect(snapToShift(start, end, shifts)).toEqual({ start, end, code: null });
  });
});

describe("teamDays", () => {
  it("additionne la charge et la capacité des membres par jour", () => {
    const days = teamDays(
      [
        { id: "a", team: "mec" },
        { id: "b", team: "mec" },
        { id: "c", team: null },
      ],
      [
        { employee: "a", day: "2026-11-23", load: "3.00", capacity: "8.00" },
        { employee: "b", day: "2026-11-23", load: "5.50", capacity: "8.00" },
        { employee: "c", day: "2026-11-23", load: "2.00", capacity: "0.00" },
      ],
    );
    expect(days.get("mec")?.get("2026-11-23")).toEqual({ load: 8.5, capacity: 16 });
    expect(days.get("none")?.get("2026-11-23")).toEqual({ load: 2, capacity: 0 });
  });
});

describe("coverage", () => {
  it("donne la plage couverte par les postes d'un site", () => {
    expect(coverage([{ start_time: "07:00:00", end_time: "15:00:00" }])).toEqual({
      from: "07:00",
      to: "15:00",
      nextDay: false,
      hours: 8,
    });
    expect(
      coverage([
        { start_time: "06:00:00", end_time: "14:00:00" },
        { start_time: "14:00:00", end_time: "22:00:00" },
        { start_time: "22:00:00", end_time: "06:00:00" },
      ]),
    ).toEqual({ from: "06:00", to: "06:00", nextDay: true, hours: 24 });
    expect(coverage([])).toBeNull();
  });
});

describe("apparence du Gantt (refonte 2)", () => {
  it("priority stripes follow the colour code", () => {
    expect(PRIORITY_COLORS).toEqual({
      1: "#dc2626",
      2: "#ea580c",
      3: "#d97706",
      4: "#2563eb",
      5: "#6b7280",
    });
    const look = (priority: number) =>
      assignmentLook({ priority, to_reassign: false, check_result: "OK" }).stripe;
    expect([1, 2, 3, 4, 5].map(look)).toEqual(Object.values(PRIORITY_COLORS));
    expect(look(9)).toBe("#6b7280");
    expect(look(0)).toBe("#dc2626");
  });

  it("flags reassign and overridden assignments", () => {
    expect(assignmentLook({ priority: 2, to_reassign: true, check_result: "OVERRIDDEN" })).toEqual({
      stripe: "#ea580c",
      reassign: true,
      overridden: true,
    });
    expect(assignmentLook({ priority: 2, to_reassign: false, check_result: null })).toMatchObject({
      reassign: false,
      overridden: false,
    });
  });

  it("computes the team load ratio and level", () => {
    expect(teamLoad(12, 48)).toEqual({
      load: 12,
      capacity: 48,
      ratio: 0.25,
      percent: 25,
      level: "low",
    });
    expect(teamLoad(40, 48).level).toBe("high");
    expect(teamLoad(60, 48)).toMatchObject({ ratio: 1, percent: 125, level: "high" });
    expect(teamLoad(6, 0)).toMatchObject({ ratio: 1, percent: 100, level: "high" });
    expect(teamLoad(0, 0)).toMatchObject({ ratio: 0, percent: 0, level: "none" });
  });
});
