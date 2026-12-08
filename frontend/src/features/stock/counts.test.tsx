import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { bearings, mechanical } from "@/features/items/fixtures";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const STORE = "0193a1b2-0000-7000-8000-000000000c01";
const COUNT = "0193a1b2-0000-7000-8000-000000000c11";
const LINE_1 = "0193a1b2-0000-7000-8000-000000000c21";
const LINE_2 = "0193a1b2-0000-7000-8000-000000000c22";
const ITEM_1 = "0193a1b2-0000-7000-8000-000000000c31";
const ITEM_2 = "0193a1b2-0000-7000-8000-000000000c32";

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
  bins_count: 0,
};

const storekeeperFixture: Me = {
  ...technicianFixture,
  roles: [{ code: "storekeeper", name: "Magasinier", site_id: SITE_SFX }],
  permissions: {
    [SITE_SFX]: [
      "core.view_site",
      ...READER_PERMISSIONS,
      "inventory.view_itemstock",
      "inventory.view_warehouse",
      "inventory.view_bin",
      "inventory.view_stockcount",
      "inventory.add_stockcount",
      "inventory.change_stockcount",
    ],
  },
};

function countLine(overrides: Record<string, unknown> = {}) {
  return {
    id: LINE_1,
    item: ITEM_1,
    item_code: "MEC-ROU-00011",
    item_name: "Roulement 6205-2RS",
    stock_unit: "pce",
    bin_code: "A-01-01",
    lot: null,
    lot_number: null,
    lot_expires_on: null,
    counted_qty: null,
    counted_by_name: null,
    counted_at: null,
    expected_qty: null,
    variance: null,
    variance_value: null,
    adjustment: null,
    ...overrides,
  };
}

function stockCount(overrides: Record<string, unknown> = {}) {
  return {
    id: COUNT,
    code: "INV-2026-00004",
    warehouse: STORE,
    warehouse_code: "MAG-SFX",
    warehouse_name: "Magasin central",
    site: SITE_SFX,
    mode: "ON_DEMAND",
    status: "IN_PROGRESS",
    planned_on: "2026-11-20",
    selection: {},
    counted_at: null,
    validated_by_name: null,
    validated_at: null,
    comment: "",
    created_by_name: "Sami Gharbi",
    created_at: "2026-11-15T08:00:00Z",
    lines_count: 2,
    counted_lines: 0,
    variance_lines: null,
    variance_value: null,
    can_validate: false,
    lines: [
      countLine(),
      countLine({
        id: LINE_2,
        item: ITEM_2,
        item_code: "MEC-COU-00003",
        item_name: "Courroie SPZ 1250",
        bin_code: "B-02-01",
      }),
    ],
    ...overrides,
  };
}

