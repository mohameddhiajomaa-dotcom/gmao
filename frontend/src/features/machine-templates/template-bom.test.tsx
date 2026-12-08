import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { AssetClass } from "@/features/asset-classes/api";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { MachineTemplate, TemplateNode } from "./api";

const TEMPLATE_ID = "0193a1b2-0000-7000-8000-000000000a01";
const ROBOT_ID = "0193a1b2-0000-7000-8000-000000000a02";
const MOT_ID = "0193a1b2-0000-7000-8000-000000000a03";
const M1 = "0193a1b2-0000-7000-8000-000000000a11";
const BEARING = "0193a1b2-0000-7000-8000-000000000a21";
const GREASE = "0193a1b2-0000-7000-8000-000000000a22";

const robotFamily: AssetClass = {
  id: ROBOT_ID,
  kind: "MACHINE_FAMILY",
  parent: null,
  code: "ROB",
  name: "Robot de soudure",
  description: "",
  default_life_value: null,
  default_life_unit: "",
  attributes: [],
  inherited_attributes: [],
};
const motorType: AssetClass = { ...robotFamily, id: MOT_ID, kind: "COMPONENT_TYPE", code: "MOT" };

function template(overrides: Partial<MachineTemplate> = {}): MachineTemplate {
  return {
    id: TEMPLATE_ID,
    code: "ROB-KR210",
    name: "Robot de soudure KUKA KR 210",
    version: 3,
    status: "DRAFT",
    asset_class: ROBOT_ID,
    asset_class_name: "Robot de soudure",
    manufacturer: null,
    manufacturer_name: null,
    model: "KR 210",
    machine_defaults: {},
    attributes: {},
    description: "",
    sub_assembly_count: 0,
    component_count: 1,
    machine_count: 0,
    created_at: "2026-11-08T08:00:00Z",
    updated_at: "2026-11-08T08:00:00Z",
    ...overrides,
  };
}

const motorNode: TemplateNode = {
  id: M1,
  parent: null,
  sequence: 1,
  code_suffix: "-M1",
  name: "Moteur axe 1",
  node_type: "COMPONENT",
  asset_class: MOT_ID,
  asset_class_name: "Moteur",
  manufacturer: null,
  manufacturer_ref: "",
  expected_life_value: null,
  expected_life_unit: "",
  spare_item: null,
  spare_item_code: null,
  spare_item_name: null,
  attributes: {},
};

const lines = [
  {
    id: "0193a1b2-0000-7000-8000-000000000a31",
    node: null,
    node_suffix: null,
    item: GREASE,
    item_code: "CSO-GRA-00001",
    item_name: "Graisse lithium EP2",
    installed_quantity: "1.000",
    position_ref: "",
  },
  {
    id: "0193a1b2-0000-7000-8000-000000000a32",
    node: M1,
    node_suffix: "-M1",
    item: BEARING,
    item_code: "MEC-ROU-00011",
    item_name: "Roulement à billes 6205-2RS",
    installed_quantity: "2.000",
    position_ref: "M1-1",
  },
];

describe("nomenclature d'un modèle", () => {
  let current: MachineTemplate;

  beforeEach(() => {
    tokenStore.set("token");
    current = template();
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/machine-templates/:id/nodes/", () => HttpResponse.json([motorNode])),
      http.get("*/api/v1/machine-templates/:id/bom/", () => HttpResponse.json(lines)),
      http.get("*/api/v1/machine-templates/:id/versions/", () => HttpResponse.json([current])),
      http.get("*/api/v1/machine-templates/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/machine-templates/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([motorType]))),
      http.get("*/api/v1/asset-classes/:id/", ({ params }) =>
        HttpResponse.json(params.id === MOT_ID ? motorType : robotFamily),
      ),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/items/", () =>
        HttpResponse.json(
          page([{ id: BEARING, code: "MEC-ROU-00011", name: "Roulement à billes 6205-2RS" }]),
        ),
      ),
      http.get("*/api/v1/items/by-reference/", () => HttpResponse.json([])),
    );
  });

  it("groupe les lignes par nœud et en ajoute une sur un nœud", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/machine-templates/:id/bom/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(lines[1], { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Nomenclature" }));
    const grease = (await screen.findByText("Graisse lithium EP2")).closest("tr")!;
    expect(within(grease).getByText("Machine")).toBeInTheDocument();
    const bearing = screen.getByText("Roulement à billes 6205-2RS").closest("tr")!;
    expect(within(bearing).getByText("-M1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Ajouter une pièce" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Nœud"), M1);
    await user.type(within(dialog).getByLabelText("Article"), "roulement");
    await user.click(await within(dialog).findByRole("option", { name: /MEC-ROU-00011/ }));
    await user.type(within(dialog).getByLabelText("Quantité installée"), "2");
    await user.type(within(dialog).getByLabelText("Repère"), "M1-2");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      node: M1,
      item: BEARING,
      installed_quantity: "2",
      position_ref: "M1-2",
    });
  });

  it("est en lecture seule sur un modèle actif", async () => {
    current = template({ status: "ACTIVE" });
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Nomenclature" }));
    await screen.findByText("Graisse lithium EP2");
    expect(screen.queryByRole("button", { name: "Ajouter une pièce" })).not.toBeInTheDocument();
    expect(
      screen.getByText("Créez une nouvelle version pour modifier la nomenclature."),
    ).toBeInTheDocument();
  });

  it("enregistre la pièce de remplacement d'un nœud composant", async () => {
    const calls: Record<string, unknown>[] = [];
    server.use(
      http.patch("*/api/v1/machine-templates/:id/nodes/:node/", async ({ request }) => {
        calls.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(motorNode);
      }),
    );
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Arbre" }));
    await user.click(await screen.findByText("-M1 · Moteur axe 1"));
    await user.click(screen.getByRole("button", { name: "Modifier" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Pièce de remplacement"), "roulement");
    await user.click(await within(dialog).findByRole("option", { name: /MEC-ROU-00011/ }));
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].spare_item).toBe(BEARING);
  });
});
