import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { MachineTemplate } from "./api";

const TEMPLATE_ID = "0193a1b2-0000-7000-8000-000000000f01";
const GAMME = "0193a1b2-0000-7000-8000-000000000f02";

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
  id: "0193a1b2-0000-7000-8000-000000000f04",
  job_plan: GAMME,
  job_plan_code: "GM-PRS",
  job_plan_name: "Visite presse",
  wo_type: null,
  trigger_type: "METER",
  interval_value: null,
  interval_unit: "",
  meter_interval: "500.0",
  lead_time_days: 7,
};

describe("plans préventifs d'un modèle", () => {
  let current: MachineTemplate;
  let posted: unknown[];

  beforeEach(() => {
    posted = [];
    current = template("DRAFT");
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/machine-templates/:id/pm-plans/", () => HttpResponse.json([row])),
      http.post("*/api/v1/machine-templates/:id/pm-plans/", async ({ request }) => {
        posted.push(await request.json());
        return HttpResponse.json(row, { status: 201 });
      }),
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
      http.get("*/api/v1/job-plans/", () =>
        HttpResponse.json(
          page([
            {
              id: GAMME,
              code: "GM-PRS",
              name: "Visite presse",
              description: "",
              asset_class: null,
              asset_class_name: null,
              estimated_hours: "1.50",
              safety_instructions: "",
              requires_loto: false,
              status: "ACTIVE",
              tasks: [],
              parts: [],
              skills: [],
              plan_count: 0,
            },
          ]),
        ),
      ),
    );
  });

  it("liste les plans du modèle et en ajoute un calendaire", async () => {
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Préventif" }));
    const table = await screen.findByRole("table", { name: "Plans préventifs du modèle" });
    expect(within(table).getByRole("row", { name: /GM-PRS/ })).toHaveTextContent("500 h");
    await user.click(screen.getByRole("button", { name: "Ajouter un plan" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(await within(dialog).findByLabelText("Gamme"), GAMME);
    await user.clear(within(dialog).getByLabelText("Tous les"));
    await user.type(within(dialog).getByLabelText("Tous les"), "6");
    await user.selectOptions(within(dialog).getByLabelText("Unité"), "MONTH");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({
      job_plan: GAMME,
      trigger_type: "TIME",
      interval_value: 6,
      interval_unit: "MONTH",
      meter_interval: null,
      lead_time_days: 7,
    });
  });

  it("est en lecture seule sur un modèle actif", async () => {
    current = template("ACTIVE");
    const { user } = renderWithRouter(`/machine-templates/${TEMPLATE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Préventif" }));
    await screen.findByRole("table", { name: "Plans préventifs du modèle" });
    expect(screen.queryByRole("button", { name: "Ajouter un plan" })).toBeNull();
    expect(
      screen.getByText("Créez une nouvelle version pour modifier les plans préventifs."),
    ).toBeInTheDocument();
  });
});
