import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Location } from "./api";

const BAT_A = "0193a1b2-0000-7000-8000-000000000301";
const BAT_B = "0193a1b2-0000-7000-8000-000000000302";
const FLOOR = "0193a1b2-0000-7000-8000-000000000303";

function location(overrides: Partial<Location>): Location {
  return {
    id: BAT_A,
    site: SITE_SFX,
    parent: null,
    code: "BAT-A",
    name: "Bâtiment A",
    location_type: "BUILDING",
    floor_number: null,
    description: "",
    is_active: true,
    ancestors: [],
    has_children: true,
    created_at: "2026-11-08T08:00:00Z",
    updated_at: "2026-11-08T08:00:00Z",
    ...overrides,
  };
}

const buildingA = location({});
const buildingB = location({ id: BAT_B, code: "BAT-B", name: "Bâtiment B", has_children: false });
const floor = location({
  id: FLOOR,
  parent: BAT_A,
  code: "A-N0",
  name: "Rez-de-chaussée",
  location_type: "FLOOR",
  floor_number: 0,
  has_children: false,
  ancestors: [{ id: BAT_A, code: "BAT-A", name: "Bâtiment A", location_type: "BUILDING" }],
});
const byId: Record<string, Location> = { [BAT_A]: buildingA, [BAT_B]: buildingB, [FLOOR]: floor };

function treeNode(row: Location) {
  return {
    id: row.id,
    code: row.code,
    name: row.name,
    location_type: row.location_type,
    floor_number: row.floor_number,
    has_children: row.has_children,
  };
}

describe("emplacements", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/locations/tree/", ({ request }) => {
        const params = new URL(request.url).searchParams;
        if (params.get("parent") === BAT_A) return HttpResponse.json([treeNode(floor)]);
        if (params.get("site") === SITE_SFX)
          return HttpResponse.json([treeNode(buildingA), treeNode(buildingB)]);
        return HttpResponse.json([]);
      }),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/locations/", () => HttpResponse.json(page([buildingA, buildingB, floor]))),
      http.get("*/api/v1/locations/:id/", ({ params }) =>
        HttpResponse.json(byId[params.id as string]),
      ),
      http.get("*/api/v1/locations/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  it("un responsable ajoute un niveau dans un bâtiment", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/locations/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(floor, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/locations");

    await user.click(await screen.findByRole("button", { name: "Déplier Usine de Sfax" }));
    await user.click(await screen.findByText("BAT-A · Bâtiment A"));
    expect(await screen.findByRole("heading", { name: "Bâtiment A" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ajouter un sous-emplacement" }));

    const dialog = await screen.findByRole("dialog");
    const typeSelect = within(dialog).getByLabelText("Type");
    const options = within(typeSelect)
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(options).not.toContain("Bâtiment");
    await user.selectOptions(typeSelect, "FLOOR");
    await user.type(within(dialog).getByLabelText("Code"), "A-N0");
    await user.type(within(dialog).getByLabelText("Désignation"), "Rez-de-chaussée");
    await user.type(within(dialog).getByLabelText("N° d'étage"), "0");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      site: SITE_SFX,
      parent: BAT_A,
      code: "A-N0",
      name: "Rez-de-chaussée",
      location_type: "FLOOR",
      floor_number: 0,
      description: "",
    });
  });

  it("un technicien consulte sans bouton de modification", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter(`/locations?location=${BAT_A}`);
    expect(await screen.findByRole("heading", { name: "Bâtiment A" })).toBeInTheDocument();
    for (const name of ["Ajouter un sous-emplacement", "Modifier", "Déplacer", "Supprimer"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("déplace un emplacement sous un autre", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/locations/:id/move/", async ({ request, params }) => {
        calls.push({ id: params.id, body: await request.json() });
        return HttpResponse.json({ ...floor, parent: BAT_B });
      }),
    );
    const { user } = renderWithRouter(`/locations?location=${FLOOR}`);
    await user.click(await screen.findByRole("button", { name: "Déplacer" }));
    const dialog = await screen.findByRole("dialog");
    const select = within(dialog).getByLabelText("Nouveau parent");
    await waitFor(() =>
      expect(
        within(select).getByRole("option", { name: "BAT-B · Bâtiment B" }),
      ).toBeInTheDocument(),
    );
    expect(within(select).queryByRole("option", { name: /A-N0/ })).not.toBeInTheDocument();
    await user.selectOptions(select, BAT_B);
    await user.click(within(dialog).getByRole("button", { name: "Déplacer" }));
    await waitFor(() => expect(calls).toEqual([{ id: FLOOR, body: { parent: BAT_B } }]));
  });

  it("affiche le refus de l'API à la suppression", async () => {
    server.use(
      http.delete("*/api/v1/locations/:id/", () =>
        HttpResponse.json(
          {
            type: "business_rule",
            code: "has_children",
            detail: "Supprimez ou déplacez d'abord les sous-emplacements.",
            errors: {},
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter(`/locations?location=${BAT_A}`);
    await user.click(await screen.findByRole("button", { name: "Supprimer" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
    expect(
      await screen.findByText("Supprimez ou déplacez d'abord les sous-emplacements."),
    ).toBeInTheDocument();
  });

  it("ouvre la fiche de l'emplacement donné dans l'adresse, avec son fil d'ariane", async () => {
    renderWithRouter(`/locations?location=${FLOOR}`);
    expect(await screen.findByRole("heading", { name: "Rez-de-chaussée" })).toBeInTheDocument();
    expect(screen.getByText("BAT-A")).toBeInTheDocument();
    expect(screen.getByText("Niveau 0")).toBeInTheDocument();
  });

  it("un bâtiment qui a un plan d'usine y mène (refonte 1)", async () => {
    const PLAN = "0193a1b2-0000-7000-8000-000000000391";
    server.use(
      http.get("*/api/v1/floor-plans/", () =>
        HttpResponse.json(
          page([{ id: PLAN, site: SITE_SFX, location: BAT_A, name: "RDC", status: "READY" }]),
        ),
      ),
    );
    renderWithRouter(`/locations?location=${BAT_A}`);
    expect(await screen.findByRole("link", { name: "Voir sur le plan d'usine" })).toHaveAttribute(
      "href",
      `/floor-plans?site=${SITE_SFX}&plan=${PLAN}`,
    );
  });
});
