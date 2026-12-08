import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ORDER = "0193a1b2-0000-7000-8000-000000000e21";
const LINE = "0193a1b2-0000-7000-8000-000000000e31";
const SUPPLIER = "0193a1b2-0000-7000-8000-000000000e41";
const RECEIPT = "0193a1b2-0000-7000-8000-000000000e51";
const NC = "0193a1b2-0000-7000-8000-000000000e61";
const NAME = "MEC-ROU-00001 Roulement 6205-2RS";

const storekeeperFixture: Me = {
  ...technicianFixture,
  email: "magasinier@demo.gmao",
  roles: [{ code: "storekeeper", name: "Magasinier", site_id: SITE_SFX }],
  permissions: {
    [SITE_SFX]: [
      ...READER_PERMISSIONS,
      "inventory.view_itemstock",
      "purchasing.view_purchaseorder",
      "purchasing.view_shipment",
      "purchasing.add_shipment",
      "purchasing.change_shipment",
      "purchasing.view_receipt",
      "purchasing.add_receipt",
      "purchasing.view_nonconformity",
      "purchasing.add_nonconformity",
      "purchasing.change_nonconformity",
    ],
  },
};

function line(overrides: Record<string, unknown> = {}) {
  return {
    id: LINE,
    item: null,
    item_code: "MEC-ROU-00001",
    item_tracking: "NONE",
    item_has_expiry: false,
    description: "Roulement 6205-2RS",
    supplier_reference: null,
    quantity_ordered: "10.000",
    quantity_received: "0.000",
    unit_price: "10.0000",
    vat_rate: "19.00",
    amount: "100.000",
    warehouse: null,
    warehouse_code: "MAG-SFX",
    work_order: null,
    work_order_code: null,
    requested_on: null,
    request_codes: [],
    initial_promised_on: "2026-11-20",
    promised_on: "2026-11-20",
    expected_on: "2026-11-20",
    reschedule_count: 0,
    tracking_status: "CONFIRMED",
    reminder_count: 0,
    last_reminder_at: null,
    needed_on: null,
    late_days: 0,
    is_at_risk: false,
    next_reminder_on: null,
    unit_cost_tnd: "33.8500",
    amount_tnd: "338.500",
    quantity_rejected: "0.000",
    ...overrides,
  };
}

function order(lineOverrides: Record<string, unknown> = {}) {
  return {
    id: ORDER,
    site: SITE_SFX,
    site_code: "SFX",
    code: "BC-2026-00003",
    supplier: SUPPLIER,
    supplier_name: "Bosch Rexroth",
    supplier_status: "APPROVED",
    supplier_contact: null,
    recipients: ["orders@bosch.example"],
    buyer_name: "Leila Haddad",
    status: "CONFIRMED",
    ordered_on: "2026-11-10",
    sent_at: "2026-11-10T09:00:00Z",
    supplier_order_ref: "AR-1",
    confirmed_at: "2026-11-11T09:00:00Z",
    requested_delivery_on: null,
    currency: "EUR",
    exchange_rate: "3.385000",
    incoterm: "",
    shipping_fee: "0.000",
    payment_terms: "",
    total_excl_tax: "100.000",
    total_tax: "19.000",
    total_incl_tax: "119.000",
    total_excl_tax_tnd: "338.500",
    total_incl_tax_tnd: "402.815",
    notes: "",
    cancel_reason: "",
    created_at: "2026-11-10T08:00:00Z",
    lines: [line(lineOverrides)],
  };
}

const receipt = {
  id: RECEIPT,
  code: "REC-2026-00004",
  purchase_order: ORDER,
  order_code: "BC-2026-00003",
  supplier: SUPPLIER,
  supplier_name: "Bosch Rexroth",
  site_code: "SFX",
  shipment: null,
  received_at: "2026-11-12T10:00:00Z",
  received_by_name: "Hamza Magasin",
  delivery_note_ref: "BL-778",
  comment: "",
  lines_count: 1,
  rejected_lines: 1,
  value_tnd: "270.800",
  lines: [
    {
      id: "0193a1b2-0000-7000-8000-000000000e71",
      purchase_order_line: LINE,
      item: null,
      item_code: "MEC-ROU-00001",
      description: "Roulement 6205-2RS",
      warehouse_code: "MAG-SFX",
      quantity_received: "10.000",
      quantity_accepted: "8.000",
      quantity_rejected: "2.000",
      unit_cost: "33.8500",
      value_tnd: "270.800",
      lot_number: "",
      expires_on: null,
    },
  ],
};

