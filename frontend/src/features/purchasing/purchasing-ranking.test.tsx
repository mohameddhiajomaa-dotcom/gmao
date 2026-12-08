import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { item, SKF_ID } from "@/features/items/fixtures";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const LOCAL = "0193a1b2-0000-7000-8000-000000000a01";
const COMPTOIR = "0193a1b2-0000-7000-8000-000000000a02";
const OFFER_LOCAL = "0193a1b2-0000-7000-8000-000000000a11";
const OFFER_COMPTOIR = "0193a1b2-0000-7000-8000-000000000a12";

const storekeeperFixture: Me = {
  ...technicianFixture,
  email: "magasinier@demo.gmao",
  roles: [{ code: "storekeeper", name: "Magasinier", site_id: SITE_SFX }],
  permissions: {
    [SITE_SFX]: [
      ...READER_PERMISSIONS,
      "purchasing.view_supplieritem",
      "purchasing.view_pricehistory",
      "purchasing.view_supplierscoring",
    ],
  },
};

const EQUAL = {
  "PRICE:LEAD_TIME": 1,
  "PRICE:ON_TIME": 1,
  "PRICE:CONFORMITY": 1,
  "LEAD_TIME:ON_TIME": 1,
  "LEAD_TIME:CONFORMITY": 1,
  "ON_TIME:CONFORMITY": 1,
};
const WEIGHTS = { PRICE: 0.25, LEAD_TIME: 0.25, ON_TIME: 0.25, CONFORMITY: 0.25 };

function scoring(overrides: Record<string, unknown> = {}) {
  return {
    criteria: ["PRICE", "LEAD_TIME", "ON_TIME", "CONFORMITY"],
    pairs: Object.keys(EQUAL),
    comparisons: EQUAL,
    weights: WEIGHTS,
    consistency_ratio: 0,
    consistent: true,
    updated_at: "2026-11-10T08:00:00Z",
    updated_by_name: "Leila Haddad",
    can_edit: true,
    ...overrides,
  };
}

function rankingRow(overrides: Record<string, unknown>) {
  return {
    supplier_item: OFFER_LOCAL,
    supplier: LOCAL,
    supplier_name: "Sotu Roulements",
    is_main: false,
    preference_rank: 2,
    unit_price: "100.0000",
    currency: "TND",
    price_tnd: "100.000",
    lead_time_days: 10,
    lead_time_source: "REAL",
    on_time_rate: 0.9,
    conformity_rate: 1,
    no_history: false,
    scores: { PRICE: 0.8, LEAD_TIME: 1, ON_TIME: 0.9, CONFORMITY: 1 },
    estimated: [],
    total: 0.925,
    rank: 1,
    ...overrides,
  };
}

const itemRanking = {
  weights: WEIGHTS,
  consistency_ratio: 0,
  rows: [
    rankingRow({}),
    rankingRow({
      supplier_item: OFFER_COMPTOIR,
      supplier: COMPTOIR,
      supplier_name: "Comptoir du Roulement",
      is_main: true,
      preference_rank: 1,
      price_tnd: "80.000",
      lead_time_days: 20,
      lead_time_source: "ANNOUNCED",
      on_time_rate: null,
      conformity_rate: null,
      no_history: true,
      estimated: ["ON_TIME", "CONFORMITY"],
      total: 0.875,
      rank: 2,
    }),
  ],
};

function useMe(me: Me) {
  server.use(http.get("*/api/v1/me/", () => HttpResponse.json(me)));
}

