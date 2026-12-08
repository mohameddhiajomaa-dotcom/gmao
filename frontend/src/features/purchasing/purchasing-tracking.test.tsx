import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { workOrder, WO_ID } from "@/features/work-orders/fixtures";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ORDER = "0193a1b2-0000-7000-8000-000000000d21";
const ORDER_LINE = "0193a1b2-0000-7000-8000-000000000d31";
const LOCAL = "0193a1b2-0000-7000-8000-000000000d41";
const PART = "0193a1b2-0000-7000-8000-000000000d61";

const storekeeperFixture: Me = {
  ...technicianFixture,
  email: "magasinier@demo.gmao",
  roles: [{ code: "storekeeper", name: "Magasinier", site_id: SITE_SFX }],
  permissions: {
    [SITE_SFX]: [
      ...READER_PERMISSIONS,
      "purchasing.view_purchaseorder",
      "purchasing.view_shipment",
      "purchasing.add_shipment",
      "purchasing.change_shipment",
      "purchasing.view_receipt",
      "purchasing.add_receipt",
    ],
  },
};

function line(overrides: Record<string, unknown> = {}) {
  return {
    id: ORDER_LINE,
    item: null,
    item_code: "MEC-ROU-00001",
    description: "Roulement 6205-2RS",
    supplier_reference: null,
    quantity_ordered: "10.000",
    quantity_received: "0.000",
    unit_price: "18.5000",
    vat_rate: "19.00",
    amount: "185.000",
    warehouse: null,
    warehouse_code: "MAG-SFX",
    work_order: null,
    work_order_code: null,
    requested_on: null,
    request_codes: ["DA-2026-00007"],
    initial_promised_on: null,
    promised_on: null,
    expected_on: null,
    reschedule_count: 0,
    tracking_status: "AWAITING_CONFIRMATION",
    reminder_count: 0,
    last_reminder_at: null,
    needed_on: null,
    late_days: 0,
    is_at_risk: false,
    next_reminder_on: "2026-11-12",
    unit_cost_tnd: "18.5000",
    amount_tnd: "185.000",
    quantity_rejected: "0.000",
    ...overrides,
  };
}

function order(overrides: Record<string, unknown> = {}, lineOverrides = {}) {
  return {
    id: ORDER,
    site: SITE_SFX,
    site_code: "SFX",
    code: "BC-2026-00003",
    supplier: LOCAL,
    supplier_name: "Sotu Roulements",
    supplier_status: "APPROVED",
    supplier_contact: null,
    recipients: ["salma@soturoul.tn"],
    buyer_name: "Leila Haddad",
    status: "SENT",
    ordered_on: "2026-11-10",
    sent_at: "2026-11-10T09:00:00Z",
    supplier_order_ref: "",
    confirmed_at: null,
    requested_delivery_on: null,
    currency: "TND",
    exchange_rate: "1.000000",
    incoterm: "",
    shipping_fee: "0.000",
    payment_terms: "",
    total_excl_tax: "185.000",
    total_tax: "35.150",
    total_incl_tax: "220.150",
    total_excl_tax_tnd: "185.000",
    total_incl_tax_tnd: "220.150",
    notes: "",
    cancel_reason: "",
    created_at: "2026-11-10T08:00:00Z",
    lines: [line(lineOverrides)],
    ...overrides,
  };
}

const confirmedLine = {
  initial_promised_on: "2026-11-20",
  promised_on: "2026-11-20",
  expected_on: "2026-11-20",
  tracking_status: "CONFIRMED",
};

function capture(method: "post" | "patch", path: string, reply: () => object, status = 200) {
  const calls: unknown[] = [];
  server.use(
    http[method](`*/api/v1/${path}`, async ({ request: incoming }) => {
      const text = await incoming.text();
      calls.push(text ? JSON.parse(text) : null);
      return HttpResponse.json(reply(), { status });
    }),
  );
  return calls;
}

function useMe(me: Me) {
  server.use(http.get("*/api/v1/me/", () => HttpResponse.json(me)));
}

