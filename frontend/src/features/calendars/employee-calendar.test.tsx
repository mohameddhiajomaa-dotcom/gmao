import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { EMPLOYEE_ID, OVERTIME_ID, schedule, WO_ID } from "./fixtures";

const employee = {
  id: EMPLOYEE_ID,
  site: SITE_SFX,
  site_code: "SFX",
  employee_number: "M0006",
  first_name: "Amine",
  last_name: "Mansour",
  full_name: "Amine Mansour",
  status: "ACTIVE",
  is_absent: false,
  contract_type: "PERMANENT",
  category: "TECHNICIAN",
  trades: [],
  is_external: false,
  updated_at: "2026-11-01T00:00:00Z",
};

describe("calendrier d'une personne", () => {
  let absencePosts: unknown[];
  let approved: string[];

  beforeEach(() => {
    absencePosts = [];
    approved = [];
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/:id/", () => HttpResponse.json(employee)),
      http.get("*/api/v1/employees/:id/schedule/", () => HttpResponse.json(schedule)),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([employee]))),
      http.post("*/api/v1/absences/", async ({ request }) => {
        const body = await request.json();
        absencePosts.push(body);
        return HttpResponse.json(
          {
            id: "a9",
            employee_name: "Amine Mansour",
            ...(body as object),
            to_reassign: [
              {
                assignment: "x",
                work_order: WO_ID,
                work_order_code: "OT-2026-00151",
                scheduled_start: "2026-11-20T08:00:00+01:00",
                scheduled_end: "2026-11-20T12:00:00+01:00",
              },
            ],
          },
          { status: 201 },
        );
      }),
      http.post("*/api/v1/overtime/:id/approve/", ({ params }) => {
        approved.push(String(params.id));
        return HttpResponse.json({ ...schedule.overtime[0], status: "APPROVED" });
      }),
    );
  });

  async function openTab() {
    const rendered = renderWithRouter(`/employees/${EMPLOYEE_ID}`);
    await rendered.user.click(await screen.findByRole("tab", { name: "Calendrier" }));
    return rendered;
  }

  it("affiche les postes, le férié, l'absence et les heures supplémentaires", async () => {
    await openTab();
    const table = await screen.findByRole("table", { name: "Calendrier du mois" });
    expect(within(table).getByText("J · 08:00–16:00")).toBeInTheDocument();
    expect(within(table).getByText("Congé")).toBeInTheDocument();
    expect(within(table).getByText("Fête locale")).toBeInTheDocument();
    expect(within(table).getByText(/Heures sup\. 08:00–12:00 · En attente/)).toBeInTheDocument();
    expect(screen.getByText("Total du mois : 8 h")).toBeInTheDocument();
    expect(within(table).getAllByText("Astreinte").length).toBeGreaterThan(0);
  });

  it("déclare une absence et liste les OT à réaffecter", async () => {
    const { user } = await openTab();
    await user.click(await screen.findByRole("button", { name: "Déclarer une absence" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Aucune information médicale")).toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Type"), "TRAINING");
    await user.type(within(dialog).getByLabelText("Du"), "2026-11-19");
    await user.type(within(dialog).getByLabelText("Au"), "2026-11-21");
    await user.click(within(dialog).getByRole("button", { name: "Déclarer" }));
    await waitFor(() => expect(absencePosts).toHaveLength(1));
    expect(absencePosts[0]).toMatchObject({ employee: EMPLOYEE_ID, absence_type: "TRAINING" });
    const body = absencePosts[0] as { starts_at: string; ends_at: string };
    expect(body.starts_at).toMatch(/^2026-11-19T00:00/);
    expect(body.ends_at).toMatch(/^2026-11-22T00:00/);
    const notice = await screen.findByRole("status", { name: "OT à réaffecter" });
    expect(within(notice).getByRole("link", { name: "OT-2026-00151" })).toHaveAttribute(
      "href",
      `/work-orders/${WO_ID}`,
    );
  });

  it("le responsable approuve des heures supplémentaires", async () => {
    const { user } = await openTab();
    await user.click(await screen.findByRole("button", { name: "Approuver" }));
    await waitFor(() => expect(approved).toEqual([OVERTIME_ID]));
  });

  it("signale l'absence de calendrier", async () => {
    server.use(
      http.get("*/api/v1/employees/:id/schedule/", () =>
        HttpResponse.json({
          ...schedule,
          has_calendar: false,
          slots: [],
          total: "0.00",
          absences: [],
          overtime: [],
          on_call: [],
        }),
      ),
    );
    await openTab();
    expect(await screen.findByText("Aucun calendrier de travail affecté.")).toBeInTheDocument();
  });

  it("la liste du personnel montre qui est absent", async () => {
    server.use(
      http.get("*/api/v1/employees/", () =>
        HttpResponse.json(page([{ ...employee, is_absent: true }])),
      ),
    );
    renderWithRouter("/employees");
    expect(await screen.findByText("Absent")).toBeInTheDocument();
  });
});
