import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import "@/lib/i18n";
import type { WeekView } from "./api";
import { weekRange } from "./hours";
import { WeekBars, WeekTiles } from "./WeekVisuals";

type Week = WeekView["week"];

const WEEK = "2026-11-23";

function day(offset: number, extra: Partial<Week["days"][number]> = {}) {
  const date = new Date(`${WEEK}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + offset);
  return {
    day: date.toISOString().slice(0, 10),
    entries: [],
    other: [],
    total: "0.00",
    capacity: offset < 5 ? "8.00" : "0.00",
    excess: "0.00",
    ...extra,
  } as Week["days"][number];
}

function week(extra: Partial<Week> = {}): Week {
  return {
    week_start: WEEK,
    days: [
      day(0, {
        entries: [{ work_order: "wo", code: "OT-2026-00042", title: "Fuite", hours: "9.00" }],
        other: [{ id: "l1", kind: "MEETING", hours: "1.50", comment: "" }],
        total: "10.50",
        excess: "2.50",
      } as Partial<Week["days"][number]>),
      ...[1, 2, 3, 4, 5, 6].map((offset) => day(offset)),
    ],
    wo_hours: "9.00",
    other_hours: "1.50",
    total: "10.50",
    capacity: "40.00",
    has_calendar: true,
    excess: "1.00",
    approved_overtime: "0.00",
    uncovered: "1.00",
    running_timer: false,
    ...extra,
  } as Week;
}

const tile = (label: string) => screen.getByText(label).parentElement as HTMLElement;

describe("visuels de la semaine (refonte 3)", () => {
  it("sums the week in four tiles", () => {
    render(<WeekTiles week={week()} />);
    expect(tile("Sur OT")).toHaveTextContent("9 h");
    expect(tile("Hors OT")).toHaveTextContent("1,5 h");
    expect(tile("Poste")).toHaveTextContent("40 h");
    expect(tile("Au-delà du poste")).toHaveTextContent("1 h");
    expect(within(tile("Au-delà du poste")).getByText("1 h")).toHaveClass("text-amber-700");
    expect(within(tile("Sur OT")).getByText("9 h")).not.toHaveClass("text-amber-700");
  });

  it("draws one bar per day against the shift", () => {
    render(<WeekBars days={week().days} />);
    const list = screen.getByRole("list", { name: "Heures par jour" });
    const days = within(list).getAllByRole("listitem");
    expect(days).toHaveLength(7);
    expect(days[0]).toHaveAttribute("aria-label", "lun. 23/11 : 10,5 h pointées, poste 8 h");
    expect(days[0].querySelector("[data-part='wo']")).toBeInTheDocument();
    expect(days[0].querySelector("[data-part='other']")).toBeInTheDocument();
    expect(days[0].querySelector("[data-part='shift']")).toBeInTheDocument();
    expect(days[5]).toHaveAttribute("data-off", "true");
    expect(days[1]).toHaveAttribute("data-off", "false");
  });

  it("shows zeros for an empty week, never NaN", () => {
    const empty = week({
      days: [0, 1, 2, 3, 4, 5, 6].map((offset) => day(offset, { capacity: "0.00" })),
      wo_hours: "0.00",
      other_hours: "0.00",
      total: "0.00",
      capacity: "0.00",
      excess: "0.00",
      uncovered: "0.00",
      has_calendar: false,
    });
    const tiles = render(<WeekTiles week={empty} />);
    const bars = render(<WeekBars days={empty.days} />);
    const inTiles = (label: string) =>
      within(tiles.container).getByText(label).parentElement as HTMLElement;
    expect(inTiles("Sur OT")).toHaveTextContent("0 h");
    expect(inTiles("Poste")).toHaveTextContent("0 h");
    for (const container of [tiles.container, bars.container]) {
      expect(container.innerHTML).not.toContain("NaN");
    }
  });

  it("writes the week as a date range", () => {
    expect(weekRange("2026-11-23", "fr")).toBe("23 – 29 nov. 2026");
    expect(weekRange("2026-11-30", "fr")).toBe("30 nov. – 6 déc. 2026");
    expect(weekRange("2026-12-28", "fr")).toBe("28 déc. 2026 – 3 janv. 2027");
  });
});
