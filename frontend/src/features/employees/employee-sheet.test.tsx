import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Employee } from "./api";
import { CHIEF_ID, ELE_ID, employee, MEC_ID, TEAM_ID, TECH_ID, TECH_TITLE_ID } from "./fixtures";

const USER_ID = "0193a1b2-0000-7000-8000-0000000000c1";
const DEPT_ID = "0193a1b2-0000-7000-8000-000000000d51";

describe("fiche du personnel", () => {
  let current: Employee;
  let patches: unknown[];
  let statusCalls: string[];
  let links: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    current = employee({ department: DEPT_ID, department_name: "Maintenance" });
    patches = [];
    statusCalls = [];
    links = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/me/", () => new HttpResponse(null, { status: 404 })),
      http.get("*/api/v1/employees/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/:id/", () => HttpResponse.json(current)),
      http.patch("*/api/v1/employees/:id/", async ({ request }) => {
        const body = (await request.json()) as Partial<Employee>;
        patches.push(body);
        current = { ...current, work_phone: body.work_phone ?? current.work_phone };
        return HttpResponse.json(current);
      }),
      http.post("*/api/v1/employees/:id/deactivate/", () => {
        statusCalls.push("deactivate");
        current = { ...current, status: "INACTIVE" };
        return HttpResponse.json(current);
      }),
      http.post("*/api/v1/employees/:id/link-user/", async ({ request }) => {
        const body = (await request.json()) as { user: string | null };
        links.push(body);
        current = { ...current, user: body.user, user_email: "a.benali@demo.tn" };
        return HttpResponse.json(current);
      }),
      http.delete("*/api/v1/employees/:id/", () =>
        HttpResponse.json(
          {
            type: "business_rule",
            code: "has_history",
            detail: "Cette personne a un historique : désactivez-la.",
            errors: {},
          },
          { status: 409 },
        ),
      ),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/users/", () =>
        HttpResponse.json(
          page([
            {
              id: USER_ID,
              email: "a.benali@demo.tn",
              first_name: "Amine",
              last_name: "Ben Ali",
              full_name: "Amine Ben Ali",
            },
          ]),
        ),
      ),
      http.get("*/api/v1/teams/", () =>
        HttpResponse.json(
          page([{ id: TEAM_ID, code: "EQ-MEC", name: "Équipe mécanique", site: SITE_SFX }]),
        ),
      ),
      http.get("*/api/v1/departments/", () =>
        HttpResponse.json(page([{ id: DEPT_ID, code: "MAINT", name: "Maintenance" }])),
      ),
      http.get("*/api/v1/job-titles/", () =>
        HttpResponse.json(
          page([{ id: TECH_TITLE_ID, code: "TECH", name: "Technicien de maintenance" }]),
        ),
      ),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(
          page([
            { id: MEC_ID, code: "MEC", name: "Mécanique" },
            { id: ELE_ID, code: "ELE", name: "Électricité" },
          ]),
        ),
      ),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
    );
  });

  function header() {
    return screen.findByRole("region", { name: "Amine Ben Ali" });
  }

  it("affiche l'en-tête complet, responsable en lien", async () => {
    renderWithRouter(`/employees/${TECH_ID}`);
    const top = await header();
    expect(within(top).getByText("M0011")).toBeInTheDocument();
    expect(within(top).getByText(/Technicien de maintenance/)).toBeInTheDocument();
    expect(within(top).getByText(/Maintenance$/)).toBeInTheDocument();
    expect(within(top).getByText(/Équipe mécanique/)).toBeInTheDocument();
    expect(within(top).getByText(/CDI/)).toBeInTheDocument();
    expect(within(top).getByText("Actif")).toBeInTheDocument();
    expect(within(top).getByRole("link", { name: "Sami Gharbi" })).toHaveAttribute(
      "href",
      `/employees/${CHIEF_ID}`,
    );
  });

  it("enregistre l'onglet Général avec les métiers", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await header();
    const phone = await screen.findByLabelText("Téléphone professionnel");
    await user.clear(phone);
    await user.type(phone, "+216 74 999 000");
    await user.click(screen.getByLabelText("Électricité"));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toMatchObject({
      work_phone: "+216 74 999 000",
      trade_ids: [MEC_ID, ELE_ID],
      primary_trade: MEC_ID,
      manager: CHIEF_ID,
    });
    expect(patches[0]).not.toHaveProperty("employee_number");
    expect(patches[0]).not.toHaveProperty("site");
  });

  it("revient à la catégorie de la fonction (audit, défaut 44)", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await header();
    await user.selectOptions(await screen.findByLabelText("Catégorie"), "");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toHaveProperty("category", null);
  });

  it("désactive après confirmation", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await header();
    await user.click(screen.getByRole("button", { name: "Désactiver" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Désactiver" }));
    await waitFor(() => expect(statusCalls).toEqual(["deactivate"]));
    expect(await within(await header()).findByText("Inactif")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Réactiver" })).toBeInTheDocument();
  });

  it("lie un compte utilisateur", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await header();
    await user.click(screen.getByRole("button", { name: "Lier un compte" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Rechercher un compte"), "benali");
    const account = within(dialog).getByLabelText("Compte");
    await within(dialog).findByRole("option", { name: /a\.benali@demo\.tn/ });
    await user.selectOptions(account, USER_ID);
    await user.click(within(dialog).getByRole("button", { name: "Lier" }));
    await waitFor(() => expect(links).toEqual([{ user: USER_ID }]));
    expect(await within(await header()).findByText(/a\.benali@demo\.tn/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Délier le compte" })).toBeInTheDocument();
  });

  it("affiche le refus de suppression", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await header();
    await user.click(screen.getByRole("button", { name: "Supprimer" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
    expect(
      await screen.findByText("Cette personne a un historique : désactivez-la."),
    ).toBeInTheDocument();
  });

  it("montre sa fiche au technicien, en lecture seule et sans actions", async () => {
    let documentRequests = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)),
      http.get("*/api/v1/documents/", () => {
        documentRequests += 1;
        return HttpResponse.json(page([]));
      }),
    );
    renderWithRouter(`/employees/${TECH_ID}`);
    await header();
    expect(await screen.findByLabelText("Téléphone professionnel")).toBeDisabled();
    for (const name of ["Désactiver", "Lier un compte", "Supprimer", "Enregistrer"]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
    // Documents et commentaires d'une fiche : `people.view_employee` (refusés par l'API sinon).
    expect(screen.getByRole("tab", { name: "Historique" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Documents" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "Commentaires" })).toBeNull();
    expect(documentRequests).toBe(0);
  });

  it("« Ma fiche » ouvre la fiche liée", async () => {
    server.use(
      http.get("*/api/v1/employees/me/", () =>
        HttpResponse.json(employee({ user: technicianFixture.id })),
      ),
      http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)),
    );
    const { user, router } = renderWithRouter("/");
    await user.click(await screen.findByRole("button", { name: "Amine Mansour" }));
    await user.click(await screen.findByRole("menuitem", { name: "Ma fiche" }));
    await waitFor(() => expect(router.state.location.pathname).toBe(`/employees/${TECH_ID}`));
    expect(await header()).toBeInTheDocument();
  });
});
