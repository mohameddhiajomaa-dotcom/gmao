import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { AssetClass } from "@/features/asset-classes/api";
import type { MachineTemplate, TemplateNode } from "@/features/machine-templates/api";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { machine, MACHINE_ID, pressFamily } from "./fixtures";

const TEMPLATE_ID = "0193a1b2-0000-7000-8000-000000000801";
const ROBOT_ID = "0193a1b2-0000-7000-8000-000000000802";
const NEW_MACHINE = "0193a1b2-0000-7000-8000-000000000803";
const NEW_TEMPLATE = "0193a1b2-0000-7000-8000-000000000804";

const robotFamily: AssetClass = {
  ...pressFamily,
  id: ROBOT_ID,
  code: "ROB",
  name: "Robot de soudure",
  attributes: [
    {
      id: "a1",
      code: "axes",
      label: "Nombre d'axes",
      data_type: "NUMBER",
      unit: null,
      choices: [],
      required: true,
      rank: 1,
    },
  ],
};

const kr210: MachineTemplate = {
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
  machine_defaults: {},
  attributes: { axes: 6 },
  description: "",
  sub_assembly_count: 1,
  component_count: 2,
  machine_count: 8,
  created_at: "2026-11-08T08:00:00Z",
  updated_at: "2026-11-08T08:00:00Z",
};

function node(id: string, suffix: string, type: "COMPONENT" | "SUB_ASSEMBLY"): TemplateNode {
  return {
    id,
    parent: null,
    sequence: 1,
    code_suffix: suffix,
    name: suffix,
    node_type: type,
    asset_class: null,
    asset_class_name: null,
    manufacturer: null,
    manufacturer_ref: "",
    expected_life_value: null,
    expected_life_unit: "",
    spare_item: null,
    spare_item_code: null,
    spare_item_name: null,
    attributes: {},
  };
}

describe("machines et modèles", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/assets/", () => HttpResponse.json(page([machine()]))),
      http.get("*/api/v1/machine-templates/", () => HttpResponse.json(page([kr210]))),
      http.get("*/api/v1/machine-templates/:id/nodes/", () =>
        HttpResponse.json([
          node("n1", "-M1", "COMPONENT"),
          node("n2", "-AR01", "SUB_ASSEMBLY"),
          node("n3", "-AR01-M1", "COMPONENT"),
        ]),
      ),
      http.get("*/api/v1/asset-classes/", () =>
        HttpResponse.json(page([pressFamily, robotFamily])),
      ),
      http.get("*/api/v1/asset-classes/:id/", ({ params }) =>
        HttpResponse.json(params.id === ROBOT_ID ? robotFamily : pressFamily),
      ),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/locations/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  async function openFromTemplate() {
    const rendered = renderWithRouter("/assets");
    await rendered.user.click(await screen.findByRole("button", { name: "Nouvelle machine" }));
    const dialog = await screen.findByRole("dialog");
    await rendered.user.click(within(dialog).getByRole("button", { name: "Depuis un modèle" }));
    await rendered.user.selectOptions(within(dialog).getByLabelText("Modèle"), TEMPLATE_ID);
    return { ...rendered, dialog };
  }

  it("crée une machine depuis un modèle actif", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/machine-templates/:id/instantiate/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(machine({ id: NEW_MACHINE, code: "RS-21" }), { status: 201 });
      }),
    );
    const { user, dialog, router } = await openFromTemplate();
    expect(await within(dialog).findByText(/1 sous-ensemble, 2 composants/)).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Nombre d'axes")).toHaveValue("6");
    await user.selectOptions(within(dialog).getByLabelText("Site"), SITE_SFX);
    await user.type(within(dialog).getByLabelText("Code"), "RS-21");
    expect(within(dialog).getByText(/RS-21-M1, RS-21-AR01/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({ site: SITE_SFX, code: "RS-21", attributes: { axes: 6 } });
    await waitFor(() => expect(router.state.location.pathname).toBe(`/assets/${NEW_MACHINE}`));
  });

  it("garde le site et le code quand on change de modèle (audit, défaut 26)", async () => {
    const OTHER = "0193a1b2-0000-7000-8000-00000000a0f9";
    server.use(
      http.get("*/api/v1/machine-templates/", () =>
        HttpResponse.json(page([kr210, { ...kr210, id: OTHER, code: "ROB-KR120", version: 1 }])),
      ),
    );
    const { user, dialog } = await openFromTemplate();
    await user.selectOptions(await within(dialog).findByLabelText("Site"), SITE_SFX);
    await user.type(within(dialog).getByLabelText("Code"), "RS-21");
    await user.selectOptions(within(dialog).getByLabelText("Modèle"), OTHER);
    expect(await within(dialog).findByLabelText("Code")).toHaveValue("RS-21");
    expect(within(dialog).getByLabelText("Site")).toHaveValue(SITE_SFX);
  });

  it("affiche sous le code les codes déjà pris", async () => {
    server.use(
      http.post("*/api/v1/machine-templates/:id/instantiate/", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            code: "invalid",
            detail: "Les données envoyées sont invalides.",
            errors: { code: ["Ces codes existent déjà sur le site : RS-21-M1."] },
          },
          { status: 400 },
        ),
      ),
    );
    const { user, dialog } = await openFromTemplate();
    await user.selectOptions(await within(dialog).findByLabelText("Site"), SITE_SFX);
    await user.type(within(dialog).getByLabelText("Code"), "RS-21");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    expect(
      await within(dialog).findByText("Ces codes existent déjà sur le site : RS-21-M1."),
    ).toBeInTheDocument();
  });

  it("montre le modèle d'origine sur la fiche", async () => {
    server.use(
      http.get("*/api/v1/assets/:id/", () =>
        HttpResponse.json(
          machine({ template: TEMPLATE_ID, template_code: "ROB-KR210", template_version: 2 }),
        ),
      ),
    );
    renderWithRouter(`/assets/${MACHINE_ID}`);
    expect(await screen.findByRole("link", { name: "ROB-KR210 v2" })).toHaveAttribute(
      "href",
      `/machine-templates/${TEMPLATE_ID}`,
    );
  });

  it("enregistre une machine comme modèle", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/assets/:id/save-as-template/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json({ ...kr210, id: NEW_TEMPLATE, status: "DRAFT" }, { status: 201 });
      }),
      http.get("*/api/v1/machine-templates/:id/", () =>
        HttpResponse.json({ ...kr210, id: NEW_TEMPLATE, status: "DRAFT" }),
      ),
    );
    const { user, router } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("button", { name: "Enregistrer comme modèle" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code du modèle"), "PRS-H400");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toEqual([{ code: "PRS-H400", name: "Presse 400 t" }]));
    await waitFor(() =>
      expect(router.state.location.pathname).toBe(`/machine-templates/${NEW_TEMPLATE}`),
    );
  });

  it("filtre les machines par modèle d'origine", async () => {
    const requests: URLSearchParams[] = [];
    server.use(
      http.get("*/api/v1/assets/", ({ request }) => {
        requests.push(new URL(request.url).searchParams);
        return HttpResponse.json(page([machine()]));
      }),
    );
    const { user } = renderWithRouter("/assets");
    await screen.findByRole("link", { name: "Presse 400 t" });
    await user.selectOptions(screen.getByLabelText("Modèle d'origine"), TEMPLATE_ID);
    await waitFor(() => expect(requests.at(-1)?.get("template")).toBe(TEMPLATE_ID));
  });
});
