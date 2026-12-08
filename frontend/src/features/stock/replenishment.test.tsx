import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { bearings, item, mechanical, ROU, SKF_ID, units } from "@/features/items/fixtures";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const LINE = "0193a1b2-0000-7000-8000-000000000d01";
const STORE = "0193a1b2-0000-7000-8000-000000000d02";
const WORK_ORDER = "0193a1b2-0000-7000-8000-000000000d03";
const PART = "0193a1b2-0000-7000-8000-000000000d04";
const REQUEST = "0193a1b2-0000-7000-8000-000000000d05";

const readerFixture: Me = {
  ...technicianFixture,
  permissions: {
    [SITE_SFX]: [
      "core.view_site",
      ...READER_PERMISSIONS,
      "inventory.view_itemstock",
      "inventory.view_stockmovement",
    ],
  },
};

const stockLine = {
  id: LINE,
  item: SKF_ID,
  item_code: "MEC-ROU-00001",
  item_name: "Roulement à billes 6205-2RS 25x52x15",
  stock_unit: "pce",
  tracking: "NONE",
  warehouse: STORE,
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
  last_counted_on: null,
  next_count_on: null,
  supply_policy: "REORDER_POINT",
  reorder_point: null,
  safety_stock: null,
  below_reorder_point: false,
  below_safety_stock: false,
  lots: [],
};

const APPLIED_EMPTY = {
  min_qty: null,
  max_qty: null,
  safety_stock: null,
  reorder_point: null,
  order_up_to: null,
  review_period_days: null,
  order_qty_rule: "EOQ",
  fixed_order_qty: null,
  eoq: null,
  service_level: null,
  demand_model: "NORMAL",
};

function replenishment(overrides: Record<string, unknown> = {}) {
  return {
    item_stock: LINE,
    item: SKF_ID,
    warehouse: STORE,
    warehouse_code: "MAG-SFX",
    policy: "REORDER_POINT",
    applied: APPLIED_EMPTY,
    proposal: {
      policy: "REORDER_POINT",
      daily_mean: 0.8,
      sigma: 0.6,
      lead_days: 21,
      lead_source: "SUPPLIER_ITEM",
      period_days: null,
      service_level: 0.99,
      z: 2.3263,
      model: "NORMAL",
      safety_stock: 7,
      reorder_point: 24,
      order_up_to: null,
      eoq: 120.83,
      max_qty: 145,
      unit_cost: 10,
      explanation:
        "Demande moyenne 0,8 par jour (écart-type 0,6) ; délai 21 j ; taux de service 99 % (z = 2,33) ; point de commande 24.",
    },
    computed_at: "2026-11-01T04:00:00Z",
    is_manual: false,
    applied_at: null,
    applied_by_name: null,
    last_reviewed_on: null,
    can_change: true,
    needs: [],
    packaging: null,
    next_order_qty: null,
    ...overrides,
  };
}

function proposal(overrides: Record<string, unknown> = {}) {
  return {
    key: `line:${LINE}`,
    reason: "REORDER_POINT",
    policy: "REORDER_POINT",
    item: SKF_ID,
    item_code: "MEC-ROU-00001",
    item_name: "Roulement 6205",
    criticality: "STANDARD",
    item_stock: LINE,
    work_order_part: null,
    work_order_code: null,
    site: SITE_SFX,
    warehouse: STORE,
    warehouse_code: "MAG-SFX",
    qty_available: "4.000",
    qty_on_order: "0.000",
    threshold: "10.000",
    proposed_qty: "26.000",
    pack_stock_qty: null,
    needed_by: null,
    main_supplier: null,
    main_supplier_name: "Sotu Roulements",
    open_request: null,
    urgent: false,
    ...overrides,
  };
}

let detail: ReturnType<typeof replenishment>;
let applied: number;
let forced: unknown[];
let createdKeys: unknown[];