describe("inventaires", () => {
  let created: unknown[];
  let previewed: unknown[];
  let recorded: unknown[];
  let validated: unknown[];
  let detail: ReturnType<typeof stockCount>;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    created = [];
    previewed = [];
    recorded = [];
    validated = [];
    detail = stockCount();
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/warehouses/", () => HttpResponse.json(page([warehouse]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/warehouses/:id/bins/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
      http.get("*/api/v1/stock/count-due/", () =>
        HttpResponse.json([
          {
            warehouse: STORE,
            warehouse_code: "MAG-SFX",
            warehouse_name: "Magasin central",
            A: 3,
            B: 5,
            C: 9,
            unclassified: 2,
            total: 19,
          },
        ]),
      ),
      http.get("*/api/v1/stock-counts/", () => HttpResponse.json(page([stockCount()]))),
      http.get("*/api/v1/stock-counts/:id/", () => HttpResponse.json(detail)),
      http.post("*/api/v1/stock-counts/preview/", async ({ request }) => {
        previewed.push(await request.json());
        return HttpResponse.json({
          count: 14,
          lines: [
            {
              item: ITEM_1,
              item_code: "MEC-ROU-00011",
              item_name: "Roulement 6205-2RS",
              bin_code: "A-01-01",
              lot_number: null,
            },
          ],
        });
      }),
      http.post("*/api/v1/stock-counts/", async ({ request }) => {
        created.push(await request.json());
        return HttpResponse.json(stockCount({ status: "DRAFT" }), { status: 201 });
      }),
      http.post("*/api/v1/stock-counts/:id/lines/:lineId/count/", async ({ request, params }) => {
        recorded.push({ line: params.lineId, body: await request.json() });
        return HttpResponse.json(countLine({ counted_qty: "8.000" }));
      }),
      http.post("*/api/v1/stock-counts/:id/validate/", async ({ request }) => {
        validated.push(await request.json());
        return HttpResponse.json(stockCount({ status: "VALIDATED", can_validate: true }));
      }),
      http.get("*/api/v1/scan/", () =>
        HttpResponse.json({
          kind: "item",
          id: ITEM_2,
          code: "MEC-COU-00003",
          label: "Courroie SPZ 1250",
          item: ITEM_2,
        }),
      ),
    );
  });

  it("montre les lignes à compter par classe et par magasin", async () => {
    renderWithRouter("/stock/counts");
    const table = await screen.findByRole("table", { name: "À compter" });
    const row = (await within(table).findByText("MAG-SFX")).closest("tr")!;
    expect(
      within(row)
        .getAllByRole("cell")
        .map((cell) => cell.textContent),
    ).toEqual(["MAG-SFX · Magasin central", "3", "5", "9", "2", "19"]);
    expect(await screen.findByText("INV-2026-00004")).toBeInTheDocument();
  });

  it("lance un inventaire à la demande sur une famille après l'aperçu", async () => {
    const { user } = renderWithRouter("/stock/counts");
    await user.click(await screen.findByRole("button", { name: "Lancer un inventaire" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Magasin"), STORE);
    await user.selectOptions(within(dialog).getByLabelText("Mode"), "ON_DEMAND");
    await user.selectOptions(within(dialog).getByLabelText("Famille"), mechanical.id);
    expect(await within(dialog).findByText("14 lignes")).toBeInTheDocument();
    expect(previewed.at(-1)).toEqual({
      warehouse: STORE,
      mode: "ON_DEMAND",
      selection: { categories: [mechanical.id] },
    });
    await user.click(within(dialog).getByRole("button", { name: "Lancer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toEqual({
      warehouse: STORE,
      mode: "ON_DEMAND",
      selection: { categories: [mechanical.id] },
    });
  });

  it("le magasinier compte à l'aveugle : ni attendu ni écart", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(storekeeperFixture)));
    renderWithRouter(`/stock/counts/${COUNT}`);
    expect(await screen.findByText("Roulement 6205-2RS")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Attendu" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Écart" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Valider les écarts" })).not.toBeInTheDocument();
    expect(screen.getByText("0 / 2 comptées")).toBeInTheDocument();
  });

  it("un scan met la ligne de l'article en tête", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(storekeeperFixture)));
    const { user } = renderWithRouter(`/stock/counts/${COUNT}`);
    await screen.findByText("Roulement 6205-2RS");
    await user.type(screen.getByLabelText("Code scanné"), "ITEM:MEC-COU-00003{Enter}");
    await waitFor(() => {
      const rows = screen.getAllByRole("row").slice(1);
      expect(within(rows[0]).getByText("Courroie SPZ 1250")).toBeInTheDocument();
    });
    expect(screen.getByLabelText("Compté — MEC-COU-00003")).toHaveFocus();
  });

  it("la quantité saisie est envoyée à la sortie du champ", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(storekeeperFixture)));
    const { user } = renderWithRouter(`/stock/counts/${COUNT}`);
    const field = await screen.findByLabelText("Compté — MEC-ROU-00011");
    await user.type(field, "8");
    await user.tab();
    await waitFor(() => expect(recorded).toHaveLength(1));
    expect(recorded[0]).toEqual({ line: LINE_1, body: { counted_qty: "8" } });
  });

  it("le responsable voit l'écart en TND et confirme la validation", async () => {
    detail = stockCount({
      status: "COUNTED",
      can_validate: true,
      counted_lines: 2,
      variance_lines: 1,
      variance_value: "-12.000",
      lines: [
        countLine({
          counted_qty: "8.000",
          expected_qty: "10.000",
          variance: "-2.000",
          variance_value: "-12.000",
        }),
        countLine({
          id: LINE_2,
          item: ITEM_2,
          item_code: "MEC-COU-00003",
          item_name: "Courroie SPZ 1250",
          counted_qty: "4.000",
          expected_qty: "4.000",
          variance: "0.000",
          variance_value: "0.000",
        }),
      ],
    });
    const { user } = renderWithRouter(`/stock/counts/${COUNT}`);
    expect(await screen.findByRole("columnheader", { name: "Attendu" })).toBeInTheDocument();
    const row = screen.getByText("Roulement 6205-2RS").closest("tr")!;
    expect(within(row).getByText(/12,000 TND/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Valider les écarts" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/12,000 TND/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Valider" }));
    await waitFor(() => expect(validated).toHaveLength(1));
  });
});
