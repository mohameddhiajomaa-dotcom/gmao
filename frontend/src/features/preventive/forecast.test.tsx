import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const PLAN = "0193a1b2-0000-7000-8000-000000000d01";
const WO = "0193a1b2-0000-7000-8000-000000000d02";
const now = new Date();
const pad = (value: number) => String(value).padStart(2, "0");
const monthOf = (offset: number) => {
  const day = new Date(now.getFullYear(), now.getMonth() + offset, 1);
  return `${day.getFullYear()}-${pad(day.getMonth() + 1)}`;
};
const months = Array.from({ length: 12 }, (_value, index) => monthOf(index - 5));

const forecast = {
  start: `${months[0]}-01`,
  months,
  rows: [
    {
      plan: PLAN,
      code: "PM-PRS",
      name: "Visite mensuelle presse",
      site_code: "SFX",
      target_code: "PR-400",
      job_plan_code: "GM-PRS",
      status: "ACTIVE",
      occurrences: [
        {
          date: `${months[1]}-15`,
          status: "DONE",
          work_order: WO,
          work_order_code: "OT-2026-00010",
          done_on: `${months[1]}-16`,
        },
        {
          date: `${months[2]}-15`,
          status: "LATE",
          work_order: null,
          work_order_code: "",
          done_on: null,
        },
        {
          date: `${months[5]}-15`,
          status: "FORECAST",
          work_order: null,
          work_order_code: "",
          done_on: null,
        },
      ],
    },
  ],
  summary: { due: 5, done: 4, late: 1, skipped: 0, rate: 80 },
};

describe("prévisionnel", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/pm-plans/forecast/", () => HttpResponse.json(forecast)),
    );
  });

  it("affiche le tableau sur 12 mois et le taux de réalisation", async () => {
    renderWithRouter("/preventive/forecast");
    const table = await screen.findByRole("table", { name: "Prévisionnel" });
    expect(within(table).getAllByRole("columnheader")).toHaveLength(13);
    const row = within(table).getByRole("row", { name: /PM-PRS/ });
    expect(within(row).getByLabelText(/Réalisé/)).toBeInTheDocument();
    expect(within(row).getByLabelText(/En retard/)).toBeInTheDocument();
    expect(within(row).getByLabelText(/Projeté/)).toBeInTheDocument();
    expect(screen.getByText("80 %")).toBeInTheDocument();
  });

  it("montre les échéances du mois en vue calendrier", async () => {
    const { user } = renderWithRouter("/preventive/forecast");
    await user.click(await screen.findByRole("tab", { name: "Calendrier" }));
    const day = await screen.findByRole("gridcell", { name: /^15/ });
    expect(within(day).getByText(/PM-PRS/)).toBeInTheDocument();
  });

  it("ouvre l'échéancier d'un plan", async () => {
    server.use(
      http.get("*/api/v1/pm-plans/", () =>
        HttpResponse.json(
          page([
            {
              id: PLAN,
              site: SITE_SFX,
              site_code: "SFX",
              code: "PM-PRS",
              name: "Visite mensuelle presse",
              job_plan: "g",
              job_plan_code: "GM-PRS",
              job_plan_name: "Visite presse",
              asset: "m",
              location: null,
              route: null,
              target_code: "PR-400",
              target_name: "Presse 400 t",
              wo_type: "t",
              priority: 3,
              team: null,
              team_name: null,
              lead_time_days: 7,
              skip_if_open: true,
              status: "ACTIVE",
              last_completed_on: null,
              next_due_date: "2026-12-15",
              open_work_orders: 0,
              triggers: [],
            },
          ]),
        ),
      ),
      http.get("*/api/v1/pm-plans/:id/schedule/", () =>
        HttpResponse.json({
          next: ["2026-12-15", "2027-01-15", "2027-02-15", "2027-03-15", "2027-04-15"],
          history: [
            {
              id: WO,
              code: "OT-2026-00010",
              pm_due_date: "2026-11-15",
              base_state: "CLOSED",
              actual_end: "2026-11-16T10:00:00Z",
            },
          ],
        }),
      ),
    );
    const { user } = renderWithRouter("/preventive/plans");
    await user.click(await screen.findByRole("button", { name: "Échéancier · PM-PRS" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getAllByRole("listitem")).toHaveLength(6);
    expect(within(dialog).getByText("OT-2026-00010")).toBeInTheDocument();
  });
});
