import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { bearings, item, mechanical, ROU, SKF_ID, units } from "@/features/items/fixtures";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const OTHER_ID = "0193a1b2-0000-7000-8000-000000000b02";
const CRITERIA = [
  "VALUE",
  "CRITICALITY",
  "ASSET_CRITICALITY",
  "LEAD_TIME",
  "SUPPLY_RISK",
  "SUBSTITUTABILITY",
];
const PAIRS = CRITERIA.flatMap((first, index) =>
  CRITERIA.slice(index + 1).map((second) => `${first}:${second}`),
);

const readerFixture: Me = {
  ...technicianFixture,
  permissions: {
    [SITE_SFX]: [
      "core.view_site",
      ...READER_PERMISSIONS,
      "inventory.view_itemscoring",
      "inventory.view_itemstock",
      "inventory.view_stockmovement",
    ],
  },
};

function classified(overrides: Record<string, unknown> = {}) {
  return {
    id: "0193a1b2-0000-7000-8000-000000000b11",
    item: SKF_ID,
    item_code: "MEC-ROU-00001",
    item_name: "Roulement à billes 6205-2RS 25x52x15",
    category_name: "Roulements",
    criticality: "VITAL",
    is_strategic: true,
    stock_policy: "STOCKED",
    supply_policy: "",
    count_frequency_days: null,
    score: "0.7200",
    scores: {
      VALUE: 1,
      CRITICALITY: 1,
      ASSET_CRITICALITY: 1,
      LEAD_TIME: 0.25,
      SUPPLY_RISK: 0.4,
      SUBSTITUTABILITY: 0,
    },
    values: { consumed_value: "1200.000", months_with_consumption: 12, variation: 0.32 },
    importance: "A",
    xyz: "X",
    fsn: "F",
    segment: "A-X-F",
    proposed_policy: "CALENDAR",
    proposed_count_days: 30,
    reason: "Demande régulière (CV 0,32) et fréquente (12 mois sur 12) → méthode calendaire.",
    computed_at: "2026-11-01T03:30:00Z",
    ...overrides,
  };
}

const other = classified({
  id: "0193a1b2-0000-7000-8000-000000000b12",
  item: OTHER_ID,
  item_code: "MEC-JOI-00001",
  item_name: "Joint à lèvre 25x52x7",
  criticality: "STANDARD",
  is_strategic: false,
  score: "0.3100",
  importance: "C",
  xyz: "Z",
  fsn: "N",
  segment: "C-Z-N",
  proposed_policy: "ON_DEMAND",
  proposed_count_days: 365,
  reason: "Aucune consommation en 12 mois → à la demande.",
});

const matrix = {
  cells: ["A", "B", "C"].flatMap((importance) =>
    ["X", "Y", "Z"].map((xyz) => ({
      importance,
      xyz,
      items: importance === "A" && xyz === "X" ? 1 : importance === "C" && xyz === "Z" ? 1 : 0,
      value: importance === "A" && xyz === "X" ? "1200.000" : "0.000",
    })),
  ),
  fsn: [
    { fsn: "F", items: 1, value: "1200.000" },
    { fsn: "S", items: 0, value: "0.000" },
    { fsn: "N", items: 1, value: "0.000" },
  ],
  items: 2,
  computed_at: "2026-11-01T03:30:00Z",
  importance: { A: 1, B: 0, C: 1 },
  to_confirm: 1,
  policies: { JUST_IN_TIME: 0, CALENDAR: 1, REORDER_POINT: 0, ON_DEMAND: 1 },
};

function itemScoring(canEdit = true) {
  return {
    criteria: CRITERIA,
    pairs: PAIRS,
    comparisons: Object.fromEntries(PAIRS.map((pair) => [pair, 1])),
    weights: Object.fromEntries(CRITERIA.map((code) => [code, 1 / 6])),
    consistency_ratio: 0,
    consistent: true,
    updated_at: "2026-11-10T08:00:00Z",
    updated_by_name: null,
    can_edit: canEdit,
  };
}

function policy(overrides: Record<string, unknown> = {}) {
  return {
    supply_policy: "",
    count_frequency_days: null,
    supply_policy_confirmed_at: null,
    supply_policy_confirmed_by_name: null,
    effective_policy: "CALENDAR",
    effective_count_days: 30,
    ...overrides,
  };
}

let listQueries: URLSearchParams[] = [];

/** Listes du formulaire de pondération (hors sélecteur de site de l'en-tête). */
function comparisons() {
  return screen.getAllByRole("combobox").filter((element) => element.tagName === "SELECT");
}

