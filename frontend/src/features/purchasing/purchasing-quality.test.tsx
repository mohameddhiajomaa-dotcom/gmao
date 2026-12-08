import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { item, SKF_ID } from "@/features/items/fixtures";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ORDER = "0193a1b2-0000-7000-8000-000000000f21";
const LINE = "0193a1b2-0000-7000-8000-000000000f31";
const LOCAL = "0193a1b2-0000-7000-8000-000000000f41";
const IMPORTER = "0193a1b2-0000-7000-8000-000000000f42";

const technicianWithoutOrders: Me = {
  ...technicianFixture,
  permissions: { [SITE_SFX]: [...READER_PERMISSIONS, "purchasing.view_supplieritem"] },
};

function order() {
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
    status: "PARTIALLY_RECEIVED",
    ordered_on: "2026-10-20",
    sent_at: "2026-10-20T09:00:00Z",
    supplier_order_ref: "AR-1",
    confirmed_at: "2026-10-21T09:00:00Z",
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
    created_at: "2026-10-20T08:00:00Z",
    lines: [],
  };
}

const row = (overrides: Record<string, unknown>) => ({
  ordered: "10.000",
  received: "10.000",
  accepted: "8.000",
  rejected: "2.000",
  on_time: "10.000",
  late: "0.000",
  remaining: "2.000",
  conformity_rate: 0.8,
  on_time_rate: 1,
  fill_rate: 0.8,
  ...overrides,
});

const knownQuality = {
  lines: [
    row({ line: LINE, label: "MEC-ROU-00001 Roulement 6205-2RS" }),
    row({
      line: "0193a1b2-0000-7000-8000-000000000f32",
      label: "MEC-JOI-00002 Joint torique",
      ordered: "4.000",
      received: "4.000",
      accepted: "4.000",
      rejected: "0.000",
      on_time: "0.000",
      late: "4.000",
      remaining: "0.000",
      conformity_rate: 1,
      on_time_rate: 0,
      fill_rate: 1,
    }),
  ],
  totals: row({
    ordered: "14.000",
    received: "14.000",
    accepted: "12.000",
    rejected: "2.000",
    on_time: "10.000",
    late: "4.000",
    remaining: "2.000",
    conformity_rate: 0.8571,
    on_time_rate: 0.7143,
    fill_rate: 0.8571,
  }),
  open_nonconformities: 1,
};

function useMe(me: Me) {
  server.use(http.get("*/api/v1/me/", () => HttpResponse.json(me)));
}

