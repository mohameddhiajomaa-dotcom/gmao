import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ITEM = "0193a1b2-0000-7000-8000-000000000d01";
const REQUEST = "0193a1b2-0000-7000-8000-000000000d02";
const ORDER = "0193a1b2-0000-7000-8000-000000000d03";
const COUNT = "0193a1b2-0000-7000-8000-000000000d04";

function row(kind: string, id: string, code: string, title: string) {
  return {
    id,
    kind,
    code,
    title,
    detail: "",
    state: "",
    state_label: "",
    color: "",
    date: null,
    overdue: false,
  };
}

const WIDGETS: Record<string, { title: string; body: Record<string, unknown> }> = {
  stock_alerts: {
    title: "Stock sous les seuils",
    body: { total: 3, items: [row("spare_part", ITEM, "ELE-CAP-00001", "Capteur de niveau")] },
  },
  purchase_requests_to_process: {
    title: "DA à traiter",
    body: { total: 1, items: [row("purchase_request", REQUEST, "DA-2026-00031", "Seuil")] },
  },
  late_orders: {
    title: "Commandes en retard ou à risque",
    body: { total: 1, items: [row("purchase_order", ORDER, "BC-2026-00012", "Roulement")] },
  },
  counts_to_do: {
    title: "Inventaires à faire",
    body: { total: 1, items: [row("stock_count", COUNT, "INV-2026-00004", "MAG-P")] },
  },
  supplier_on_time: {
    title: "Livraisons fournisseurs à temps",
    body: {
      total: 40,
      items: [],
      values: [
        { key: "on_time_rate", label: "Ponctualité", value: 0.92, unit: "%" },
        { key: "conformity_rate", label: "Conformité", value: 0.97, unit: "%" },
      ],
    },
  },
};

describe("widgets du stock et des achats", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/dashboard/", () =>
        HttpResponse.json({
          widgets: Object.entries(WIDGETS).map(([code, { title }]) => ({
            code,
            title,
            visible: true,
            fields: ["site"],
          })),
        }),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/", ({ params }) => {
        const code = String(params.code);
        return HttpResponse.json({
          code,
          title: WIDGETS[code].title,
          items: [],
          values: [],
          ...WIDGETS[code].body,
        });
      }),
    );
  });

  async function region(name: string) {
    renderWithRouter("/");
    return screen.findByRole("region", { name });
  }

  it("ouvre la fiche de la pièce et la liste du stock sous les seuils", async () => {
    const card = await region("Stock sous les seuils");
    expect(await within(card).findByRole("link", { name: /ELE-CAP-00001/ })).toHaveAttribute(
      "href",
      `/items/${ITEM}?tab=replenishment`, // audit, défaut 104
    );
    expect(within(card).getByRole("link", { name: "Voir tout (3)" })).toHaveAttribute(
      "href",
      "/stock?alert=below_reorder_point",
    );
  });

  it("ouvre la DA, le BC et l'inventaire", async () => {
    renderWithRouter("/");
    const requests = await screen.findByRole("region", { name: "DA à traiter" });
    expect(await within(requests).findByRole("link", { name: /DA-2026-00031/ })).toHaveAttribute(
      "href",
      `/purchasing/requests/${REQUEST}`,
    );
    const orders = screen.getByRole("region", { name: "Commandes en retard ou à risque" });
    expect(await within(orders).findByRole("link", { name: /BC-2026-00012/ })).toHaveAttribute(
      "href",
      `/purchasing/orders/${ORDER}`,
    );
    const counts = screen.getByRole("region", { name: "Inventaires à faire" });
    expect(await within(counts).findByRole("link", { name: /INV-2026-00004/ })).toHaveAttribute(
      "href",
      `/stock/counts/${COUNT}`,
    );
  });

  it("affiche la ponctualité en pourcentage", async () => {
    const card = await region("Livraisons fournisseurs à temps");
    await waitFor(() => expect(within(card).getByText(/92/)).toBeInTheDocument());
    expect(within(card).getByText("Ponctualité")).toBeInTheDocument();
  });

  it("le stock filtré s'ouvre depuis l'adresse", async () => {
    let query: URLSearchParams | undefined;
    server.use(
      http.get("*/api/v1/stock/", ({ request }) => {
        query = new URL(request.url).searchParams;
        return HttpResponse.json(page([]));
      }),
      http.get("*/api/v1/warehouses/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([]))),
    );
    renderWithRouter("/stock?alert=below_reorder_point");
    // Bloc 5.1 : le lien devient une règle du filtre sur mesure.
    await waitFor(() =>
      expect(JSON.parse(query?.get("where") ?? "{}")).toEqual({
        op: "and",
        rules: [{ field: "alert", operator: "in", value: ["reorder"] }],
      }),
    );
  });
});