function useHandlers(me: Me = meFixture) {
  listQueries = [];
  server.use(
    http.get("*/api/v1/me/", () => HttpResponse.json(me)),
    http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/item-classifications/matrix/", () => HttpResponse.json(matrix)),
    http.get("*/api/v1/item-classifications/", ({ request }) => {
      const query = new URL(request.url).searchParams;
      listQueries.push(query);
      if (query.get("item") === SKF_ID) return HttpResponse.json(page([classified()]));
      if (query.get("importance") === "A") return HttpResponse.json(page([classified()]));
      return HttpResponse.json(page([classified(), other]));
    }),
    http.get("*/api/v1/item-scoring/", () => HttpResponse.json(itemScoring(me === meFixture))),
    http.post("*/api/v1/item-scoring/preview/", () =>
      HttpResponse.json({ weights: itemScoring().weights, consistency_ratio: 0, consistent: true }),
    ),
    // Fiche article
    http.get("*/api/v1/items/:id/", () =>
      HttpResponse.json(item({ effective_policy: "CALENDAR" })),
    ),
    http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
    http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
    http.get("*/api/v1/items/:id/history/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
    http.get("*/api/v1/item-categories/:id/", ({ params }) =>
      HttpResponse.json(params.id === ROU ? bearings : mechanical),
    ),
    http.get("*/api/v1/units/", () => HttpResponse.json(page(units))),
    http.get("*/api/v1/stock/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/stock-movements/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
  );
}

function capture(method: "post" | "patch", path: string, reply: object) {
  const calls: unknown[] = [];
  server.use(
    http[method](`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return HttpResponse.json(reply);
    }),
  );
  return calls;
}

describe("classification des articles", () => {
  beforeEach(() => {
    tokenStore.set("token");
    useHandlers();
  });

  it("s'ouvre sur la synthèse : tuiles et vue d'ensemble, la liste dans son onglet", async () => {
    const { user } = renderWithRouter("/stock/classification");
    expect(
      await screen.findByRole("heading", { name: "Classification des pièces de rechange" }),
    ).toBeInTheDocument();
    const tiles = await screen.findByRole("list", { name: "Synthèse" });
    expect(within(tiles).getByRole("button", { name: /Classe A\s*1/ })).toBeInTheDocument();
    expect(within(tiles).getByRole("button", { name: /À confirmer\s*1/ })).toBeInTheDocument();
    expect(within(tiles).getByText("Méthode calendaire")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Vue d'ensemble" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.queryByRole("table", { name: "Pièces de rechange classées" })).toBeNull();
    await user.click(within(tiles).getByRole("button", { name: /À confirmer/ }));
    expect(
      await screen.findByRole("table", { name: "Pièces de rechange classées" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(listQueries.some((query) => query.get("to_confirm") === "true")).toBe(true),
    );
  });

  it("montre la matrice ; un clic sur A-X filtre la liste", async () => {
    const { user } = renderWithRouter("/stock/classification");
    const grid = await screen.findByRole("table", { name: "Importance × régularité" });
    const cell = within(grid).getByRole("button", { name: /A-X/ });
    expect(cell).toHaveTextContent("1");
    await user.click(cell);
    await waitFor(() =>
      expect(
        listQueries.some((query) => query.get("importance") === "A" && query.get("xyz") === "X"),
      ).toBe(true),
    );
    await waitFor(() => expect(screen.queryByText("MEC-JOI-00001")).not.toBeInTheDocument());
    const table = screen.getByRole("table", { name: "Pièces de rechange classées" });
    expect(within(table).getByText("A-X-F")).toBeInTheDocument();
    expect(within(table).getByText("Méthode calendaire")).toBeInTheDocument();
  });

  it("« Effacer les filtres » revient à la liste complète", async () => {
    const { user } = renderWithRouter("/stock/classification");
    const grid = await screen.findByRole("table", { name: "Importance × régularité" });
    await user.click(within(grid).getByRole("button", { name: /A-X/ }));
    await waitFor(() => expect(screen.queryByText("MEC-JOI-00001")).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Effacer les filtres" }));
    expect(await screen.findByText("MEC-JOI-00001")).toBeInTheDocument();
    expect(listQueries.at(-1)?.get("importance")).toBeNull();
  });

  it("« Confirmer les propositions » envoie les articles cochés", async () => {
    const calls = capture("post", "item-classifications/confirm/", { confirmed: 1 });
    const { user } = renderWithRouter("/stock/classification");
    await user.click(await screen.findByRole("tab", { name: "Liste des pièces" }));
    await user.click(await screen.findByRole("checkbox", { name: "Sélectionner MEC-JOI-00001" }));
    await user.click(screen.getByRole("button", { name: /Confirmer les propositions/ }));
    await waitFor(() => expect(calls).toEqual([{ items: [OTHER_ID] }]));
  });

  it("la page des poids des articles montre 15 comparaisons", async () => {
    renderWithRouter("/stock/classification/weights");
    expect(
      await screen.findByRole("heading", {
        name: "Pondération des critères des pièces de rechange",
      }),
    ).toBeInTheDocument();
    await waitFor(() => expect(comparisons()).toHaveLength(15));
    expect(screen.getByLabelText("Valeur consommée face à Criticité de la pièce")).toBeEnabled();
    expect(screen.getByRole("button", { name: "Enregistrer" })).toBeInTheDocument();
  });

  it("la fiche article montre le segment, la raison et enregistre la politique", async () => {
    const calls = capture(
      "patch",
      "items/:id/supply-policy/",
      policy({ supply_policy: "JUST_IN_TIME", effective_policy: "JUST_IN_TIME" }),
    );
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Stock" }));
    const section = await screen.findByRole("region", { name: "Classification et politique" });
    expect(await within(section).findByText("Segment A-X-F")).toBeInTheDocument();
    expect(within(section).getByText(/Demande régulière \(CV 0,32\)/)).toBeInTheDocument();
    await user.selectOptions(
      within(section).getByLabelText("Politique d'approvisionnement"),
      "JUST_IN_TIME",
    );
    await user.click(within(section).getByRole("button", { name: "Enregistrer la politique" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({ supply_policy: "JUST_IN_TIME", count_frequency_days: null });
  });

  it("le technicien ne voit ni « Confirmer » ni « Enregistrer »", async () => {
    useHandlers(readerFixture);
    const { user } = renderWithRouter("/stock/classification");
    await user.click(await screen.findByRole("tab", { name: "Liste des pièces" }));
    expect(await screen.findByText("MEC-JOI-00001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirmer les propositions/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Recalculer" })).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "Sélectionner MEC-JOI-00001" })).toBeNull();
    await user.click(screen.getByRole("link", { name: "Pondération des critères" }));
    await waitFor(() => expect(comparisons()).toHaveLength(15));
    expect(screen.queryByRole("button", { name: "Enregistrer" })).toBeNull();
  });

  it("l'onglet Stock montre le dernier et le prochain comptage par magasin", async () => {
    server.use(
      http.get("*/api/v1/stock/", () =>
        HttpResponse.json(
          page([
            {
              id: "0193a1b2-0000-7000-8000-000000000b31",
              item: SKF_ID,
              item_code: "MEC-ROU-00001",
              item_name: "Roulement à billes 6205-2RS 25x52x15",
              stock_unit: "pce",
              tracking: "NONE",
              warehouse: "0193a1b2-0000-7000-8000-000000000b41",
              warehouse_code: "MAG-SFX",
              site: SITE_SFX,
              default_bin: null,
              default_bin_code: null,
              qty_on_hand: "4.000",
              qty_reserved: "0.000",
              qty_available: "4.000",
              qty_on_order: "0.000",
              average_cost: "6.0000",
              value: "24.000",
              last_movement_at: null,
              last_issue_at: null,
              last_counted_on: "2026-09-01",
              next_count_on: "2026-11-30",
              lots: [],
            },
          ]),
        ),
      ),
    );
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Stock" }));
    const table = await screen.findByRole("table", { name: "Par magasin" });
    expect(
      within(table).getByRole("columnheader", { name: "Dernier comptage" }),
    ).toBeInTheDocument();
    const row = (await within(table).findByText("MAG-SFX")).closest("tr")!;
    expect(within(row).getByText("01/09/2026")).toBeInTheDocument();
    expect(within(row).getByText("30/11/2026")).toBeInTheDocument();
  });

  it("le technicien voit la classification d'un article sans pouvoir la changer", async () => {
    useHandlers(readerFixture);
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Stock" }));
    const section = await screen.findByRole("region", { name: "Classification et politique" });
    expect(await within(section).findByText("Segment A-X-F")).toBeInTheDocument();
    expect(within(section).getByLabelText("Politique d'approvisionnement")).toBeDisabled();
    expect(within(section).queryByRole("button", { name: "Enregistrer la politique" })).toBeNull();
  });
});
