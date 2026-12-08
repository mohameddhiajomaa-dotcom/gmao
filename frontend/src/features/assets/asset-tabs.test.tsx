import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { AssetClass } from "@/features/asset-classes/api";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { AssetMovement } from "./api";
import { LINE_ID, machine, MACHINE_ID, pressFamily } from "./fixtures";

const GROUP_ID = "0193a1b2-0000-7000-8000-000000000601";
const MOTOR_ID = "0193a1b2-0000-7000-8000-000000000602";
const E2_ID = "0193a1b2-0000-7000-8000-000000000603";
const SCHULER_ID = "0193a1b2-0000-7000-8000-000000000604";
const CONTACT_ID = "0193a1b2-0000-7000-8000-000000000605";

const motorType: AssetClass = {
  ...pressFamily,
  id: MOTOR_ID,
  kind: "COMPONENT_TYPE",
  code: "MOT",
  name: "Moteur électrique",
  default_life_value: "40000.0",
  default_life_unit: "HOURS",
  attributes: [],
};

const groupNode = {
  id: GROUP_ID,
  code: "PR-400-GH01",
  name: "Groupe hydraulique",
  node_type: "SUB_ASSEMBLY",
  status: "IN_SERVICE",
  criticality: "",
  asset_class_name: null,
  has_children: false,
};

function locationRow(id: string, code: string, name: string) {
  return {
    id,
    site: SITE_SFX,
    parent: null,
    code,
    name,
    location_type: "LINE",
    floor_number: null,
    description: "",
    is_active: true,
    ancestors: [],
    has_children: false,
    created_at: "2026-11-08T08:00:00Z",
    updated_at: "2026-11-08T08:00:00Z",
  };
}