describe("suivi des commandes", () => {
  let current: ReturnType<typeof order>;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    current = order();
    useMe(meFixture);
    server.use(
      http.get("*/api/v1/purchase-orders/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/purchase-orders/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/purchase-orders/:id/follow-ups/", () => HttpResponse.json([])),
      http.get("*/api/v1/purchase-orders/:id/shipments/", () => HttpResponse.json([])),
      http.get("*/api/v1/purchase-orders/:id/receipts/", () => HttpResponse.json([])),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(page([{ id: LOCAL, code: "SOTUROUL", name: "Sotu Roulements" }])),
      ),
    );
  });

  it("enregistre l'accusé de réception avec la date promise de chaque ligne", async () => {
    const confirmed = capture("post", "purchase-orders/:id/confirm/", () => {
      current = order({ status: "CONFIRMED", supplier_order_ref: "AR-55821" }, confirmedLine);
      return current;
    });
    const { user } = renderWithRouter(`/purchasing/orders/${ORDER}`);
    await user.click(await screen.findByRole("button", { name: "Accusé de réception" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("N° d'accusé de réception"), "AR-55821");
    await user.type(
      within(dialog).getByLabelText("Date promise de MEC-ROU-00001 Roulement 6205-2RS"),
      "2026-11-20",
    );
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() =>
      expect(confirmed).toEqual([
        { supplier_order_ref: "AR-55821", lines: [{ id: ORDER_LINE, promised_on: "2026-11-20" }] },
      ]),
    );
  });

  it("refuse un report sans motif", async () => {
    current = order({ status: "CONFIRMED" }, confirmedLine);
    const rescheduled = capture("post", "purchase-orders/:order_pk/lines/:id/reschedule/", () =>
      line({ ...confirmedLine, promised_on: "2026-11-27", reschedule_count: 1 }),
    );
    const { user } = renderWithRouter(`/purchasing/orders/${ORDER}`);
    await user.click(
      await screen.findByRole("button", { name: "Reporter MEC-ROU-00001 Roulement 6205-2RS" }),
    );
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nouvelle date"), "2026-11-27");
    await user.click(within(dialog).getByRole("button", { name: "Reporter" }));
    expect(await within(dialog).findByText("Indiquez le motif du report.")).toBeInTheDocument();
    expect(rescheduled).toHaveLength(0);
    await user.type(within(dialog).getByLabelText("Motif du report"), "Rupture usine");
    await user.click(within(dialog).getByRole("button", { name: "Reporter" }));
    await waitFor(() =>
      expect(rescheduled).toEqual([{ new_promised_on: "2026-11-27", reason: "Rupture usine" }]),
    );
  });

  it("affiche le report dans le journal avec les deux dates", async () => {
    current = order({ status: "CONFIRMED" }, confirmedLine);
    server.use(
      http.get("*/api/v1/purchase-orders/:id/follow-ups/", () =>
        HttpResponse.json([
          {
            id: "0193a1b2-0000-7000-8000-000000000d71",
            event_type: "DATE_CHANGED",
            channel: "",
            is_automatic: false,
            line: ORDER_LINE,
            line_label: "MEC-ROU-00001",
            contact: null,
            contact_name: null,
            old_date: "2026-11-20",
            new_date: "2026-11-27",
            comment: "Rupture usine",
            author_name: "Leila Haddad",
            occurred_at: "2026-11-12T09:00:00Z",
          },
        ]),
      ),
    );
    renderWithRouter(`/purchasing/orders/${ORDER}`);
    const journal = await screen.findByRole("list", { name: "Journal de suivi" });
    await waitFor(() => expect(journal).toHaveTextContent("Report"));
    expect(journal).toHaveTextContent("20/11/2026");
    expect(journal).toHaveTextContent("27/11/2026");
    expect(journal).toHaveTextContent("Rupture usine");
  });

  it("le magasinier annonce une expédition mais n'enregistre pas l'accusé", async () => {
    useMe(storekeeperFixture);
    renderWithRouter(`/purchasing/orders/${ORDER}`);
    expect(
      await screen.findByRole("button", { name: "Annoncer une expédition" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accusé de réception" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Relancer maintenant" })).toBeNull();
  });

  it("le filtre fournisseur porte sur tous les tiers (audit, défaut 72)", async () => {
    const sizes: (string | null)[] = [];
    server.use(
      http.get("*/api/v1/order-tracking/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", ({ request: incoming }) => {
        sizes.push(new URL(incoming.url).searchParams.get("page_size"));
        return HttpResponse.json(page([]));
      }),
    );
    renderWithRouter("/purchasing/tracking");
    await waitFor(() => expect(sizes).toContain("200"));
  });

  it("filtre le suivi sur les lignes en retard", async () => {
    const queries: string[] = [];
    server.use(
      http.get("*/api/v1/order-tracking/", ({ request: incoming }) => {
        queries.push(new URL(incoming.url).search);
        return HttpResponse.json(
          page([
            {
              id: ORDER_LINE,
              order_id: ORDER,
              order_code: "BC-2026-00003",
              order_status: "CONFIRMED",
              supplier: LOCAL,
              supplier_name: "Sotu Roulements",
              buyer_name: "Leila Haddad",
              site_code: "SFX",
              item: null,
              item_code: "MEC-ROU-00001",
              item_name: "Roulement 6205-2RS",
              description: "Roulement 6205-2RS",
              warehouse_code: "MAG-SFX",
              quantity_ordered: "10.000",
              quantity_received: "0.000",
              remaining: "10.000",
              unit_price: "18.5000",
              currency: "TND",
              unit_cost_tnd: "18.5000",
              requested_on: null,
              needed_on: null,
              initial_promised_on: "2026-11-05",
              promised_on: "2026-11-05",
              expected_on: "2026-11-05",
              shipment_status: null,
              tracking_status: "CONFIRMED",
              late_days: 5,
              is_at_risk: false,
              reschedule_count: 0,
              reminder_count: 2,
              next_reminder_on: "2026-11-11",
              work_orders: [],
            },
          ]),
        );
      }),
    );
    const { user } = renderWithRouter("/purchasing/tracking");
    const table = await screen.findByRole("table", { name: "Suivi des commandes" });
    expect(await within(table).findByText("En retard de 5 j")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "En retard" }));
    await waitFor(() => expect(queries.at(-1)).toContain("late=true"));
  });
});

