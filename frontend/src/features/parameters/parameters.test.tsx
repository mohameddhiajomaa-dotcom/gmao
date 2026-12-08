import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import "@/lib/i18n";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { ParametersTab } from "./ParametersTab";

const MACHINE = "0193a1b2-0000-7000-8000-00000000c801";
const PRESS = "0193a1b2-0000-7000-8000-00000000c802";
const PRODUCT = "0193a1b2-0000-7000-8000-00000000c803";

const parameter = {
  id: PRESS,
  asset: MACHINE,
  code: "PRESS",
  name: "Pression hydraulique",
  category: "PROCESS",
  unit: null,
  unit_code: "bar",
  nominal_value: "180.0000",
  min_value: "175.0000",
  max_value: "185.0000",
  is_critical: true,
  deviation_action: "ALERT",
  rank: 0,
  version: 1,
  last_reading: { value: "187.5000", read_at: "2026-11-18T08:00:00Z", status: "OUT_OF_TOLERANCE" },
  pending_changes: 0,
};
const recipe = {
  id: "r1",
  asset: MACHINE,
  product: PRODUCT,
  product_code: "P-CAPOT",
  product_name: "Capot avant",
  revision: 1,
  status: "ACTIVE",
  approved_by_name: "Moi",
  approved_at: "2026-11-01T08:00:00Z",
  values: [
    {
      id: "v1",
      parameter: PRESS,
      nominal_value: "182.0000",
      min_value: "178.0000",
      max_value: "186.0000",
    },
  ],
};
const change = {
  id: "c1",
  parameter: PRESS,
  parameter_code: "PRESS",
  parameter_name: "Pression hydraulique",
  is_critical: true,
  asset: MACHINE,
  asset_code: "PR-400",
  asset_name: "Presse 400 t",
  recipe: null,
  recipe_label: null,
  field: "MAX",
  old_value: "185.0000",
  new_value: "187.0000",
  reason: "Essai matière",
  work_order: null,
  requested_by_name: "Amine Mansour",
  requested_at: "2026-11-18T09:00:00Z",
  status: "PENDING_APPROVAL",
  decided_by_name: null,
  decided_at: null,
  decision_comment: "",
  can_decide: true,
};

/** L'onglet contient des liens : un routeur minimal suffit. */
function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const root = createRootRoute({ component: () => <>{node}</> });
  const router = createRouter({
    routeTree: root.addChildren([
      createRoute({ getParentRoute: () => root, path: "/", component: () => null }),
    ]),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

describe("paramétrage machine (lot 18)", () => {
  let requests: Record<string, unknown>[];
  let decisions: { id: string; action: string; body: unknown }[];

  beforeEach(() => {
    tokenStore.set("token");
    requests = [];
    decisions = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/machine-parameters/", () => HttpResponse.json(page([parameter]))),
      http.get("*/api/v1/parameter-changes/", () => HttpResponse.json(page([change]))),
      http.get("*/api/v1/recipes/", () => HttpResponse.json(page([recipe]))),
      http.get("*/api/v1/controller-programs/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/products/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/machine-parameters/:id/change-request/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        requests.push(body);
        return HttpResponse.json({ ...change, status: "PENDING_APPROVAL" }, { status: 201 });
      }),
      http.post("*/api/v1/parameter-changes/:id/:action/", async ({ params, request }) => {
        decisions.push({
          id: String(params.id),
          action: String(params.action),
          body: await request.json(),
        });
        return HttpResponse.json({ ...change, status: "APPLIED" });
      }),
    );
  });

  it("tableau des paramètres, recette du produit et demande de modification motivée", async () => {
    const user = wrap(<ParametersTab assetId={MACHINE} siteId={SITE_SFX} />);
    const table = await screen.findByRole("table", { name: "Paramètres" });
    const row = within(table).getByText("Pression hydraulique").closest("tr")!;
    expect(within(row).getByText("Critique")).toBeInTheDocument();
    expect(within(row).getByText(/Hors tolérance/)).toBeInTheDocument();
    expect(within(row).getByText("175 – 185")).toBeInTheDocument();
    const recipes = screen.getByRole("table", { name: "Recettes" });
    expect(within(recipes).getByText("Capot avant")).toBeInTheDocument();
    expect(within(recipes).getByText("178 – 186")).toBeInTheDocument();
    await user.click(within(row).getByRole("button", { name: "Actions · PRESS" }));
    await user.click(await screen.findByRole("menuitem", { name: "Modifier la valeur" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/ne s'appliquera qu'après l'approbation/)).toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Champ"), "MAX");
    await user.type(within(dialog).getByLabelText(/Nouvelle valeur/), "187");
    expect(within(dialog).getByRole("button", { name: "Demander l'approbation" })).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Motif"), "Essai matière");
    await user.click(within(dialog).getByRole("button", { name: "Demander l'approbation" }));
    await waitFor(() =>
      expect(requests).toEqual([{ field: "MAX", new_value: "187", reason: "Essai matière" }]),
    );
  });

  it("un technicien ne crée pas de paramètre mais peut demander une modification", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...technicianFixture,
          permissions: {
            [SITE_SFX]: [
              ...technicianFixture.permissions[SITE_SFX],
              "assets.view_machineparameter",
              "assets.request_parameterchange",
            ],
          },
        }),
      ),
    );
    const user = wrap(<ParametersTab assetId={MACHINE} siteId={SITE_SFX} />);
    await screen.findByRole("table", { name: "Paramètres" });
    expect(screen.queryByRole("button", { name: "+ Paramètre" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Actions · PRESS" }));
    expect(await screen.findByRole("menuitem", { name: "Modifier la valeur" })).toBeInTheDocument();
  });

  it("la page des approbations approuve une demande", async () => {
    const { user } = renderWithRouter("/parameter-changes");
    const card = await screen.findByRole("listitem", { name: /PR-400 · Pression hydraulique/ });
    expect(within(card).getByText("Essai matière")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Approuver" }));
    await waitFor(() =>
      expect(decisions).toEqual([{ id: "c1", action: "approve", body: { comment: "" } }]),
    );
  });
});