describe("onglets de la fiche machine", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      // Avant « assets/:id/ », qui capterait « tree » comme identifiant.
      http.get("*/api/v1/assets/tree/", ({ request }) => {
        const params = new URL(request.url).searchParams;
        if (params.get("parent") === MACHINE_ID) return HttpResponse.json([groupNode]);
        return HttpResponse.json([]);
      }),
      http.get("*/api/v1/assets/:id/", ({ params }) =>
        HttpResponse.json(
          params.id === GROUP_ID
            ? machine({
                id: GROUP_ID,
                node_type: "SUB_ASSEMBLY",
                code: "PR-400-GH01",
                name: "Groupe hydraulique",
                parent: MACHINE_ID,
                asset_class: null,
                attributes: {},
                machine: { id: MACHINE_ID, code: "PR-400", name: "Presse 400 t" },
              })
            : machine(),
        ),
      ),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/", ({ request }) => {
        const kind = new URL(request.url).searchParams.get("kind");
        return HttpResponse.json(page(kind === "COMPONENT_TYPE" ? [motorType] : [pressFamily]));
      }),
      http.get("*/api/v1/asset-classes/:id/", ({ params }) =>
        HttpResponse.json(params.id === MOTOR_ID ? motorType : pressFamily),
      ),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(
          page([
            {
              id: SCHULER_ID,
              code: "TI-00001",
              name: "Schuler Pressen GmbH",
              types: ["MACHINE_BUILDER"],
            },
          ]),
        ),
      ),
      http.get("*/api/v1/companies/:id/contacts/", () =>
        HttpResponse.json(
          page([
            {
              id: CONTACT_ID,
              full_name: "Jürgen Weber",
              role: "AFTER_SALES",
              phone: "+49 7161 000 101",
              mobile: "",
              email: "sav@schuler.example",
              is_primary: true,
            },
          ]),
        ),
      ),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  it("ajoute un composant sous un sous-ensemble, avec la durée de vie du type", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/assets/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(machine({ id: "c1" }), { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Composants" }));
    await user.click(await screen.findByText("PR-400-GH01 · Groupe hydraulique"));
    await user.click(await screen.findByRole("button", { name: "Ajouter sous PR-400-GH01" }));

    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Nature"), "COMPONENT");
    await user.selectOptions(within(dialog).getByLabelText("Type"), MOTOR_ID);
    expect(within(dialog).getByLabelText("Durée de vie prévue")).toHaveValue("40000");
    expect(within(dialog).getByLabelText("Unité de durée de vie")).toHaveValue("HOURS");
    const code = within(dialog).getByLabelText("Code");
    expect(code).toHaveValue("PR-400-GH01-");
    await user.type(code, "M1");
    await user.type(within(dialog).getByLabelText("Désignation"), "Moteur de pompe");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      site: SITE_SFX,
      parent: GROUP_ID,
      node_type: "COMPONENT",
      asset_class: MOTOR_ID,
      code: "PR-400-GH01-M1",
      name: "Moteur de pompe",
      expected_life_value: "40000",
      expected_life_unit: "HOURS",
    });
  });

  it("rattache le SAV avec un des contacts du tiers", async () => {
    const calls: unknown[] = [];
    server.use(
      http.get("*/api/v1/assets/:id/suppliers/", () => HttpResponse.json([])),
      http.post("*/api/v1/assets/:id/suppliers/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Fournisseurs & SAV" }));
    await user.click(await screen.findByRole("button", { name: "Ajouter un tiers" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Tiers"), SCHULER_ID);
    await user.selectOptions(within(dialog).getByLabelText("Rôle"), "AFTER_SALES");
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: "Jürgen Weber" })).toBeInTheDocument(),
    );
    await user.selectOptions(within(dialog).getByLabelText("Contact"), CONTACT_ID);
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() =>
      expect(calls).toEqual([
        { company: SCHULER_ID, role: "AFTER_SALES", contact: CONTACT_ID, notes: "" },
      ]),
    );
  });

  it("déplace une machine et affiche le mouvement", async () => {
    const calls: unknown[] = [];
    const movements: AssetMovement[] = [];
    server.use(
      http.get("*/api/v1/locations/", () =>
        HttpResponse.json(
          page([locationRow(LINE_ID, "A-E1", "Ligne E1"), locationRow(E2_ID, "A-E2", "Ligne E2")]),
        ),
      ),
      http.get("*/api/v1/assets/:id/movements/", () => HttpResponse.json(page(movements))),
      http.post("*/api/v1/assets/:id/move/", async ({ request }) => {
        calls.push(await request.json());
        const movement = {
          id: "m1",
          moved_at: "2026-11-08T09:00:00Z",
          moved_by: { id: meFixture.id, full_name: meFixture.full_name },
          from_location: { id: LINE_ID, code: "A-E1", name: "Ligne E1" },
          to_location: { id: E2_ID, code: "A-E2", name: "Ligne E2" },
          from_parent: null,
          to_parent: null,
          reason: "Réimplantation",
        };
        movements.push(movement);
        return HttpResponse.json(movement, { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Localisation" }));
    await user.click(await screen.findByRole("button", { name: "Déplacer" }));
    const dialog = await screen.findByRole("dialog");
    const select = within(dialog).getByLabelText("Nouvel emplacement");
    await waitFor(() =>
      expect(within(select).getByRole("option", { name: "A-E2 · Ligne E2" })).toBeInTheDocument(),
    );
    await user.selectOptions(select, E2_ID);
    await user.type(within(dialog).getByLabelText("Motif"), "Réimplantation");
    await user.click(within(dialog).getByRole("button", { name: "Déplacer" }));
    await waitFor(() => expect(calls).toEqual([{ location: E2_ID, reason: "Réimplantation" }]));
    expect(await screen.findByText("Ligne E1 → Ligne E2")).toBeInTheDocument();
  });
});

describe("machines dans l'explorateur et sur la fiche d'un tiers", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
  });

  it("montre les machines d'un emplacement dans l'explorateur", async () => {
    server.use(
      http.get("*/api/v1/locations/tree/", ({ request }) => {
        const params = new URL(request.url).searchParams;
        if (params.get("site") === SITE_SFX) {
          return HttpResponse.json([
            {
              id: LINE_ID,
              code: "A-E1",
              name: "Ligne E1",
              location_type: "LINE",
              floor_number: null,
              has_children: false,
            },
          ]);
        }
        return HttpResponse.json([]);
      }),
      http.get("*/api/v1/assets/tree/", ({ request }) => {
        const params = new URL(request.url).searchParams;
        if (params.get("location") === LINE_ID) {
          return HttpResponse.json([
            {
              ...groupNode,
              id: MACHINE_ID,
              code: "PR-400",
              name: "Presse 400 t",
              node_type: "MACHINE",
              criticality: "A",
            },
          ]);
        }
        return HttpResponse.json([]);
      }),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
    );
    const { user } = renderWithRouter("/locations");
    await user.click(await screen.findByRole("button", { name: "Déplier Usine de Sfax" }));
    await user.click(await screen.findByRole("button", { name: "Déplier A-E1 · Ligne E1" }));
    const node = await screen.findByRole("treeitem", { name: "PR-400 · Presse 400 t" });
    expect(within(node).getByText("En service")).toBeInTheDocument();
    await user.click(within(node).getByText("PR-400 · Presse 400 t"));
    expect(await screen.findByRole("link", { name: "Ouvrir la fiche" })).toHaveAttribute(
      "href",
      `/assets/${MACHINE_ID}`,
    );
  });

  it("liste les machines d'un tiers avec ses rôles", async () => {
    server.use(
      http.get("*/api/v1/companies/:id/", () =>
        HttpResponse.json({
          id: SCHULER_ID,
          code: "TI-00001",
          name: "Schuler Pressen GmbH",
          types: ["MACHINE_BUILDER"],
          tax_id: "",
          country: "DE",
          is_import: true,
          address: "",
          phone: "",
          email: "",
          website: "",
          status: "APPROVED",
          status_reason: "",
          payment_terms: "",
          currency: "EUR",
          incoterm: "",
          min_order_amount: null,
          shipping_fee: null,
          manufacturing_days: 90,
          transport_days: 12,
          customs_days: 7,
          total_lead_time_days: 109,
          created_at: "2026-11-08T08:00:00Z",
          updated_at: "2026-11-08T08:00:00Z",
        }),
      ),
      http.get("*/api/v1/companies/:id/contacts/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/:id/machines/", () =>
        HttpResponse.json(
          page([
            {
              id: MACHINE_ID,
              code: "PR-400",
              name: "Presse 400 t",
              node_type: "MACHINE",
              site_code: "SFX",
              status: "IN_SERVICE",
              roles: ["AFTER_SALES", "MANUFACTURER"],
            },
          ]),
        ),
      ),
    );
    const { user } = renderWithRouter(`/companies/${SCHULER_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Machines" }));
    const row = (await screen.findByRole("link", { name: "PR-400" })).closest("tr")!;
    expect(within(row).getByText("Constructeur, SAV")).toBeInTheDocument();
  });
});