function mockApi(me: Me = meFixture) {
  server.use(
    http.get("*/api/v1/me/", () => HttpResponse.json(me)),
    http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/items/:id/", () => HttpResponse.json(item())),
    http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
    http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
    http.get("*/api/v1/items/:id/history/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
    http.get("*/api/v1/item-categories/:id/", ({ params }) =>
      HttpResponse.json(params.id === ROU ? bearings : mechanical),
    ),
    http.get("*/api/v1/item-classifications/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/units/", () => HttpResponse.json(page(units))),
    http.get("*/api/v1/stock/", () => HttpResponse.json(page([stockLine]))),
    http.get("*/api/v1/stock-movements/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/warehouses/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/stock/:id/replenishment/", () => HttpResponse.json(detail)),
    http.post("*/api/v1/stock/:id/replenishment/apply/", () => {
      applied += 1;
      return HttpResponse.json(
        replenishment({
          applied: { ...APPLIED_EMPTY, safety_stock: "7.000", reorder_point: "24.000" },
        }),
      );
    }),
    http.patch("*/api/v1/stock/:id/replenishment/", async ({ request }) => {
      forced.push(await request.json());
      return HttpResponse.json(replenishment({ is_manual: true }));
    }),
    http.get("*/api/v1/replenishment/proposals/", () =>
      HttpResponse.json([
        proposal(),
        proposal({
          key: "line:other",
          item_code: "MEC-ROU-00002",
          item_name: "Roulement 6206",
          open_request: { id: REQUEST, code: "DA-2026-00042", status: "DRAFT" },
        }),
      ]),
    ),
    http.post("*/api/v1/replenishment/proposals/create-requests/", async ({ request }) => {
      createdKeys.push(await request.json());
      return HttpResponse.json(
        [
          {
            id: REQUEST,
            code: "DA-2026-00043",
            origin: "REORDER",
            priority: "NORMAL",
            lines_count: 1,
          },
        ],
        { status: 201 },
      );
    }),
    http.get("*/api/v1/supply-risks/", () =>
      HttpResponse.json({
        single_source: [
          {
            item: SKF_ID,
            item_code: "MEC-POM-00001",
            item_name: "Pompe doseuse",
            criticality: "VITAL",
            is_strategic: false,
            supplier: REQUEST,
            supplier_name: "Hydro Sfax",
            is_import: false,
          },
        ],
        no_approved_supplier: [],
        long_lead_time: [],
      }),
    ),
  );
}

async function openTab(me: Me = meFixture) {
  mockApi(me);
  const rendered = renderWithRouter(`/items/${SKF_ID}`);
  await rendered.user.click(await screen.findByRole("tab", { name: "Réapprovisionnement" }));
  const section = await screen.findByRole("region", { name: "Magasin MAG-SFX" });
  return { ...rendered, section };
}

describe("réapprovisionnement", () => {
  beforeEach(() => {
    tokenStore.set("token");
    detail = replenishment();
    applied = 0;
    forced = [];
    createdKeys = [];
  });

  it("l'onglet explique le calcul et « Appliquer » envoie la proposition", async () => {
    const { user, section } = await openTab();
    expect(await within(section).findByText(/z = 2,33/)).toBeInTheDocument();
    expect(within(section).getByText("Loi normale")).toBeInTheDocument();
    await user.click(within(section).getByRole("button", { name: "Appliquer" }));
    await waitFor(() => expect(applied).toBe(1));
  });

  it("« Forcer mes valeurs » refuse un point de commande sous le stock de sécurité", async () => {
    const { user, section } = await openTab();
    await user.click(within(section).getByRole("button", { name: "Forcer mes valeurs" }));
    await user.type(within(section).getByLabelText("Stock de sécurité"), "8");
    await user.type(within(section).getByLabelText("Point de commande"), "6");
    await user.click(within(section).getByRole("button", { name: "Enregistrer mes valeurs" }));
    expect(await within(section).findByRole("alert")).toHaveTextContent(
      "Le point de commande ne peut pas être sous le stock de sécurité.",
    );
    expect(forced).toEqual([]);
    await user.clear(within(section).getByLabelText("Point de commande"));
    await user.type(within(section).getByLabelText("Point de commande"), "12");
    await user.click(within(section).getByRole("button", { name: "Enregistrer mes valeurs" }));
    await waitFor(() => expect(forced).toHaveLength(1));
    expect(forced[0]).toMatchObject({ safety_stock: "8", reorder_point: "12" });
  });

  it("un article juste-à-temps montre ses prochains besoins et leur date de commande", async () => {
    detail = replenishment({
      policy: "JUST_IN_TIME",
      proposal: null,
      needs: [
        {
          work_order_part: PART,
          work_order: WORK_ORDER,
          work_order_code: "OT-2026-00120",
          needed_by: "2026-12-05",
          quantity_needed: "4.000",
          order_by: "2026-11-19",
          open_request: null,
        },
      ],
    });
    const { section } = await openTab();
    const table = await within(section).findByRole("table", { name: "Prochains besoins des OT" });
    const row = within(table).getByText("OT-2026-00120").closest("tr")!;
    expect(within(row).getByText("05/12/2026")).toBeInTheDocument();
    expect(within(row).getByText("19/11/2026")).toBeInTheDocument();
  });

  it("montre le conditionnement du fournisseur principal et la quantité commandée", async () => {
    detail = replenishment({
      packaging: {
        supplier: REQUEST,
        supplier_name: "Sotu Roulements",
        purchase_unit: "boîte",
        factor: "2.000",
        pack_quantity: "5.000",
        min_order_qty: "20.000",
        pack_stock_qty: "10.000",
        min_stock_qty: "40.000",
      },
      next_order_qty: "40.000",
    });
    const { section } = await openTab();
    const packing = await within(section).findByRole("table", { name: "Conditionnement" });
    expect(packing).toHaveTextContent("Sotu Roulements");
    expect(packing).toHaveTextContent("5 boîte");
    expect(packing).toHaveTextContent("10 pce");
    expect(packing).toHaveTextContent("40 pce");
  });

  it("la page des paramètres enregistre les taux de service et les délais par défaut", async () => {
    const saved: unknown[] = [];
    const values = {
      service_levels: { VITAL: 0.99, IMPORTANT: 0.95, STANDARD: 0.9 },
      default_lead_days: { VITAL: 30, IMPORTANT: 21, STANDARD: 14 },
      ordering_cost: 50,
      holding_rate: 0.2,
      poisson_max_mean: 5,
      calendar_period_days: 30,
      jit_margin_days: 2,
      can_change: true,
    };
    mockApi();
    server.use(
      http.get("*/api/v1/replenishment/settings/", () => HttpResponse.json(values)),
      http.put("*/api/v1/replenishment/settings/", async ({ request }) => {
        saved.push(await request.json());
        return HttpResponse.json(values);
      }),
    );
    const { user } = renderWithRouter("/stock/replenishment/settings");
    const vital = await screen.findByLabelText("Taux de service — Vitale (%)");
    expect(vital).toHaveValue("99");
    await user.clear(vital);
    await user.type(vital, "99,5");
    await user.clear(screen.getByLabelText("Délai par défaut — Vitale (jours)"));
    await user.type(screen.getByLabelText("Délai par défaut — Vitale (jours)"), "45");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]).toMatchObject({
      service_levels: { VITAL: 0.995 },
      default_lead_days: { VITAL: 45 },
      holding_rate: 0.2,
    });
  });

  it("le technicien ne voit pas « Appliquer »", async () => {
    detail = replenishment({ can_change: false });
    const { section } = await openTab(readerFixture);
    expect(await within(section).findByText(/z = 2,33/)).toBeInTheDocument();
    expect(within(section).queryByRole("button", { name: "Appliquer" })).toBeNull();
    expect(within(section).queryByRole("button", { name: "Forcer mes valeurs" })).toBeNull();
  });

  it("« Créer les DA » envoie les lignes cochées ; une ligne avec DA ouverte n'a pas de case", async () => {
    mockApi();
    const { user } = renderWithRouter("/stock/proposals");
    const table = await screen.findByRole("table", {
      name: "Propositions de réapprovisionnement",
    });
    const open = within(table).getByText("MEC-ROU-00002").closest("tr")!;
    expect(within(open).queryByRole("checkbox")).toBeNull();
    expect(within(open).getByText("DA-2026-00042")).toBeInTheDocument();
    await user.click(within(table).getByRole("checkbox", { name: "Choisir MEC-ROU-00001" }));
    await user.click(screen.getByRole("button", { name: "Créer la DA (1 ligne)" }));
    await waitFor(() => expect(createdKeys).toEqual([{ keys: [`line:${LINE}`] }]));
  });

  it("propositions : tuile par motif, « Tout sélectionner », barre de sélection (bloc 5.2)", async () => {
    mockApi();
    server.use(
      http.get("*/api/v1/replenishment/proposals/", () =>
        HttpResponse.json([
          proposal(),
          proposal({
            key: "line:other",
            item_code: "MEC-ROU-00002",
            item_name: "Roulement 6206",
            open_request: { id: REQUEST, code: "DA-2026-00042", status: "DRAFT" },
          }),
          proposal({
            key: "line:vital",
            reason: "SAFETY_STOCK",
            item_code: "MEC-POM-00001",
            item_name: "Pompe doseuse",
            urgent: true,
          }),
        ]),
      ),
    );
    const { user } = renderWithRouter("/stock/proposals");
    const table = await screen.findByRole("table", {
      name: "Propositions de réapprovisionnement",
    });
    expect(within(table).getAllByRole("row")).toHaveLength(4);
    await user.click(screen.getByRole("button", { name: /Sous le stock de sécurité/ }));
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: /Sous le stock de sécurité/ }));
    await user.click(within(table).getByRole("checkbox", { name: "Tout sélectionner" }));
    expect(screen.getByText("2 lignes sélectionnées")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Créer les DA (2 lignes)" }));
    await waitFor(() => expect(createdKeys).toEqual([{ keys: ["line:vital", `line:${LINE}`] }]));
  });

  it("la page des risques liste la pièce vitale à source unique", async () => {
    mockApi();
    const { user } = renderWithRouter("/purchasing/supply-risks");
    const table = await screen.findByRole("table", { name: "Risques d'approvisionnement" });
    const row = within(table).getByText("MEC-POM-00001").closest("tr")!;
    expect(within(row).getByText("Hydro Sfax")).toBeInTheDocument();
    expect(within(row).getByText("Source unique")).toBeInTheDocument();
    // Bloc 5.2 : la tuile « sans fournisseur agréé » (vide) filtre le tableau.
    await user.click(screen.getByRole("button", { name: /Pièces vitales sans fournisseur agréé/ }));
    expect(screen.getByText("Aucune.")).toBeInTheDocument();
  });
});

describe("risques fusionnés par pièce (bloc 5.2)", () => {
  it("une pièce présente dans deux listes a une ligne et deux pastilles", async () => {
    tokenStore.set("token");
    const risk = {
      item: SKF_ID,
      item_code: "MEC-POM-00001",
      item_name: "Pompe doseuse",
      criticality: "VITAL",
      is_strategic: true,
      supplier: REQUEST,
      supplier_name: "Hydro Sfax",
      is_import: true,
    };
    mockApi();
    server.use(
      http.get("*/api/v1/supply-risks/", () =>
        HttpResponse.json({
          single_source: [risk],
          no_approved_supplier: [],
          long_lead_time: [{ ...risk, lead_time_days: 90 }],
        }),
      ),
    );
    renderWithRouter("/purchasing/supply-risks");
    const table = await screen.findByRole("table", { name: "Risques d'approvisionnement" });
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    expect(within(table).getByText("Source unique")).toBeInTheDocument();
    expect(within(table).getByText(/Délai long · 90 jours/)).toBeInTheDocument();
  });
});
