import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { COMPONENT_ID, MACHINE_ID, machine, pressFamily } from "@/features/assets/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const FMEA = "0193a1b2-0000-7000-8000-000000000f01";
const LINE = "0193a1b2-0000-7000-8000-000000000f11";

const scale = (labels: string[]) =>
  labels.map((label, index) => ({ level: index + 1, label, description: "" }));

const grid = {
  severity_scale: scale(["Mineure", "Moyenne", "Importante", "Grave"]),
  occurrence_scale: scale(["Très rare", "Rare", "Occasionnelle", "Fréquente"]),
  detection_scale: scale(["Évidente", "Possible", "Difficile", "Indétectable"]),
  acceptable_threshold: 12,
  critical_threshold: 27,
  max_criticality: 64,
};

const line = {
  id: LINE,
  sequence: 1,
  function: "Entraîner le coulisseau",
  failure_code: null,
  failure_code_label: null,
  failure_mode: "Roulement dégradé",
  effect: "Arrêt de la presse",
  cause: "Graissage insuffisant",
  detection_means: "Ronde",
  severity: 3,
  occurrence: 3,
  detection: 3,
  criticality: 27,
  band: "CRITICAL",
  recommended_action: "Analyse vibratoire trimestrielle",
  action_owner: null,
  action_owner_name: null,
  action_due_on: "2026-11-01",
  action_status: "TODO",
  is_overdue: true,
  pm_plan: null,
  pm_plan_code: null,
  severity_after: null,
  occurrence_after: null,
  detection_after: null,
  criticality_after: null,
  band_after: "",
};

function fmea(overrides: Record<string, unknown> = {}) {
  return {
    id: FMEA,
    code: "AMDEC-00001",
    title: "Presse 400 t",
    revision: 1,
    status: "VALIDATED",
    site: SITE_SFX,
    site_code: "SFX",
    asset: MACHINE_ID,
    asset_code: "PR-400",
    asset_name: "Presse 400 t",
    asset_node_type: "MACHINE",
    asset_class: null,
    asset_class_code: null,
    asset_class_name: null,
    is_generic: false,
    analysed_on: "2026-10-15",
    team: "Méthodes, maintenance",
    notes: "",
    validated_at: "2026-10-20T08:00:00Z",
    validated_by_name: "Sonia Gharbi",
    lines_count: 1,
    critical_count: 1,
    overdue_actions: 1,
    max_criticality: 27,
    can_edit_analysis: false,
    can_edit_tracking: true,
    lines: [line],
    created_at: "2026-10-15T08:00:00Z",
    ...overrides,
  };
}

describe("AMDEC (lot 22.1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/fmeas/", () => HttpResponse.json(page([fmea()]))),
      http.get("*/api/v1/fmeas/:id/", () => HttpResponse.json(fmea())),
      http.get("*/api/v1/fmeas/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/fmea-grid/", () => HttpResponse.json(grid)),
      http.get("*/api/v1/failure-codes/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/job-plans/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les AMDEC avec les actions en retard", async () => {
    renderWithRouter("/reliability/fmeas");
    const table = await screen.findByRole("table", { name: "AMDEC" });
    const row = await within(table).findByRole("row", { name: /AMDEC-00001/ });
    expect(row).toHaveTextContent("rév. 1");
    expect(row).toHaveTextContent("PR-400 · Presse 400 t");
    expect(row).toHaveTextContent("1 critique");
    expect(row).toHaveTextContent("Validée");
  });

  it("colore C selon les seuils et fige l'analyse d'une AMDEC validée", async () => {
    const { user } = renderWithRouter(`/reliability/fmeas/${FMEA}`);
    const table = await screen.findByRole("table", { name: "Lignes de l'AMDEC" });
    const row = within(table).getByRole("row", { name: /Roulement dégradé/ });
    expect(row).toHaveTextContent("27 · critique");
    expect(row).toHaveTextContent("en retard");
    expect(screen.queryByRole("button", { name: "Ajouter une ligne" })).toBeNull();
    await user.click(within(row).getByRole("button", { name: "Modifier" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Effet")).toBeDisabled();
    expect(within(dialog).getByLabelText("Échéance")).not.toBeDisabled();
  });

  it("crée un plan préventif depuis une ligne", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/fmeas/:id/lines/:line/create-pm-plan/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(
          {
            pm_plan: "0193a1b2-0000-7000-8000-000000000f21",
            pm_plan_code: "PM-PR-400-A1",
            job_plan: "0193a1b2-0000-7000-8000-000000000f22",
            job_plan_code: "AMDEC-00001-L1",
          },
          { status: 201 },
        );
      }),
    );
    const { user } = renderWithRouter(`/reliability/fmeas/${FMEA}`);
    await user.click(await screen.findByRole("button", { name: "Créer un plan préventif" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Sur PR-400 · Presse 400 t");
    await user.clear(within(dialog).getByLabelText("Tous les"));
    await user.type(within(dialog).getByLabelText("Tous les"), "3");
    await user.click(within(dialog).getByRole("button", { name: "Créer le plan" }));
    await waitFor(() =>
      expect(calls).toEqual([
        { asset: null, job_plan: null, interval_value: 3, interval_unit: "MONTH" },
      ]),
    );
    expect(
      await within(dialog).findByText(/Plan préventif PM-PR-400-A1 créé avec la gamme/),
    ).toBeInTheDocument();
  });

  it("montre les modes de défaillance d'un composant dans son onglet AMDEC", async () => {
    const component = machine({
      id: COMPONENT_ID,
      code: "PR-400-M1",
      name: "Moteur principal",
      node_type: "COMPONENT",
    });
    server.use(
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(component)),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/fmeas/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/fmeas/failure-modes/", () =>
        HttpResponse.json([
          {
            source: "TYPE",
            fmea: FMEA,
            fmea_code: "AMDEC-00003",
            revision: 1,
            line: LINE,
            function: "Entraîner",
            failure_mode: "Bobinage en court-circuit",
            failure_code: null,
            effect: "Arrêt",
            cause: "Surchauffe",
            criticality: 12,
            band: "WATCH",
            recommended_action: "Mesure d'isolement annuelle",
          },
        ]),
      ),
    );
    const { user } = renderWithRouter(`/assets/${COMPONENT_ID}`);
    await user.click(await screen.findByRole("tab", { name: "AMDEC" }));
    const table = await screen.findByRole("table", { name: "Modes de défaillance" });
    const row = within(table).getByRole("row", { name: /Bobinage en court-circuit/ });
    expect(row).toHaveTextContent("12 · à surveiller");
    expect(row).toHaveTextContent("AMDEC générique AMDEC-00003");
  });
});
