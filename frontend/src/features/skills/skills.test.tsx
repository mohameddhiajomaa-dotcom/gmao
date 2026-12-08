import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { machine, MACHINE_ID, pressFamily } from "@/features/assets/fixtures";

const AMINE = "0193a1b2-0000-7000-8000-000000000f01";
const HYD = "0193a1b2-0000-7000-8000-000000000f02";
const SOU = "0193a1b2-0000-7000-8000-000000000f03";
const MACHINE = "0193a1b2-0000-7000-8000-000000000f04";
const TECH_TITLE = "0193a1b2-0000-7000-8000-000000000f05";

const matrix = {
  skills: [
    { id: HYD, code: "HYD", name: "Hydraulique", trade_code: "MEC", is_critical: false },
    { id: SOU, code: "SOU", name: "Soudure TIG", trade_code: "MEC", is_critical: true },
  ],
  rows: [
    {
      employee: {
        id: AMINE,
        full_name: "Amine Mansour",
        employee_number: "M0006",
        team_name: "Équipe mécanique",
        job_title_name: "Technicien",
      },
      cells: [
        { skill: HYD, level: 2, target: 3 },
        { skill: SOU, level: 4, target: null },
      ],
    },
  ],
};

const qualification = {
  id: "q1",
  employee: AMINE,
  employee_name: "Amine Mansour",
  asset: MACHINE,
  asset_code: "PR-400",
  asset_name: "Presse 400 t",
  level: "AUTHORIZED",
  trained_on: "2026-03-02",
  authorized_by_name: "Karim Trabelsi",
  valid_until: null,
};

describe("compétences", () => {
  let levels: unknown[];

  beforeEach(() => {
    levels = [];
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/skills/matrix/", () => HttpResponse.json(matrix)),
      http.get("*/api/v1/skills/single-holder/", () =>
        HttpResponse.json([
          {
            skill: matrix.skills[1],
            holders: [{ id: AMINE, full_name: "Amine Mansour" }],
          },
        ]),
      ),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/trades/", () => HttpResponse.json(page([]))),
      http.put("*/api/v1/employee-skills/set/", async ({ request }) => {
        const body = (await request.json()) as object;
        levels.push(body);
        return HttpResponse.json({ id: "es1", ...body });
      }),
      http.get("*/api/v1/assets/:id/qualifications/", () => HttpResponse.json([qualification])),
    );
  });

  it("affiche la matrice, la cible et la compétence critique à risque", async () => {
    renderWithRouter("/skills");
    const table = await screen.findByRole("table", { name: "Matrice de polyvalence" });
    const row = within(table).getByRole("row", { name: /Amine Mansour/ });
    expect(
      within(row).getByRole("button", { name: "Amine Mansour · Hydraulique : 2 (cible 3)" }),
    ).toBeInTheDocument();
    const risk = screen.getByRole("region", { name: "Compétences critiques à risque" });
    expect(within(risk).getByText(/Soudure TIG/)).toBeInTheDocument();
    expect(within(risk).getByText(/Amine Mansour/)).toBeInTheDocument();
  });

  it("évalue un niveau depuis la matrice", async () => {
    const { user } = renderWithRouter("/skills");
    await user.click(
      await screen.findByRole("button", { name: "Amine Mansour · Hydraulique : 2 (cible 3)" }),
    );
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Niveau"), "3");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(levels).toEqual([{ employee: AMINE, skill: HYD, level: 3 }]));
  });

  it("le technicien lit la matrice sans évaluer", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/skills");
    const table = await screen.findByRole("table", { name: "Matrice de polyvalence" });
    expect(within(table).queryByRole("button")).toBeNull();
    expect(within(table).getAllByText("2").length).toBeGreaterThan(0);
  });

  it("la fiche machine liste les intervenants formés", async () => {
    server.use(
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Intervenants formés" }));
    const list = await screen.findByRole("table", { name: "Intervenants formés" });
    expect(within(list).getByText("Amine Mansour")).toBeInTheDocument();
    expect(within(list).getByText("Autorisé")).toBeInTheDocument();
  });

  it("la fiche personnel montre les compétences et les machines", async () => {
    server.use(
      http.get("*/api/v1/employees/:id/", () =>
        HttpResponse.json({
          id: AMINE,
          site: SITE_SFX,
          site_code: "SFX",
          employee_number: "M0006",
          first_name: "Amine",
          last_name: "Mansour",
          full_name: "Amine Mansour",
          job_title: TECH_TITLE,
          status: "ACTIVE",
          is_absent: false,
          trades: [],
          is_external: false,
          updated_at: "2026-11-01T00:00:00Z",
        }),
      ),
      http.get("*/api/v1/employee-skills/", () =>
        HttpResponse.json(
          page([
            {
              id: "es1",
              employee: AMINE,
              skill: HYD,
              skill_code: "HYD",
              skill_name: "Hydraulique",
              level: 2,
              assessed_on: "2026-10-01",
              assessed_by_name: "Karim Trabelsi",
            },
          ]),
        ),
      ),
      http.get("*/api/v1/target-skill-levels/", () =>
        HttpResponse.json(
          page([
            {
              id: "t1",
              job_title: TECH_TITLE,
              job_title_name: "Technicien",
              skill: HYD,
              skill_code: "HYD",
              target_level: 3,
            },
          ]),
        ),
      ),
      http.get("*/api/v1/skills/", () =>
        HttpResponse.json(page(matrix.skills.map((skill) => ({ ...skill, trade: null })))),
      ),
      http.get("*/api/v1/machine-qualifications/", () => HttpResponse.json(page([qualification]))),
    );
    const { user } = renderWithRouter(`/employees/${AMINE}`);
    await user.click(await screen.findByRole("tab", { name: "Compétences" }));
    const levelsTable = await screen.findByRole("table", { name: "Niveaux de compétence" });
    const hyd = within(levelsTable).getByRole("row", { name: /Hydraulique/ });
    expect(within(hyd).getByText("Écart 1")).toBeInTheDocument();
    const machines = screen.getByRole("table", { name: "Machines" });
    expect(within(machines).getByText(/PR-400/)).toBeInTheDocument();
  });
});
