import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const WO = "0193a1b2-0000-7000-8000-000000000f21";

const space = {
  employee: {
    id: "0193a1b2-0000-7000-8000-000000000f22",
    full_name: "Amine Mansour",
    employee_number: "M0006",
    job_title_name: "Technicien",
    team_name: "Mécanique",
    site_code: "SFX",
  },
  work_orders: [
    {
      id: WO,
      code: "OT-2026-00042",
      title: "Fuite vérin",
      status_label: "En cours",
      priority: "2",
    },
  ],
  assignments: [],
  on_call: [{ starts_at: "2026-11-27T16:00:00Z", ends_at: "2026-11-28T06:00:00Z" }],
  week: {
    week_start: "2026-11-16",
    hours: "12.00",
    capacity: "40.00",
    timesheet_status: null,
    last_week_status: "VALIDATED",
  },
  skills: [{ skill_name: "Hydraulique", level: 3 }],
  certifications: [],
  trainings: [{ title: "SST", starts_on: "2026-07-25", status: "DONE", result: "PASSED" }],
  ppe: [{ label: "Gants de protection", size: "9", renewal_due_on: "2026-12-10" }],
};

describe("Mon espace (lot 24.3)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/timesheets/week/", () => new HttpResponse(null, { status: 404 })),
    );
  });

  it("montre mes OT, mes heures, mes compétences, formations et EPI, sans coût", async () => {
    server.use(http.get("*/api/v1/me/space/", () => HttpResponse.json(space)));
    renderWithRouter("/me");
    const orders = await screen.findByRole("region", { name: "Mes OT ouverts" });
    expect(within(orders).getByRole("link", { name: "OT-2026-00042" })).toBeVisible();
    expect(screen.getByRole("region", { name: "Mes heures" })).toHaveTextContent(
      "12 h pointées pour 40 h de poste",
    );
    expect(screen.getByRole("region", { name: "Mes heures" })).toHaveTextContent(
      "Semaine dernière : Validée",
    );
    expect(screen.getByRole("region", { name: "Mes compétences" })).toHaveTextContent(
      "Hydraulique · niveau 3",
    );
    expect(screen.getByRole("region", { name: "Mes formations" })).toHaveTextContent("Réussie");
    expect(screen.getByRole("region", { name: "Mes EPI" })).toHaveTextContent(
      "Gants de protection (9)",
    );
    expect(screen.queryByText(/TND/)).toBeNull();
  });

  it("compte sans fiche : un message, rien d'autre", async () => {
    server.use(
      http.get("*/api/v1/me/space/", () =>
        HttpResponse.json({ ...space, employee: null, work_orders: [], week: null }),
      ),
    );
    renderWithRouter("/me");
    expect(await screen.findByText(/Aucune fiche du personnel n'est liée/)).toBeVisible();
    expect(screen.queryByRole("region", { name: "Mes OT ouverts" })).toBeNull();
  });
});
