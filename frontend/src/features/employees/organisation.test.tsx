import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { employee, TECH_ID } from "./fixtures";

const LEADER = "0193a1b2-0000-7000-8000-000000000e01";
const BILEL = "0193a1b2-0000-7000-8000-000000000e02";
const KARIM = "0193a1b2-0000-7000-8000-000000000e03";

const person = (id: string, full_name: string, readable = true) => ({
  id,
  full_name,
  employee_number: "M0000",
  readable,
});

const full = {
  site: { id: SITE_SFX, code: "SFX", name: "Usine de Sfax" },
  department: { id: "d1", name: "Service maintenance", head: person(KARIM, "Karim Trabelsi") },
  team: {
    id: "t1",
    name: "Mécanique",
    leader: person(LEADER, "Hichem Jlassi"),
    members: [person(TECH_ID, "Amine Ben Ali"), person(BILEL, "Bilel Haddad", false)],
  },
  manager: person(LEADER, "Hichem Jlassi"),
  reports: [],
  job_title: "Technicien",
  category: "TECHNICIAN",
  trades: [
    { name: "Mécanique", is_primary: true },
    { name: "Électricité", is_primary: false },
  ],
  calendar: { id: "c1", name: "Journée 5/7" },
  today: { kind: "SHIFT", shift_code: "J", start: "08:00:00", end: "16:00:00", absence_kind: null },
};

function serve(organisation: object) {
  server.use(
    http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
    http.get("*/api/v1/employees/:id/organisation/", () => HttpResponse.json(organisation)),
    http.get("*/api/v1/employees/:id/", () => HttpResponse.json(employee())),
    http.get("*/api/v1/employees/:id/history/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/departments/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/job-titles/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/trades/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
  );
}

async function openOrganisation() {
  const view = renderWithRouter(`/employees/${TECH_ID}`);
  await view.user.click(await screen.findByRole("tab", { name: "Organisation" }));
  return view;
}

describe("onglet Organisation de la fiche du personnel", () => {
  beforeEach(() => tokenStore.set("token"));

  it("montre l'équipe, le chef, le N+1 et le poste du jour", async () => {
    serve(full);
    await openOrganisation();
    const team = await screen.findByRole("region", { name: "Équipe" });
    expect(within(team).getByText(/Mécanique/)).toBeInTheDocument();
    expect(within(team).getByRole("link", { name: "Hichem Jlassi" })).toBeInTheDocument();
    expect(within(team).getByText("Bilel Haddad").closest("a")).toBeNull();
    const hierarchy = screen.getByRole("region", { name: "Hiérarchie" });
    expect(within(hierarchy).getByRole("link", { name: "Hichem Jlassi" })).toBeInTheDocument();
    const today = screen.getByRole("region", { name: "Aujourd'hui" });
    expect(today).toHaveTextContent("Journée 5/7");
    expect(today).toHaveTextContent("J · 08:00 – 16:00");
    expect(screen.getByRole("region", { name: "Métier" })).toHaveTextContent(
      "Mécanique (principal)",
    );
    expect(screen.getByRole("link", { name: "Voir dans l'organigramme" })).toHaveAttribute(
      "href",
      `/org-chart?focus=${TECH_ID}`,
    );
  });

  it("libelle les sections vides et l'absence du jour", async () => {
    serve({
      ...full,
      department: null,
      team: null,
      manager: null,
      calendar: null,
      today: { kind: "ABSENT", shift_code: null, start: null, end: null, absence_kind: "LEAVE" },
    });
    await openOrganisation();
    expect(await screen.findByText("Aucune équipe")).toBeInTheDocument();
    expect(screen.getByText("Aucun service")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Aujourd'hui" })).toHaveTextContent("Absent (Congé)");
  });
});

describe("organigramme centré sur une personne", () => {
  beforeEach(() => tokenStore.set("token"));

  it("met en évidence la personne demandée", async () => {
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/departments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/org-chart/", () =>
        HttpResponse.json([
          {
            id: LEADER,
            full_name: "Hichem Jlassi",
            job_title_name: "Chef d'équipe",
            team_name: "Mécanique",
            status: "ACTIVE",
            is_external: false,
            reports: [
              {
                id: TECH_ID,
                full_name: "Amine Ben Ali",
                job_title_name: "Technicien",
                team_name: "Mécanique",
                status: "ACTIVE",
                is_external: false,
                reports: [],
              },
            ],
          },
        ]),
      ),
    );
    renderWithRouter(`/org-chart?focus=${TECH_ID}`);
    const link = await screen.findByRole("link", { name: "Amine Ben Ali" });
    expect(link.closest("[aria-current]")).toHaveAttribute("aria-current", "true");
  });
});