describe("retards sur les OT en attente de pièces", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    useMe(meFixture);
  });

  it("montre la commande et son retard sur la pièce et dans le bandeau", async () => {
    const part = {
      id: PART,
      item: null,
      item_code: null,
      item_name: null,
      description: "Courroie XPZ 1250",
      quantity_planned: "2.000",
      quantity_used: "0.000",
      unit_cost: "45.000",
      cost: null,
      unit_code: null,
      warehouse: null,
      warehouse_code: null,
      is_stocked: false,
      qty_reserved: "0.000",
      qty_available: null,
      purchase_request: {
        id: "0193a1b2-0000-7000-8000-000000000d81",
        code: "DA-2026-00009",
        status: "ORDERED",
      },
      supply: {
        order_id: ORDER,
        order_code: "BC-2026-00003",
        tracking_status: "CONFIRMED",
        promised_on: "2026-11-05",
        expected_on: "2026-11-05",
        late_days: 5,
      },
    };
    server.use(
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/parts/", () => HttpResponse.json([part])),
      http.get("*/api/v1/work-orders/:id/tools/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/services/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/time-entries/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ base_state: "WAITING_PARTS" })),
      ),
      http.get("*/api/v1/trades/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lots/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
    );
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    const banner = await screen.findByRole("region", { name: "Pièces attendues" });
    await waitFor(() => expect(banner).toHaveTextContent("BC-2026-00003"));
    expect(banner).toHaveTextContent("retard 5 j");
    await user.click(screen.getByRole("tab", { name: "Ressources" }));
    expect(await screen.findAllByText(/retard 5 j/)).not.toHaveLength(0);
  });
});
