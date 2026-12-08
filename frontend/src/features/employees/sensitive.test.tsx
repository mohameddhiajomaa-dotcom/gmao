import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import type { Me } from "@/lib/auth/session";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { ELE_ID, employee, MEC_ID, TEAM_ID, TECH_ID, TECH_TITLE_ID } from "./fixtures";

const SHEET_READ = [
  "people.view_employee",
  "people.view_trade",
  "people.view_team",
  "people.view_department",
  "people.view_jobtitle",
];
const hrFixture: Me = {
  ...meFixture,
  email: "rh@demo.gmao",
  permissions: {
    "*": [
      ...SHEET_READ,
      "people.view_emergencycontact",
      "people.add_emergencycontact",
      "people.change_emergencycontact",
      "people.delete_emergencycontact",
      "people.view_personaldataaccesslog",
    ],
  },
};
const managerFixture: Me = {
  ...meFixture,
  email: "responsable@demo.gmao",
  permissions: { "*": [...SHEET_READ, "people.view_emergencycontact", "people.view_laborrate"] },
};
const CONTACT = { full_name: "Salma Ben Ali", relationship: "Épouse", phone: "+216 98 000 111" };

describe("données sensibles d'une fiche", () => {
  let sensitiveReads: number;
  let rateReads: number;
  let patches: unknown[];
  let ratePosts: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    sensitiveReads = 0;
    rateReads = 0;
    patches = [];
    ratePosts = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/:id/sensitive/", () => {
        sensitiveReads += 1;
        return HttpResponse.json({ emergency_contact: CONTACT });
      }),
      http.patch("*/api/v1/employees/:id/sensitive/", async ({ request }) => {
        const body = await request.json();
        patches.push(body);
        return HttpResponse.json(body);
      }),
      http.get("*/api/v1/employees/:id/rates/", () => {
        rateReads += 1;
        return HttpResponse.json([
          {
            id: "r1",
            hourly_cost: "21.000",
            valid_from: "2025-01-01",
            valid_to: null,
            source: "ERP",
            external_ref: "PAIE-6",
            is_current: true,
          },
        ]);
      }),
      http.post("*/api/v1/employees/:id/rates/", async ({ request }) => {
        const body = await request.json();
        ratePosts.push(body);
        return HttpResponse.json(
          { id: "r2", valid_to: null, is_current: false, ...(body as object) },
          { status: 201 },
        );
      }),
      http.get("*/api/v1/employees/:id/access-log/", () =>
        HttpResponse.json(
          page([
            {
              id: 1,
              viewer_name: "Nadia Ben Salah",
              action: "VIEW",
              fields: ["emergency_contact"],
              remote_addr: "10.0.0.5",
              at: "2026-11-09T09:30:00Z",
            },
            {
              id: 2,
              viewer_name: "Ines Hammami",
              action: "UPDATE",
              fields: ["emergency_contact.phone", "hourly_rate"],
              remote_addr: null,
              at: "2026-11-09T09:00:00Z",
            },
          ]),
        ),
      ),
      http.get("*/api/v1/employees/:id/", () =>
        HttpResponse.json(employee({ standard_cost: "18.500" })),
      ),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/teams/", () =>
        HttpResponse.json(
          page([{ id: TEAM_ID, code: "EQ-MEC", name: "Équipe mécanique", site: SITE_SFX }]),
        ),
      ),
      http.get("*/api/v1/departments/", () => HttpResponse.json(page([]))),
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

  async function openSensitive(user: ReturnType<typeof renderWithRouter>["user"]) {
    await user.click(await screen.findByRole("tab", { name: "Données sensibles" }));
    expect(await screen.findByText(/Consultation journalisée/)).toBeInTheDocument();
  }

  it("ne demande rien avant « Afficher »", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await openSensitive(user);
    expect([sensitiveReads, rateReads]).toEqual([0, 0]);
    await user.click(screen.getByRole("button", { name: "Afficher" }));
    expect(await screen.findByDisplayValue("Salma Ben Ali")).toBeInTheDocument();
    expect(await screen.findByText("21,000")).toBeInTheDocument();
    expect([sensitiveReads, rateReads]).toEqual([1, 1]);
  });

  it("les RH enregistrent le contact d'urgence, sans voir les taux individuels", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(hrFixture)));
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await openSensitive(user);
    await user.click(screen.getByRole("button", { name: "Afficher" }));
    const phone = await screen.findByLabelText("Téléphone du contact");
    await user.clear(phone);
    await user.type(phone, "+216 98 111 222");
    await user.click(screen.getByRole("button", { name: "Enregistrer le contact" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toEqual({
      emergency_contact: { ...CONTACT, phone: "+216 98 111 222" },
    });
    expect(rateReads).toBe(0);
    expect(screen.queryByText("Taux individuels")).toBeNull();
  });

  it("le responsable lit le contact sans pouvoir le modifier", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(managerFixture)));
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await openSensitive(user);
    await user.click(screen.getByRole("button", { name: "Afficher" }));
    expect(await screen.findByText("+216 98 000 111")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enregistrer le contact" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "Accès" })).toBeNull();
  });

  it("le technicien n'a pas l'onglet", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter(`/employees/${TECH_ID}`);
    await screen.findByRole("tab", { name: "Général" });
    expect(screen.queryByRole("tab", { name: "Données sensibles" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "Accès" })).toBeNull();
  });

  it("l'administrateur ajoute un taux individuel", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await openSensitive(user);
    await user.click(screen.getByRole("button", { name: "Afficher" }));
    await user.click(await screen.findByRole("button", { name: "Ajouter un taux" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Coût horaire (TND)"), "22,000");
    await user.type(within(dialog).getByLabelText("Date d'effet"), "2026-01-01");
    await user.selectOptions(within(dialog).getByLabelText("Source"), "ERP");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(ratePosts).toHaveLength(1));
    expect(ratePosts[0]).toMatchObject({
      hourly_cost: "22.000",
      valid_from: "2026-01-01",
      source: "ERP",
    });
  });

  it("l'onglet Accès liste les consultations", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Accès" }));
    const rows = (await screen.findAllByRole("row")).slice(1);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Nadia Ben Salah");
    expect(rows[0]).toHaveTextContent("Consultation");
    expect(rows[0]).toHaveTextContent("Contact d'urgence");
    expect(rows[1]).toHaveTextContent("Modification");
    expect(rows[1]).toHaveTextContent("Contact d'urgence · téléphone");
    expect(rows[1]).toHaveTextContent("Taux individuel");
  });

  it("le coût standard s'affiche dans l'onglet Général", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(managerFixture)));
    renderWithRouter(`/employees/${TECH_ID}`);
    expect(
      await screen.findByText(
        "Coût standard : 18,500 TND/h (Mécanique · Technicien), appliqué aux OT à défaut de taux individuel",
      ),
    ).toBeInTheDocument();
  });
});