function nonconformity(overrides: Record<string, unknown> = {}) {
  return {
    id: NC,
    code: "NC-2026-00001",
    site: SITE_SFX,
    site_code: "SFX",
    purchase_order: ORDER,
    order_code: "BC-2026-00003",
    supplier: SUPPLIER,
    supplier_name: "Bosch Rexroth",
    receipt: RECEIPT,
    receipt_code: "REC-2026-00004",
    received_at: "2026-11-12T10:00:00Z",
    receipt_line: "0193a1b2-0000-7000-8000-000000000e71",
    item: null,
    item_code: "MEC-ROU-00001",
    item_name: "Roulement 6205-2RS",
    nc_type: "DAMAGED",
    quantity: "2.000",
    description: "Cartons écrasés",
    in_stock: false,
    status: "OPEN",
    claimed_at: null,
    returned_at: null,
    return_ref: "",
    resolution: "",
    resolution_comment: "",
    closed_at: null,
    closed_by_name: null,
    created_at: "2026-11-12T10:00:00Z",
    can_edit: true,
    ...overrides,
  };
}

function capture(method: "post", path: string, reply: () => object, status = 200) {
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

describe("réceptions et non-conformités", () => {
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
      http.get("*/api/v1/non-conformities/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
    );
  });

  it("le magasinier trouve ses arrivées attendues dans l'espace Réceptions", async () => {
    useMe(storekeeperFixture);
    const queries: string[] = [];
    server.use(
      http.get("*/api/v1/order-tracking/", ({ request: incoming }) => {
        queries.push(new URL(incoming.url).search);
        return HttpResponse.json(
          page([
            {
              ...line({ late_days: 2 }),
              order_id: ORDER,
              order_code: "BC-2026-00003",
              order_status: "CONFIRMED",
              supplier: SUPPLIER,
              supplier_name: "Bosch Rexroth",
              buyer_name: "Leila Haddad",
              site_code: "SFX",
              item_name: "Roulement 6205-2RS",
              remaining: "10.000",
              currency: "EUR",
              shipment_status: null,
              work_orders: [],
            },
          ]),
        );
      }),
      http.get("*/api/v1/receipts/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/warehouses/", () => HttpResponse.json(page([]))),
    );
    renderWithRouter("/stock/receptions");
    // Le menu latéral et la sous-navigation du stock (bloc 5.1) mènent tous deux aux réceptions.
    expect((await screen.findAllByRole("link", { name: "Réceptions" })).length).toBeGreaterThan(0);
    const awaited = await screen.findByRole("table", { name: "À réceptionner" });
    expect(await within(awaited).findByText("En retard de 2 j")).toBeInTheDocument();
    expect(within(awaited).getByText("33,850 TND")).toBeInTheDocument();
    expect(queries.at(-1)).toContain("expected_before=");
  });

  it("affiche le coût en dinars et exige le type d'un refus", async () => {
    const received = capture("post", "purchase-orders/:order_pk/receipts/", () => receipt, 201);
    const { user } = renderWithRouter(`/purchasing/orders/${ORDER}`);
    await user.click(await screen.findByRole("button", { name: "Réceptionner" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("10,000 EUR");
    expect(dialog).toHaveTextContent("33,850 TND");
    expect(within(dialog).getByLabelText(`Reçu de ${NAME}`)).toHaveValue("10");
    expect(dialog).toHaveTextContent("338,500 TND");
    const accepted = within(dialog).getByLabelText(`Accepté de ${NAME}`);
    await user.clear(accepted);
    await user.type(accepted, "8");
    expect(dialog).toHaveTextContent("270,800 TND");
    await user.type(within(dialog).getByLabelText("N° de bon de livraison"), "BL-778");
    await user.click(within(dialog).getByRole("button", { name: "Valider la réception" }));
    expect(
      await within(dialog).findByText("Indiquez le type de non-conformité."),
    ).toBeInTheDocument();
    expect(received).toHaveLength(0);
    await user.selectOptions(
      within(dialog).getByLabelText(`Type de non-conformité de ${NAME}`),
      "DAMAGED",
    );
    await user.type(within(dialog).getByLabelText(`Défaut constaté de ${NAME}`), "Cartons");
    await user.click(within(dialog).getByRole("button", { name: "Valider la réception" }));
    await waitFor(() =>
      expect(received).toEqual([
        {
          delivery_note_ref: "BL-778",
          lines: [
            {
              line: LINE,
              quantity_received: "10",
              quantity_accepted: "8",
              nc_type: "DAMAGED",
              nc_description: "Cartons",
            },
          ],
        },
      ]),
    );
  });

  it("demande le lot et montre l'erreur de l'API sur sa ligne", async () => {
    current = order({ item_tracking: "LOT", item_has_expiry: true });
    server.use(
      http.post("*/api/v1/purchase-orders/:order_pk/receipts/", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            code: "invalid",
            detail: "Les données envoyées sont invalides.",
            errors: { "lines.0.lot_number": ["Numéro de lot obligatoire pour cet article."] },
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter(`/purchasing/orders/${ORDER}`);
    await user.click(await screen.findByRole("button", { name: "Réceptionner" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText(`N° de lot de ${NAME}`)).toBeInTheDocument();
    expect(within(dialog).getByLabelText(`Péremption de ${NAME}`)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Valider la réception" }));
    const row = within(dialog).getByRole("row", { name: new RegExp(NAME) });
    expect(
      await within(row).findByText("Numéro de lot obligatoire pour cet article."),
    ).toBeInTheDocument();
  });

  it("liste les réceptions faites avec leur valeur en dinars", async () => {
    useMe(storekeeperFixture);
    server.use(
      http.get("*/api/v1/order-tracking/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/receipts/", () => HttpResponse.json(page([receipt]))),
      http.get("*/api/v1/warehouses/", () => HttpResponse.json(page([]))),
    );
    const { user } = renderWithRouter("/stock/receptions");
    await user.click(await screen.findByRole("tab", { name: "Réceptions faites" }));
    const table = await screen.findByRole("table", { name: "Réceptions faites" });
    expect(await within(table).findByText("270,800 TND")).toBeInTheDocument();
    await user.click(within(table).getByRole("button", { name: "REC-2026-00004" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("BL-778");
    expect(dialog).toHaveTextContent("33,850 TND");
  });

  it("envoie la réclamation d'une non-conformité", async () => {
    let currentNc = nonconformity();
    server.use(
      http.get("*/api/v1/non-conformities/", () => HttpResponse.json(page([currentNc]))),
      http.get("*/api/v1/non-conformities/:id/", () => HttpResponse.json(currentNc)),
    );
    const claimed = capture("post", "non-conformities/:id/claim/", () => {
      currentNc = nonconformity({ status: "CLAIMED", claimed_at: "2026-11-12T11:00:00Z" });
      return currentNc;
    });
    const { user } = renderWithRouter("/purchasing/non-conformities");
    await user.click(await screen.findByRole("button", { name: "NC-2026-00001" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Envoyer la réclamation" }));
    await waitFor(() => expect(claimed).toHaveLength(1));
    expect(await within(dialog).findByText("Réclamée")).toBeInTheDocument();
  });

  it("ne clôture pas sans résolution", async () => {
    const claimedNc = nonconformity({ status: "CLAIMED" });
    server.use(
      http.get("*/api/v1/non-conformities/", () => HttpResponse.json(page([claimedNc]))),
      http.get("*/api/v1/non-conformities/:id/", () => HttpResponse.json(claimedNc)),
    );
    const closed = capture("post", "non-conformities/:id/close/", () =>
      nonconformity({ status: "CLOSED", resolution: "CREDIT_NOTE" }),
    );
    const { user } = renderWithRouter(`/purchasing/non-conformities?nc=${NC}`);
    const dialog = await screen.findByRole("dialog");
    const confirm = await within(dialog).findByRole("button", { name: "Clôturer" });
    expect(confirm).toBeDisabled();
    await user.selectOptions(within(dialog).getByLabelText("Résolution"), "CREDIT_NOTE");
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    await waitFor(() => expect(closed).toEqual([{ resolution: "CREDIT_NOTE", comment: "" }]));
  });
});
