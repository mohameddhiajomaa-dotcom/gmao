import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const STORE = "0193a1b2-0000-7000-8000-000000000a01";
const ITEM = "0193a1b2-0000-7000-8000-000000000a11";
const LINE = "0193a1b2-0000-7000-8000-000000000a21";
const BIN = "0193a1b2-0000-7000-8000-000000000a31";
const SOON = new Date(Date.now() + 10 * 86_400_000).toISOString().slice(0, 10);

const warehouse = {
  id: STORE,
  site: SITE_SFX,
  site_code: "SFX",
  code: "MAG-SFX",
  name: "Magasin central",
  manager: null,
  manager_name: null,
  is_default: true,
  is_active: true,
  bins_count: 1,
};

function line(overrides: Record<string, unknown> = {}) {
  return {
    id: LINE,
    item: ITEM,
    item_code: "MEC-ROU-00011",
    item_name: "Roulement 6205-2RS",
    stock_unit: "pce",
    tracking: "LOT",
    warehouse: STORE,
    warehouse_code: "MAG-SFX",
    site: SITE_SFX,
    default_bin: null,
    default_bin_code: "A-01-01",
    qty_on_hand: "20.000",
    qty_reserved: "5.000",
    qty_available: "15.000",
    qty_on_order: "12.000",
    average_cost: "6.0000",
    value: "120.000",
    last_movement_at: null,
    last_issue_at: null,
    lots: [
      {
        lot: "0193a1b2-0000-7000-8000-000000000a41",
        number: "GR-2611",
        expires_on: SOON,
        quantity: "20.000",
        expired: false,
      },
    ],
    ...overrides,
  };
}