describe("pondération et classement des fournisseurs", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    useMe(meFixture);
    server.use(
      http.get("*/api/v1/supplier-scoring/", () => HttpResponse.json(scoring())),
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(item())),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/supplier-ranking/", () => HttpResponse.json(itemRanking)),
      http.get("*/api/v1/supplier-items/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
    );
  });

  it("met à jour les poids en direct quand une comparaison change", async () => {
    const previews: unknown[] = [];
    server.use(
      http.post("*/api/v1/supplier-scoring/preview/", async ({ request }) => {
        const body = (await request.json()) as { comparisons: Record<string, number> };
        previews.push(body);
        const priced = body.comparisons["PRICE:LEAD_TIME"] === 3;
        return HttpResponse.json({
          weights: priced
            ? { PRICE: 0.4, LEAD_TIME: 0.13, ON_TIME: 0.235, CONFORMITY: 0.235 }
            : WEIGHTS,
          consistency_ratio: 0.02,
          consistent: true,
        });
      }),
    );
    const { user } = renderWithRouter("/purchasing/scoring");
    const select = await screen.findByLabelText("Prix face à Délai");
    await user.selectOptions(select, "3");
    await waitFor(() =>
      expect(previews.at(-1)).toMatchObject({ comparisons: { "PRICE:LEAD_TIME": 3 } }),
    );
    const weights = screen.getByRole("list", { name: "Poids des critères" });
    await waitFor(() => expect(weights).toHaveTextContent("40,0 %"));
    expect(screen.getByRole("button", { name: "Enregistrer" })).toBeEnabled();
  });

  it("désactive l'enregistrement d'une pondération incohérente", async () => {
    server.use(
      http.post("*/api/v1/supplier-scoring/preview/", () =>
        HttpResponse.json({ weights: WEIGHTS, consistency_ratio: 0.42, consistent: false }),
      ),
    );
    const { user } = renderWithRouter("/purchasing/scoring");
    await user.selectOptions(await screen.findByLabelText("Prix face à Délai"), "9");
    expect(await screen.findByText(/Incohérent/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  });

  it("classe les fournisseurs de l'article et nomme le premier principal", async () => {
    const made: string[] = [];
    server.use(
      http.post("*/api/v1/supplier-items/:id/make-main/", ({ params }) => {
        made.push(String(params.id));
        return HttpResponse.json({});
      }),
    );
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Fournisseurs et prix" }));
    const table = await screen.findByRole("table", { name: "Classement des fournisseurs" });
    const [first, second] = within(table).getAllByRole("row").slice(1);
    expect(first).toHaveTextContent("Sotu Roulements");
    expect(first).toHaveTextContent("92,5");
    expect(second).toHaveTextContent("Sans historique");
    expect(second).toHaveTextContent("Principal");
    await user.click(within(first).getByRole("button", { name: "Nommer principal" }));
    await waitFor(() => expect(made).toEqual([OFFER_LOCAL]));
  });

  it("le magasinier voit le classement sans pouvoir nommer le principal", async () => {
    useMe(storekeeperFixture);
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Fournisseurs et prix" }));
    await screen.findByRole("table", { name: "Classement des fournisseurs" });
    expect(screen.queryByRole("button", { name: "Nommer principal" })).toBeNull();
  });

  it("filtre les articles dont le principal n'est pas le meilleur", async () => {
    const queries: URLSearchParams[] = [];
    server.use(
      http.get("*/api/v1/supplier-rankings/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              item: SKF_ID,
              item_code: "MEC-ROU-00001",
              item_name: "Roulement 6205-2RS",
              candidates: 2,
              main_supplier_name: "Comptoir du Roulement",
              main_total: 0.875,
              best_supplier_item: OFFER_LOCAL,
              best_supplier_name: "Sotu Roulements",
              best_total: 0.925,
              main_is_best: false,
            },
          ],
        });
      }),
      http.get("*/api/v1/supplier-evaluation/", () => HttpResponse.json([])),
    );
    const { user } = renderWithRouter("/purchasing/supplier-ranking");
    const table = await screen.findByRole("table", { name: "Classement par article" });
    expect(await within(table).findByText("Principal ≠ meilleur")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Principal ≠ meilleur" }));
    await waitFor(() => expect(queries.at(-1)?.get("mismatch")).toBe("true"));
  });
});
