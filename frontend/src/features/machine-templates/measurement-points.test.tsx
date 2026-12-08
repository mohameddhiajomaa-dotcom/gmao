import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { MachineTemplate } from "./api";

const TEMPLATE_ID = "0193a1b2-0000-7000-8000-000000000f01";
const VIB = "0193a1b2-0000-7000-8000-000000000f09";

function template(status: "DRAFT" | "ACTIVE"): MachineTemplate {
  return {
    id: TEMPLATE_ID,
    code: "MDL-PRS",
    name: "Presse type",
    version: 1,
    status,
    asset_class: "0193a1b2-0000-7000-8000-000000000f03",
    asset_class_name: "Presse",
    manufacturer: null,
    manufacturer_name: null,
    model: "",
    machine_defaults: {},
    attributes: {},
    description: "",
    sub_assembly_count: 0,
    component_count: 0,
    machine_count: 0,
    created_at: "2026-11-17T08:00:00Z",
    updated_at: "2026-11-17T08:00:00Z",
  };
}

const row = {
  id: "0193a1b2-0000-7000-8000-000000000f08",
  code: "VIB-1",
  name: "Vibration palier",
  measure_type: VIB,
  measure_type_label: "Vibration",
  unit: null,
  unit_code: "mm/s",
  alarm_low: null,
  warning_low: null,
  warning_high: "4.5000",
  alarm_high: "7.1000",
  alarm_action: "ALERT",
};

describe("points de mesure d'un modèle (lot 27.2)", () => {
  let current: MachineTemplate;
  let posted: unknown[];

  beforeEach(() => {
    posted = [];
    current = template("DRAFT");
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/machine-templates/:id/measurement-points/", () =>
        HttpResponse.json([row]),
      ),
      http.post("*/api/v1/machine-templates/:id/measurement-points/", async ({ request }) => {
        posted.push(await request.json());
        return HttpResponse.json(row, { status: 201 });
      }),
      http.get("*/api/v1/machine-templates/:id/pm-plans/", () => HttpResponse.json([])),
      http.get("*/api/v1/machine-templates/:id/nodes/", () => HttpResponse.json([])),
      http.get("*/api/v1/machine-templates/:id/bom/", () => HttpResponse.json([])),
      http.get("*/api/v1/machine-templates/:id/versions/", () => HttpResponse.json([current])),
      http.get("*/api/v1/machine-templates/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/machine-templates/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/:id/", () =>
        HttpResponse.json({
          id: current.asset_class,
          kind: "MACHINE_FAMILY",
          parent: null,
          code: "PRS",
          name: "Presse",
          description: "",
          default_life_value: null,
          default_life_unit: "",
          attributes: [],
          inherited_attributes: [],
        }),
      ),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(page([{ id: VIB, code: "VIB", label_fr: "Vibration", is_active: true }])),
      ),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les points du modèle et en ajoute un", async () => {
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Points de mesure" }));
    const table = await screen.findByRole("table", { name: "Points de mesure du modèle" });
    expect(within(table).getByRole("row", { name: /VIB-1/ })).toHaveTextContent("7,1");
    await user.click(screen.getByRole("button", { name: "Ajouter un point" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "temp-1");
    await user.type(within(dialog).getByLabelText("Nom"), "Température");
    await user.selectOptions(await within(dialog).findByLabelText("Type de mesure"), VIB);
    await user.type(within(dialog).getByLabelText("Seuil d'alarme haut"), "80");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ code: "temp-1", measure_type: VIB, alarm_high: "80" });
  });

  it("un modèle actif se consulte sans ajout", async () => {
    current = template("ACTIVE");
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Points de mesure" }));
    await screen.findByRole("table", { name: "Points de mesure du modèle" });
    expect(screen.queryByRole("button", { name: "Ajouter un point" })).not.toBeInTheDocument();
  });
});
