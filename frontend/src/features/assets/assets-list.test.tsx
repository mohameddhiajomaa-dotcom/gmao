import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { LINE_ID, machine, MACHINE_ID, PRESS_ID, pressFamily } from "./fixtures";

const SECOND_ID = "0193a1b2-0000-7000-8000-000000000599";
const broken = machine({
  id: SECOND_ID,
  code: "PR-630",
  name: "Presse 630 t",
  status: "BROKEN_DOWN",
  criticality: "",
});

describe("liste des machines", () => {
  let listRequests: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    listRequests = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/", ({ request }) => {
        listRequests.push(new URL(request.url).searchParams);
        return HttpResponse.json(page([machine(), broken]));
      }),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/locations/", () =>
        HttpResponse.json(
          page([
            {
              id: LINE_ID,
              site: SITE_SFX,
              parent: null,
              code: "A-E1",
              name: "Ligne E1",
              location_type: "LINE",
              floor_number: null,
              description: "",
              is_active: true,
              ancestors: [],
              has_children: false,
              created_at: "2026-11-08T08:00:00Z",
              updated_at: "2026-11-08T08:00:00Z",
            },
          ]),
        ),
      ),
    );
  });

  it("liste les machines avec leur statut et leur criticité", async () => {
    renderWithRouter("/assets");
    const row = (await screen.findByRole("link", { name: "Presse 630 t" })).closest("tr")!;
    expect(within(row).getByText("En panne")).toBeInTheDocument();
    expect(within(row).getByText("Non évaluée")).toBeInTheDocument();
    const first = screen.getByRole("link", { name: "Presse 400 t" }).closest("tr")!;
    expect(within(first).getByText("A")).toBeInTheDocument();
    expect(within(first).getByText("A-E1")).toBeInTheDocument();
    expect(listRequests[0].get("node_type")).toBe("MACHINE");
  });

  it("envoie les filtres dans la requête", async () => {
    const { user } = renderWithRouter("/assets");
    await screen.findByRole("link", { name: "Presse 400 t" });
    await user.selectOptions(screen.getByLabelText("Statut"), "BROKEN_DOWN");
    await user.selectOptions(screen.getByLabelText("Criticité"), "A");
    await user.selectOptions(screen.getByLabelText("Famille"), PRESS_ID);
    await user.click(screen.getByLabelText("Sous garantie"));
    await waitFor(() => {
      const last = listRequests[listRequests.length - 1];
      expect(last.get("status")).toBe("BROKEN_DOWN");
      expect(last.get("criticality")).toBe("A");
      expect(last.get("asset_class")).toBe(PRESS_ID);
      expect(last.get("under_warranty")).toBe("true");
    });
  });

  it("crée une machine et ouvre sa fiche", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/assets/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(machine({ id: SECOND_ID, code: "PR-630" }), { status: 201 });
      }),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine({ id: SECOND_ID }))),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
    const { user, router } = renderWithRouter("/assets");
    await user.click(await screen.findByRole("button", { name: "Nouvelle machine" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Site"), SITE_SFX);
    await user.selectOptions(within(dialog).getByLabelText("Famille"), PRESS_ID);
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: "A-E1 · Ligne E1" })).toBeInTheDocument(),
    );
    await user.selectOptions(within(dialog).getByLabelText("Emplacement"), LINE_ID);
    await user.type(within(dialog).getByLabelText("Code"), "PR-630");
    await user.type(within(dialog).getByLabelText("Désignation"), "Presse 630 t");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    expect(await within(dialog).findByText("Ce champ est obligatoire.")).toBeInTheDocument();
    expect(calls).toHaveLength(0);

    await user.type(within(dialog).getByLabelText("Force (t)"), "630");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      site: SITE_SFX,
      node_type: "MACHINE",
      location: LINE_ID,
      asset_class: PRESS_ID,
      code: "PR-630",
      name: "Presse 630 t",
      attributes: { force_t: 630 },
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`/assets/${SECOND_ID}`));
  });

  it("imprime les étiquettes des machines sélectionnées", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/assets/labels/", async ({ request }) => {
        calls.push(await request.json());
        return new HttpResponse(new Blob(["%PDF"]), {
          headers: { "Content-Type": "application/pdf" },
        });
      }),
    );
    globalThis.URL.createObjectURL ??= () => "blob:labels";
    globalThis.URL.revokeObjectURL ??= () => {};
    const { user } = renderWithRouter("/assets");
    await user.click(await screen.findByRole("checkbox", { name: "Sélectionner PR-400" }));
    await user.click(screen.getByRole("checkbox", { name: "Sélectionner PR-630" }));
    await user.click(screen.getByRole("button", { name: "Imprimer les étiquettes (2)" }));
    await waitFor(() => expect(calls).toEqual([{ assets: [MACHINE_ID, SECOND_ID] }]));
  });

  it("vide la sélection quand un filtre change (audit, défaut 22)", async () => {
    const { user } = renderWithRouter("/assets");
    await user.click(await screen.findByRole("checkbox", { name: "Sélectionner PR-400" }));
    expect(screen.getByRole("button", { name: "Imprimer les étiquettes (1)" })).toBeInTheDocument();
    await user.selectOptions(document.getElementById("assets-status")!, "IN_SERVICE");
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: /Imprimer les étiquettes/ })).toBeNull(),
    );
  });

  it("cache la création à un technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/assets");
    await screen.findByRole("link", { name: "Presse 400 t" });
    expect(screen.queryByRole("button", { name: "Nouvelle machine" })).not.toBeInTheDocument();
  });
});