describe("qualité des commandes et des fournisseurs", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    useMe(meFixture);
    server.use(
      http.get("*/api/v1/purchase-orders/:id/", () => HttpResponse.json(order())),
      http.get("*/api/v1/purchase-orders/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/purchase-orders/:id/follow-ups/", () => HttpResponse.json([])),
      http.get("*/api/v1/purchase-orders/:id/shipments/", () => HttpResponse.json([])),
      http.get("*/api/v1/purchase-orders/:id/receipts/", () => HttpResponse.json([])),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(
          page([
            { id: LOCAL, code: "SOTUROUL", name: "Sotu Roulements" },
            { id: IMPORTER, code: "SKF-EU", name: "SKF Europe" },
          ]),
        ),
      ),
    );
  });

  it("montre la qualité de la commande : conforme, non conforme, à temps", async () => {
    server.use(
      http.get("*/api/v1/purchase-orders/:id/quality/", () => HttpResponse.json(knownQuality)),
    );
    renderWithRouter(`/purchasing/orders/${ORDER}`);
    const card = await screen.findByRole("region", { name: "Qualité de la commande" });
    const table = within(card).getByRole("table", { name: "Qualité de la commande" });
    const total = within(table).getByRole("row", { name: /Total/ });
    expect(total).toHaveTextContent("12");
    expect(total).toHaveTextContent("2");
    expect(card).toHaveTextContent("À temps 71,4 %");
    expect(card).toHaveTextContent("Conformité 85,7 %");
    expect(card).toHaveTextContent("1 non-conformité ouverte");
  });

  it("n'affiche pas la carte d'un BC sans réception", async () => {
    server.use(
      http.get("*/api/v1/purchase-orders/:id/quality/", () =>
        HttpResponse.json({
          lines: [],
          totals: row({
            received: "0.000",
            accepted: "0.000",
            rejected: "0.000",
            on_time: "0.000",
            conformity_rate: null,
            on_time_rate: null,
            fill_rate: 0,
          }),
          open_nonconformities: 0,
        }),
      ),
    );
    renderWithRouter(`/purchasing/orders/${ORDER}`);
    await screen.findByRole("heading", { name: /BC-2026-00003/ });
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: "Qualité de la commande" })).toBeNull(),
    );
  });

  it("évalue le fournisseur et relance la requête quand la période change", async () => {
    const queries: URLSearchParams[] = [];
    server.use(
      http.get("*/api/v1/companies/:id/", () =>
        HttpResponse.json({
          id: LOCAL,
          code: "SOTUROUL",
          name: "Sotu Roulements",
          types: ["DISTRIBUTOR"],
          tax_id: "",
          country: "TN",
          is_import: false,
          address: "",
          phone: "",
          email: "",
          website: "",
          status: "APPROVED",
          status_reason: "",
          payment_terms: "",
          currency: "TND",
          incoterm: "",
          min_order_amount: null,
          shipping_fee: null,
          manufacturing_days: 5,
          transport_days: 2,
          customs_days: 0,
          total_lead_time_days: 7,
          created_at: "2026-11-08T08:00:00Z",
          updated_at: "2026-11-08T08:00:00Z",
        }),
      ),
      http.get("*/api/v1/companies/:id/contacts/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/:id/supplier-quality/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json({
          start: "2025-11-10",
          end: "2026-11-10",
          received_lines: 14,
          on_time_rate: 0.7143,
          conformity_rate: 0.9,
          avg_delay_days: 3.5,
          lead_time_deviation_days: 1.2,
          lead_time_compliance_rate: 0.6,
          price_compliance_rate: 1,
          confirmation_rate: 0.75,
          avg_reschedules: 0.2,
          open_orders: { count: 2, amount: "1520.500" },
          late_lines: 1,
          at_risk_lines: 0,
          open_nonconformities: 1,
          monthly: Array.from({ length: 12 }, (_, index) => ({
            month: `2026-${String(index + 1).padStart(2, "0")}`,
            received_lines: index === 10 ? 3 : 0,
            on_time_rate: index === 10 ? 0.6667 : null,
            conformity_rate: index === 10 ? 1 : null,
          })),
        });
      }),
      http.get("*/api/v1/supplier-evaluation/", () => HttpResponse.json([])),
    );
    const { user } = renderWithRouter(`/companies/${LOCAL}`);
    await user.click(await screen.findByRole("tab", { name: "Évaluation" }));
    expect(await screen.findByText("71,4 %")).toBeInTheDocument();
    expect(screen.getByText("1 520,500 TND")).toBeInTheDocument();
    const monthly = screen.getByRole("table", { name: "Évolution mensuelle" });
    expect(within(monthly).getAllByRole("row")).toHaveLength(13);
    fireEvent.change(screen.getByLabelText("Du"), { target: { value: "2026-01-01" } });
    await waitFor(() => expect(queries.at(-1)?.get("from")).toBe("2026-01-01"));
    expect(queries.at(-1)?.get("to")).toBeTruthy();
  });

  it("montre l'historique des commandes d'un article, par fournisseur et en dinars", async () => {
    const queries: URLSearchParams[] = [];
    server.use(
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(item())),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/purchase-history/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json({
          count: 2,
          next: null,
          previous: null,
          results: [
            {
              order_id: ORDER,
              order_code: "BC-2026-00012",
              order_status: "RECEIVED",
              site_code: "SFX",
              supplier: IMPORTER,
              supplier_name: "SKF Europe",
              ordered_on: "2026-10-01",
              quantity_ordered: "2.000",
              quantity_received: "2.000",
              quantity_accepted: "2.000",
              quantity_rejected: "0.000",
              unit_price: "10.0000",
              currency: "EUR",
              unit_cost_tnd: "33.8500",
              amount_tnd: "67.700",
              reference_date: "2026-10-20",
              last_receipt_on: "2026-10-23",
              on_time: false,
              delay_days: 3,
              tracking_status: "RECEIVED",
            },
            {
              order_id: "0193a1b2-0000-7000-8000-000000000f22",
              order_code: "BC-2026-00004",
              order_status: "RECEIVED",
              site_code: "SFX",
              supplier: LOCAL,
              supplier_name: "Sotu Roulements",
              ordered_on: "2026-09-01",
              quantity_ordered: "4.000",
              quantity_received: "4.000",
              quantity_accepted: "4.000",
              quantity_rejected: "0.000",
              unit_price: "30.0000",
              currency: "TND",
              unit_cost_tnd: "30.0000",
              amount_tnd: "120.000",
              reference_date: "2026-09-10",
              last_receipt_on: "2026-09-09",
              on_time: true,
              delay_days: 0,
              tracking_status: "RECEIVED",
            },
          ],
          by_supplier: [
            {
              supplier: IMPORTER,
              supplier_name: "SKF Europe",
              orders: 1,
              quantity_ordered: "2.000",
              quantity_accepted: "2.000",
              quantity_rejected: "0.000",
              on_time_rate: 0,
              conformity_rate: 1,
              avg_cost_tnd: "33.850",
              last_cost_tnd: "33.8500",
              last_ordered_on: "2026-10-01",
            },
            {
              supplier: LOCAL,
              supplier_name: "Sotu Roulements",
              orders: 1,
              quantity_ordered: "4.000",
              quantity_accepted: "4.000",
              quantity_rejected: "0.000",
              on_time_rate: 1,
              conformity_rate: 1,
              avg_cost_tnd: "30.000",
              last_cost_tnd: "30.0000",
              last_ordered_on: "2026-09-01",
            },
          ],
        });
      }),
    );
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Historique des commandes" }));
    const summary = await screen.findByRole("table", { name: "Synthèse par fournisseur" });
    expect(within(summary).getAllByRole("row")).toHaveLength(3);
    const lines = screen.getByRole("table", { name: "Commandes de l'article" });
    expect(await within(lines).findByText("33,850 TND")).toBeInTheDocument();
    expect(within(lines).getByText("Retard 3 j")).toBeInTheDocument();
    expect(within(lines).getByText("À temps")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Fournisseur"), IMPORTER);
    await waitFor(() => expect(queries.at(-1)?.get("supplier")).toBe(IMPORTER));
  });

  it("cache l'historique des commandes sans droit de lire les BC", async () => {
    useMe(technicianWithoutOrders);
    server.use(
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(item())),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
    );
    renderWithRouter(`/items/${SKF_ID}`);
    await screen.findByRole("tab", { name: "Fournisseurs et prix" });
    expect(screen.queryByRole("tab", { name: "Historique des commandes" })).toBeNull();
  });
});
