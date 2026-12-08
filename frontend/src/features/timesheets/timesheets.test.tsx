import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const SHEET = "0193a1b2-0000-7000-8000-000000000f11";
const PERSON = "0193a1b2-0000-7000-8000-000000000f12";
const WO = "0193a1b2-0000-7000-8000-000000000f13";
const WEEK = "2026-11-09";

function day(offset: number, extra: Record<string, unknown> = {}) {
  const date = new Date(2026, 10, 9 + offset);
  const iso = `2026-11-${String(date.getDate()).padStart(2, "0")}`;
  return {
    day: iso,
    entries: [],
    other: [],
    total: "0.00",
    capacity: offset < 5 ? "8.00" : "0.00",
    excess: "0.00",
    ...extra,
  };
}

function sheet(status: string, extra: Record<string, unknown> = {}) {
  return {
    id: SHEET,
    employee: PERSON,
    employee_name: "Amine Mansour",
    employee_number: "M0006",
    team_name: "Mécanique",
    week_start: WEEK,
    status,
    total_hours: "47.00",
    overtime_hours: "7.00",
    submitted_at: "2026-11-13T15:00:00Z",
    validated_by_name: null,
    validated_at: null,
    comment: "",
    ...extra,
  };
}

function view(timesheet: unknown, rights: Record<string, boolean>) {
  return {
    employee: PERSON,
    employee_name: "Amine Mansour",
    timesheet,
    week: {
      week_start: WEEK,
      days: [
        day(0, {
          entries: [{ work_order: WO, code: "OT-2026-00042", title: "Fuite", hours: "9.00" }],
          total: "9.00",
          excess: "1.00",
        }),
        ...[1, 2, 3, 4, 5, 6].map((offset) => day(offset)),
      ],
      wo_hours: "9.00",
      other_hours: "0.00",
      total: "9.00",
      capacity: "40.00",
      has_calendar: true,
      excess: "1.00",
      approved_overtime: "0.00",
      uncovered: "1.00",
      running_timer: false,
    },
    can_fill: false,
    can_validate: false,
    can_reopen: false,
    ...rights,
  };
}

function capture(path: string, reply: () => object, status = 200) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      const text = await request.text();
      calls.push(text ? JSON.parse(text) : null);
      return HttpResponse.json(reply(), { status });
    }),
  );
  return calls;
}

describe("feuilles de temps (lot 24.2)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/timesheets/", () => HttpResponse.json(page([sheet("SUBMITTED")]))),
    );
  });

  it("ajoute du temps hors OT puis soumet sa semaine", async () => {
    server.use(
      http.get("*/api/v1/timesheets/week/", () =>
        HttpResponse.json(view(null, { can_fill: true })),
      ),
    );
    const opened = capture("timesheets/open/", () => sheet("DRAFT"));
    const lines = capture(
      "timesheets/:id/lines/",
      () => ({ id: "x", day: WEEK, kind: "MEETING", hours: "1.50", comment: "" }),
      201,
    );
    const submitted = capture("timesheets/:id/submit/", () => sheet("SUBMITTED"));
    const { user } = renderWithRouter("/timesheets");
    const table = await screen.findByRole("table", { name: "Semaine" });
    expect(within(table).getByRole("link", { name: "OT-2026-00042" })).toBeVisible();
    expect(screen.getByText(/non couvertes : 1 h/)).toBeVisible();
    await user.type(screen.getByLabelText("Heures"), "1.5");
    await user.click(screen.getByRole("button", { name: "Ajouter" }));
    await waitFor(() => expect(lines).toHaveLength(1));
    expect(opened).toEqual([{ week: WEEK }]);
    expect(lines[0]).toMatchObject({ day: WEEK, kind: "MEETING", hours: "1.5" });
    await user.click(screen.getByRole("button", { name: "Soumettre" }));
    await waitFor(() => expect(submitted).toHaveLength(1));
  });

  it("le valideur refuse une feuille avec un motif", async () => {
    server.use(
      http.get("*/api/v1/timesheets/week/", () =>
        HttpResponse.json(view(sheet("SUBMITTED"), { can_validate: true })),
      ),
    );
    const rejected = capture("timesheets/:id/reject/", () => sheet("REJECTED"));
    const { user } = renderWithRouter("/timesheets");
    await user.click(await screen.findByRole("tab", { name: "À valider" }));
    const list = await screen.findByRole("list", { name: "À valider" });
    const card = within(list).getByRole("listitem");
    expect(card).toHaveTextContent("Mécanique");
    expect(card).toHaveTextContent("47 h");
    expect(card).toHaveTextContent("7 h au-delà du poste");
    await user.click(within(card).getByRole("button", { name: "Amine Mansour" }));
    const dialog = await screen.findByRole("dialog");
    const refuse = await within(dialog).findByRole("button", { name: "Refuser" });
    expect(refuse).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Motif du refus"), "Lundi : 8 h, pas 9");
    await user.click(refuse);
    await waitFor(() => expect(rejected).toEqual([{ comment: "Lundi : 8 h, pas 9" }]));
  });
});
