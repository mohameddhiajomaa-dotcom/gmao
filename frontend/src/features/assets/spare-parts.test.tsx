import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { COMPONENT_ID, machine, MACHINE_ID, pressFamily } from "./fixtures";

const BEARING = "0193a1b2-0000-7000-8000-000000000701";
const GREASE = "0193a1b2-0000-7000-8000-000000000702";
const MOTOR_ITEM = "0193a1b2-0000-7000-8000-000000000703";
const LINE = "0193a1b2-0000-7000-8000-000000000711";

function part(overrides: Record<string, unknown>) {
  return {
    kind: "BOM",
    id: LINE,
    asset: MACHINE_ID,
    asset_code: "PR-400",
    asset_name: "Presse 400 t",
    item: GREASE,
    item_code: "CSO-GRA-00001",
    item_name: "Graisse lithium EP2",
    criticality: "STANDARD",
    stock_unit_code: "pce",
    installed_quantity: "1.000",
    position_ref: "G-1",
    source: "MANUAL",
    ...overrides,
  };
}

const parts = [
  part({}),
  part({
    id: "0193a1b2-0000-7000-8000-000000000712",
    asset: COMPONENT_ID,
    asset_code: "PR-400-M1",
    asset_name: "Moteur de pompe",
    item: BEARING,
    item_code: "MEC-ROU-00011",
    item_name: "Roulement à billes 6205-2RS 25x52x15",
    installed_quantity: "2.000",
    position_ref: "M1-1",
  }),
  part({
    kind: "SPARE",
    id: null,
    asset: COMPONENT_ID,
    asset_code: "PR-400-M1",
    asset_name: "Moteur de pompe",
    item: MOTOR_ITEM,
    item_code: "ELE-MOT-00004",
    item_name: "Moteur asynchrone 4 kW 4 pôles",
    position_ref: "",
    source: "",
  }),
];

const component = machine({
  id: COMPONENT_ID,
  node_type: "COMPONENT",
  code: "PR-400-M1",
  name: "Moteur de pompe",
  parent: MACHINE_ID,
  location: null,
  asset_class: null,
  attributes: {},
  machine: { id: MACHINE_ID, code: "PR-400", name: "Presse 400 t" },
  location_path: [],
});

describe("pièces de rechange d'une machine", () => {
  let current: ReturnType<typeof machine>;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    current = machine();
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/spare-parts/", () => HttpResponse.json(parts)),
      http.get("*/api/v1/assets/:id/", ({ params }) =>
        HttpResponse.json(params.id === COMPONENT_ID ? component : current),
      ),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/items/", () =>
        HttpResponse.json(
          page([{ id: BEARING, code: "MEC-ROU-00011", name: "Roulement à billes 6205-2RS" }]),
        ),
      ),
      http.get("*/api/v1/items/by-reference/", () => HttpResponse.json([])),
    );
  });

  async function openTab() {
    const result = renderWithRouter(`/assets/${MACHINE_ID}`);
    await result.user.click(await screen.findByRole("tab", { name: "Pièces de rechange" }));
    await screen.findByText("Graisse lithium EP2");
    return result;
  }

  it("liste les pièces de tout l'arbre et les pièces de remplacement", async () => {
    await openTab();
    const spare = screen.getByText("Moteur asynchrone 4 kW 4 pôles").closest("tr")!;
    expect(within(spare).getByText("Pièce de remplacement")).toBeInTheDocument();
    expect(within(spare).getByText("PR-400-M1")).toBeInTheDocument();
    const bearing = screen.getByText("Roulement à billes 6205-2RS 25x52x15").closest("tr")!;
    expect(within(bearing).getByText("M1-1")).toBeInTheDocument();
  });

  it("filtre sur le nœud courant", async () => {
    const { user } = await openTab();
    await user.click(screen.getByLabelText("Ce nœud seulement"));
    expect(screen.getByText("Graisse lithium EP2")).toBeInTheDocument();
    expect(screen.queryByText("Roulement à billes 6205-2RS 25x52x15")).not.toBeInTheDocument();
  });

  it("ajoute une pièce au nœud courant", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/assets/:id/bom/", async ({ request, params }) => {
        calls.push({ asset: params.id, body: await request.json() });
        return HttpResponse.json(part({}), { status: 201 });
      }),
    );
    const { user } = await openTab();
    await user.click(screen.getByRole("button", { name: "Ajouter une pièce" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Article"), "roulement");
    await user.click(await within(dialog).findByRole("option", { name: /MEC-ROU-00011/ }));
    await user.type(within(dialog).getByLabelText("Quantité installée"), "0");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(await within(dialog).findByText("Quantité positive attendue.")).toBeInTheDocument();
    await user.clear(within(dialog).getByLabelText("Quantité installée"));
    await user.type(within(dialog).getByLabelText("Quantité installée"), "4");
    await user.type(within(dialog).getByLabelText("Repère"), "A-12");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      asset: MACHINE_ID,
      body: { item: BEARING, installed_quantity: "4", position_ref: "A-12", notes: "" },
    });
  });

  it("ne propose pas l'ajout à un technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    await openTab();
    expect(screen.queryByRole("button", { name: "Ajouter une pièce" })).not.toBeInTheDocument();
  });

  it("fige la nomenclature d'une machine réformée", async () => {
    current = machine({ status: "DECOMMISSIONED", status_reason: "Remplacée" });
    await openTab();
    expect(
      screen.getByText("Machine réformée : nomenclature en lecture seule."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ajouter une pièce" })).not.toBeInTheDocument();
  });

  it("enregistre la pièce de remplacement d'un composant", async () => {
    const calls: Record<string, unknown>[] = [];
    server.use(
      http.patch("*/api/v1/assets/:id/", async ({ request }) => {
        calls.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(component);
      }),
    );
    const { user } = renderWithRouter(`/assets/${COMPONENT_ID}`);
    await user.type(await screen.findByLabelText("Pièce de remplacement"), "roulement");
    await user.click(await screen.findByRole("option", { name: /MEC-ROU-00011/ }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].spare_item).toBe(BEARING);
  });
});
