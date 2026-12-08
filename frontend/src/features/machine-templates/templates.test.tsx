import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { AssetClass } from "@/features/asset-classes/api";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { MachineTemplate, TemplateNode } from "./api";

const TEMPLATE_ID = "0193a1b2-0000-7000-8000-000000000701";
const NEW_ID = "0193a1b2-0000-7000-8000-000000000702";
const ROBOT_ID = "0193a1b2-0000-7000-8000-000000000703";
const VAR_ID = "0193a1b2-0000-7000-8000-000000000704";
const M1 = "0193a1b2-0000-7000-8000-000000000711";
const AR01 = "0193a1b2-0000-7000-8000-000000000712";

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
const variator: AssetClass = {
  ...robotFamily,
  id: VAR_ID,
  kind: "COMPONENT_TYPE",
  code: "VAR",
  name: "Variateur",
  default_life_value: "60000.0",
  default_life_unit: "HOURS",
};

function template(overrides: Partial<MachineTemplate> = {}): MachineTemplate {
  return {
    id: TEMPLATE_ID,
    code: "ROB-KR210",
    name: "Robot de soudure KUKA KR 210",
    version: 2,
    status: "ACTIVE",
    asset_class: ROBOT_ID,
    asset_class_name: "Robot de soudure",
    manufacturer: null,
    manufacturer_name: null,
    model: "KR 210",
    machine_defaults: { installed_power_kw: "12.00" },
    attributes: {},
    description: "",
    sub_assembly_count: 1,
    component_count: 2,
    machine_count: 8,
    created_at: "2026-11-08T08:00:00Z",
    updated_at: "2026-11-08T08:00:00Z",
    ...overrides,
  };
}

function node(overrides: Partial<TemplateNode>): TemplateNode {
  return {
    id: M1,
    parent: null,
    sequence: 1,
    code_suffix: "-M1",
    name: "Moteur axe 1",
    node_type: "COMPONENT",
    asset_class: null,
    asset_class_name: "Moteur",
    manufacturer: null,
    manufacturer_ref: "",
    expected_life_value: null,
    expected_life_unit: "",
    spare_item: null,
    spare_item_code: null,
    spare_item_name: null,
    attributes: {},
    ...overrides,
  };
}

const nodes = [
  node({}),
  node({ id: AR01, sequence: 2, code_suffix: "-AR01", name: "Armoire", node_type: "SUB_ASSEMBLY" }),
];

describe("modèles de machine", () => {
  let current: MachineTemplate;

  beforeEach(() => {
    tokenStore.set("token");
    current = template();
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/machine-templates/", () => HttpResponse.json(page([template()]))),
      http.get("*/api/v1/machine-templates/:id/nodes/", () => HttpResponse.json(nodes)),
      http.get("*/api/v1/machine-templates/:id/versions/", () => HttpResponse.json([current])),
      http.get("*/api/v1/machine-templates/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/machine-templates/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/asset-classes/", ({ request }) => {
        const kind = new URL(request.url).searchParams.get("kind");
        return HttpResponse.json(page(kind === "COMPONENT_TYPE" ? [variator] : [robotFamily]));
      }),
      http.get("*/api/v1/asset-classes/:id/", ({ params }) =>
        HttpResponse.json(params.id === VAR_ID ? variator : robotFamily),
      ),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les modèles avec leur statut et leur composition", async () => {
    renderWithRouter("/machine-templates");
    const row = (await screen.findByRole("link", { name: "Robot de soudure KUKA KR 210" })).closest(
      "tr",
    )!;
    expect(within(row).getByText("ROB-KR210")).toBeInTheDocument();
    expect(within(row).getByText("v2")).toBeInTheDocument();
    expect(within(row).getByText("Actif")).toBeInTheDocument();
    expect(within(row).getByText("1 sous-ensemble, 2 composants")).toBeInTheDocument();
  });

  it("un modèle actif est en lecture seule, avec un bandeau", async () => {
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    expect(
      await screen.findByText("Version active : créez une nouvelle version pour la modifier."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nouvelle version" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Arbre" }));
    await screen.findByText("-M1 · Moteur axe 1");
    expect(screen.queryByRole("button", { name: "Ajouter à la racine" })).not.toBeInTheDocument();
  });

  it("ajoute un nœud sous le sous-ensemble choisi", async () => {
    current = template({ status: "DRAFT" });
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/machine-templates/:id/nodes/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(node({ id: "n3" }), { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Arbre" }));
    await user.click(await screen.findByText("-AR01 · Armoire"));
    await user.click(screen.getByRole("button", { name: "Ajouter sous ce nœud" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Nature"), "COMPONENT");
    const suffix = within(dialog).getByLabelText("Suffixe de code");
    expect(suffix).toHaveValue("-AR01-");
    await user.type(suffix, "VA1");
    await user.type(within(dialog).getByLabelText("Désignation"), "Variateur d'axe");
    await user.selectOptions(within(dialog).getByLabelText("Type"), VAR_ID);
    expect(within(dialog).getByLabelText("Durée de vie prévue")).toHaveValue("60000");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      parent: AR01,
      code_suffix: "-AR01-VA1",
      node_type: "COMPONENT",
      asset_class: VAR_ID,
      expected_life_value: "60000",
      expected_life_unit: "HOURS",
    });
  });

  it("monte un nœud en échangeant les rangs", async () => {
    current = template({ status: "DRAFT" });
    const calls: { id: string; body: unknown }[] = [];
    server.use(
      http.patch("*/api/v1/machine-templates/:id/nodes/:nodeId/", async ({ request, params }) => {
        calls.push({ id: params.nodeId as string, body: await request.json() });
        return HttpResponse.json(node({}));
      }),
    );
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Arbre" }));
    await user.click(await screen.findByText("-AR01 · Armoire"));
    await user.click(screen.getByRole("button", { name: "Monter" }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual(
      expect.arrayContaining([
        { id: AR01, body: { sequence: 1 } },
        { id: M1, body: { sequence: 2 } },
      ]),
    );
  });

  it("active un brouillon", async () => {
    current = template({ status: "DRAFT" });
    server.use(
      http.post("*/api/v1/machine-templates/:id/activate/", () => {
        current = template({ status: "ACTIVE" });
        return HttpResponse.json(current);
      }),
    );
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("button", { name: "Activer" }));
    expect(
      await screen.findByText("Version active : créez une nouvelle version pour la modifier."),
    ).toBeInTheDocument();
  });

  it("crée une nouvelle version et l'ouvre", async () => {
    server.use(
      http.post("*/api/v1/machine-templates/:id/new-version/", () =>
        HttpResponse.json(template({ id: NEW_ID, version: 3, status: "DRAFT" }), { status: 201 }),
      ),
    );
    const { user, router } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("button", { name: "Nouvelle version" }));
    await waitFor(() =>
      expect(router.state.location.pathname).toBe(`/machine-templates/${NEW_ID}`),
    );
  });
});