describe("stock", () => {
  let issued: unknown[];
  let stockQueries: URLSearchParams[];
  let issueReply: { status: number; body: Record<string, unknown> };

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    issued = [];
    stockQueries = [];
    issueReply = { status: 200, body: { movements: [], served: "3.000", shortfall: "0.000" } };
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/warehouses/", () => HttpResponse.json(page([warehouse]))),
      http.get("*/api/v1/stock/", ({ request }) => {
        stockQueries.push(new URL(request.url).searchParams);
        return HttpResponse.json(page([line()]));
      }),
      http.get("*/api/v1/stock/summary/", () =>
        HttpResponse.json({ value: "1250.500", below_safety: 2, below_reorder: 5, expiring: 1 }),
      ),
      http.get("*/api/v1/stock-movements/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lots/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/scan/", () =>
        HttpResponse.json({
          kind: "item",
          id: ITEM,
          code: "MEC-ROU-00011",
          label: "Roulement 6205-2RS",
          item: ITEM,
        }),
      ),
      http.post("*/api/v1/stock-movements/issue/", async ({ request }) => {
        issued.push(await request.json());
        return HttpResponse.json(issueReply.body, { status: issueReply.status });
      }),
    );
  });

  it("affiche disponible = physique − réservé, la valeur et les lots qui périment", async () => {
    renderWithRouter("/stock");
    const row = (await screen.findByText("MEC-ROU-00011")).closest("tr")!;
    expect(within(row).getByText("15")).toBeInTheDocument();
    expect(within(row).getByText("120,000")).toBeInTheDocument();
    expect(within(row).getByText(/Périme bientôt/)).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "En commande" })).toBeInTheDocument();
    expect(within(row).getByText("12")).toBeInTheDocument();
  });

  async function openIssue() {
    const result = renderWithRouter("/stock");
    await result.user.click(await screen.findByRole("button", { name: "Sortie" }));
    const dialog = await screen.findByRole("dialog");
    await result.user.type(
      within(dialog).getByLabelText("Code scanné"),
      "ITEM:MEC-ROU-00011{Enter}",
    );
    await within(dialog).findByText(/MEC-ROU-00011/);
    await result.user.selectOptions(within(dialog).getByLabelText("Magasin"), STORE);
    await result.user.type(within(dialog).getByLabelText("Quantité"), "3");
    return { ...result, dialog };
  }

  it("une sortie sans imputation montre la règle 7", async () => {
    issueReply = {
      status: 400,
      body: {
        type: "validation_error",
        code: "invalid",
        detail: "Données invalides.",
        errors: {
          imputation: ["Imputez la sortie à un OT et une machine, ou à un centre de coût."],
        },
      },
    };
    const { user, dialog } = await openIssue();
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Imputez la sortie à un OT et une machine, ou à un centre de coût.",
    );
    expect(issued[0]).toMatchObject({ item: ITEM, warehouse: STORE, quantity: "3" });
  });

  it("une sortie servie en partie signale la rupture", async () => {
    issueReply = { status: 200, body: { movements: [], served: "16.000", shortfall: "14.000" } };
    const { user, dialog } = await openIssue();
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("Rupture : 14 manquants")).toBeInTheDocument();
  });

  it("le magasinier voit « Entrée » dans « Autre mouvement » (bloc 5.1)", async () => {
    const { user } = renderWithRouter("/stock");
    await user.click(await screen.findByRole("button", { name: "Autre mouvement" }));
    expect(await screen.findByRole("menuitem", { name: "Entrée" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Transfert" })).toBeInTheDocument();
  });

  it("tuiles de synthèse : un clic filtre la liste sous le stock de sécurité (bloc 5.1)", async () => {
    const { user } = renderWithRouter("/stock");
    const tile = await screen.findByRole("button", { name: /Sous le stock de sécurité/ });
    await waitFor(() => expect(tile).toHaveTextContent("2"));
    expect(screen.getByText(/1.250,500/)).toBeInTheDocument();
    await user.click(tile);
    await waitFor(() =>
      expect(JSON.parse(stockQueries.at(-1)!.get("where") ?? "{}")).toEqual({
        op: "and",
        rules: [{ field: "alert", operator: "in", value: ["safety"] }],
      }),
    );
    expect(screen.getByRole("navigation", { name: "Stock et pièces" })).toBeInTheDocument();
  });

  it("le technicien n'a ni entrée ni sortie libre", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...technicianFixture,
          permissions: {
            [SITE_SFX]: [
              ...technicianFixture.permissions[SITE_SFX],
              "inventory.view_itemstock",
              "inventory.view_warehouse",
            ],
          },
        }),
      ),
    );
    renderWithRouter("/stock");
    await screen.findByText("MEC-ROU-00011");
    expect(screen.queryByRole("button", { name: "Autre mouvement" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sortie" })).not.toBeInTheDocument();
  });

  it("génère des emplacements et imprime leurs étiquettes", async () => {
    const generated: unknown[] = [];
    const printed: unknown[] = [];
    URL.createObjectURL = vi.fn(() => "blob:labels");
    URL.revokeObjectURL = vi.fn();
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    server.use(
      http.get("*/api/v1/warehouses/:id/bins/", () =>
        HttpResponse.json(
          page([
            {
              id: BIN,
              aisle: "A",
              rack: "01",
              level: "01",
              slot: "",
              code: "A-01-01",
              is_active: true,
            },
          ]),
        ),
      ),
      http.post("*/api/v1/warehouses/:id/bins/generate/", async ({ request }) => {
        generated.push(await request.json());
        return HttpResponse.json({ created: 36 });
      }),
      http.post("*/api/v1/bins/labels/", async ({ request }) => {
        printed.push(await request.json());
        return new HttpResponse("%PDF-1.7", { headers: { "Content-Type": "application/pdf" } });
      }),
    );
    const { user } = renderWithRouter("/administration/warehouses");
    await user.click(await screen.findByRole("button", { name: "Générer des emplacements" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Générer des emplacements" }));
    await waitFor(() =>
      expect(generated).toEqual([{ aisles: "A-C", racks: 4, levels: 3, slots: 0 }]),
    );
    await user.click(await screen.findByLabelText("Étiquette de A-01-01"));
    await user.click(screen.getByRole("button", { name: "Imprimer les étiquettes" }));
    await waitFor(() => expect(printed).toEqual([{ bins: [BIN] }]));
    await waitFor(() => expect(open).toHaveBeenCalled());
    open.mockRestore();
  });

  it("un clic sur un emplacement montre les articles qui y sont rangés (bloc 5.2)", async () => {
    server.use(
      http.get("*/api/v1/warehouses/:id/bins/", () =>
        HttpResponse.json(
          page([
            {
              id: BIN,
              aisle: "A",
              rack: "01",
              level: "01",
              slot: "",
              code: "A-01-01",
              is_active: true,
              items_count: 1,
            },
            {
              id: "empty",
              aisle: "A",
              rack: "01",
              level: "02",
              slot: "",
              code: "A-01-02",
              is_active: true,
              items_count: 0,
            },
          ]),
        ),
      ),
      http.get("*/api/v1/warehouses/:id/bins/:bin/contents/", ({ params }) =>
        HttpResponse.json(
          params.bin === BIN
            ? [
                {
                  item: ITEM,
                  item_code: "MEC-ROU-00011",
                  item_name: "Roulement 6205-2RS",
                  stock_unit: "pce",
                  qty_on_hand: "20.000",
                  qty_available: "15.000",
                  lots: [{ number: "GR-2611", quantity: "20.000", expires_on: null }],
                },
              ]
            : [],
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/warehouses");
    await user.click(await screen.findByRole("button", { name: "Contenu de A-01-01" }));
    const panel = await screen.findByRole("region", { name: "Contenu de A-01-01" });
    expect(await within(panel).findByText("Roulement 6205-2RS")).toBeInTheDocument();
    expect(within(panel).getByText(/GR-2611/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Contenu de A-01-02" }));
    expect(await screen.findByText("Aucun article rangé ici.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Emplacements occupés" }));
    expect(screen.queryByRole("button", { name: "Contenu de A-01-02" })).toBeNull();
  });

  it("la fiche article montre son stock et ses lots", async () => {
    const { item } = await import("@/features/items/fixtures");
    server.use(
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(item({ id: ITEM }))),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
    );
    const { user } = renderWithRouter(`/items/${ITEM}`);
    await user.click(await screen.findByRole("tab", { name: "Stock" }));
    const lots = await screen.findByRole("list", { name: "Lots" });
    expect(within(lots).getByText("GR-2611")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Par magasin" })).toBeInTheDocument();
  });
});
