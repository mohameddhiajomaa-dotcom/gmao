import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { item } from "./fixtures";

const ITEM = "0193a1b2-0000-7000-8000-000000000b11";
const WAREHOUSE = "0193a1b2-0000-7000-8000-000000000b21";
const WO = "0193a1b2-0000-7000-8000-000000000b31";

const movement = (overrides: Record<string, unknown>) => ({
  id: "m1",
  movement_type: "ISSUE",
  item: ITEM,
  item_code: "MEC-ROU-00011",
  item_name: "Roulement",
  warehouse: WAREHOUSE,
  warehouse_code: "MAG-SFX",
  quantity: "-3.000",
  unit_cost: "6.0000",
  total_cost: "-18.000",
  qty_after: "7.000",
  average_cost_after: "6.0000",
  work_order: WO,
  work_order_code: "OT-2026-00142",
  work_order_part: null,
  asset: null,
  asset_code: null,
  cost_center: null,
  cost_center_code: null,
  lot: null,
  lot_number: null,
  transfer_group: null,
  reason: null,
  reason_label: null,
  comment: "",
  performed_by_name: "Rim Ayari",
  performed_at: "2026-11-10T08:00:00Z",
  ...overrides,
});

describe("onglet Mouvements de la pièce (bloc 5.2)", () => {
  let journal: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    journal = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(item({ id: ITEM }))),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/stock-movements/item-summary/", () =>
        HttpResponse.json({
          totals: { entries: "14.000", exits: "3.000", adjustments: "-1.000" },
          series: [
            {
              warehouse: WAREHOUSE,
              warehouse_code: "MAG-SFX",
              points: [
                { at: "2026-11-01T08:00:00Z", qty_after: "10.000" },
                { at: "2026-11-10T08:00:00Z", qty_after: "7.000" },
              ],
            },
          ],
        }),
      ),
      http.get("*/api/v1/stock-movements/", ({ request }) => {
        journal.push(new URL(request.url).searchParams);
        return HttpResponse.json(
          page([
            movement({}),
            movement({
              id: "m2",
              movement_type: "RECEIPT",
              quantity: "10.000",
              qty_after: "10.000",
              work_order: null,
              work_order_code: null,
              performed_at: "2026-11-01T08:00:00Z",
            }),
          ]),
        );
      }),
    );
  });

  it("totaux, journal signé avec lien vers l'OT, filtre par type", async () => {
    const { user } = renderWithRouter(`/items/${ITEM}?tab=movements`);
    const entries = (await screen.findByText("Entrées")).parentElement!;
    await waitFor(() => expect(entries).toHaveTextContent("+14"));
    const table = await screen.findByRole("table", { name: "Journal des mouvements" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("−3");
    expect(within(rows[0]).getByRole("link", { name: "OT-2026-00142" })).toBeInTheDocument();
    expect(rows[1]).toHaveTextContent("+10");
    await user.selectOptions(screen.getByLabelText("Type"), "ISSUE");
    await waitFor(() => expect(journal.at(-1)?.get("movement_type")).toBe("ISSUE"));
    await user.click(screen.getByRole("button", { name: "30 jours" }));
    await waitFor(() => expect(journal.at(-1)?.get("date_from")).toBeTruthy());
  });
});
