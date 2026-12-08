import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { workOrder, WO_ID } from "@/features/work-orders/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const REQ = "0193a1b2-0000-7000-8000-000000000c01";
const LINE = "0193a1b2-0000-7000-8000-000000000c11";
const ORDER = "0193a1b2-0000-7000-8000-000000000c21";
const ORDER_LINE = "0193a1b2-0000-7000-8000-000000000c31";
const LOCAL = "0193a1b2-0000-7000-8000-000000000c41";
const ITEM = "0193a1b2-0000-7000-8000-000000000c51";
const PART = "0193a1b2-0000-7000-8000-000000000c61";

const requestLine = {
  id: LINE,
  item: null,
  item_code: null,
  item_name: null,
  description: "Courroie XPZ 1250",
  quantity: "2.000",
  unit: null,
  unit_code: null,
  estimated_unit_price: "45.000",
  amount: "90.000",
  warehouse: null,
  warehouse_code: null,
  work_order_part: null,
  ordered: false,
};

function request(overrides: Record<string, unknown> = {}) {
  return {
    id: REQ,
    site: SITE_SFX,
    site_code: "SFX",
    code: "DA-2026-00007",
    origin: "MANUAL",
    priority: "NORMAL",
    status: "DRAFT",
    requested_by_name: "Karim Jaziri",
    work_order: null,
    work_order_code: null,
    preferred_supplier: null,
    preferred_supplier_name: null,
    needed_by: null,
    estimated_total: "90.000",
    current_level: 0,
    justification: "",
    created_at: "2026-11-10T08:00:00Z",
    lines: [requestLine],
    approvals: [],
    levels: [
      { level: 1, role_name: "Responsable maintenance", min_amount: "0.000", state: "pending" },
    ],
    can_approve: false,
    can_edit: true,
    ...overrides,
  };
}

const awaitingAdmin = request({
  status: "SUBMITTED",
  estimated_total: "8200.000",
  current_level: 2,
  can_approve: true,
  can_edit: false,
  approvals: [
    {
      id: "0193a1b2-0000-7000-8000-000000000c71",
      level: 1,
      approver_name: "Sami Gharbi",
      decision: "APPROVED",
      decided_at: "2026-11-10T09:00:00Z",
      comment: "Conforme au budget",
    },
  ],
  levels: [
    { level: 1, role_name: "Responsable maintenance", min_amount: "0.000", state: "done" },
    { level: 2, role_name: "Administrateur", min_amount: "5000.000", state: "current" },
  ],
});

function order(overrides: Record<string, unknown> = {}) {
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
    status: "DRAFT",
    ordered_on: null,
    sent_at: null,
    requested_delivery_on: null,
    currency: "TND",
    exchange_rate: "1.000000",
    incoterm: "",
    shipping_fee: "0.000",
    payment_terms: "30 jours fin de mois",
    total_excl_tax: "90.000",
    total_tax: "17.100",
    total_incl_tax: "107.100",
    notes: "",
    cancel_reason: "",
    created_at: "2026-11-10T10:00:00Z",
    lines: [
      {
        id: ORDER_LINE,
        item: null,
        item_code: null,
        description: "Courroie XPZ 1250",
        supplier_reference: null,
        quantity_ordered: "2.000",
        quantity_received: "0.000",
        unit_price: "45.0000",
        vat_rate: "19.00",
        amount: "90.000",
        warehouse: null,
        warehouse_code: null,
        work_order: null,
        work_order_code: null,
        requested_on: null,
        request_codes: ["DA-2026-00007"],
      },
    ],
    ...overrides,
  };
}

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

describe("demandes d'achat et bons de commande", () => {
  let current: ReturnType<typeof request>;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    current = request();
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/purchase-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/purchase-requests/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/purchase-requests/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/purchase-orders/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/purchase-orders/:id/", () => HttpResponse.json(order())),
      http.get("*/api/v1/purchase-orders/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/warehouses/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(page([{ id: LOCAL, code: "SOTUROUL", name: "Sotu Roulements" }])),
      ),
      http.get("*/api/v1/supplier-items/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
    );
  });

  it("crée une demande puis la soumet", async () => {
    const created = capture("post", "purchase-requests/", () => request(), 201);
    const submitted = capture("post", "purchase-requests/:id/submit/", () => {
      current = request({
        status: "SUBMITTED",
        current_level: 1,
        can_edit: true,
        levels: [
          { level: 1, role_name: "Responsable maintenance", min_amount: "0.000", state: "current" },
        ],
      });
      return current;
    });
    const { user } = renderWithRouter("/purchasing/requests");
    await user.click(await screen.findByRole("button", { name: "Nouvelle demande" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Désignation (ligne 1)"), "Courroie XPZ 1250");
    await user.type(within(dialog).getByLabelText("Quantité (ligne 1)"), "2");
    // Bloc 5.2 : le demandeur ne saisit plus de prix estimé.
    expect(within(dialog).queryByLabelText("Prix estimé TND (ligne 1)")).toBeNull();
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      site: SITE_SFX,
      lines: [{ description: "Courroie XPZ 1250", quantity: "2", estimated_unit_price: null }],
    });
    expect(await screen.findByRole("heading", { name: /DA-2026-00007/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Soumettre" }));
    await waitFor(() => expect(submitted).toHaveLength(1));
    expect(await screen.findByText("Soumise")).toBeInTheDocument();
  });

  it("montre la frise des niveaux et laisse l'approbateur approuver", async () => {
    current = awaitingAdmin;
    const approved = capture("post", "purchase-requests/:id/approve/", () =>
      request({ ...awaitingAdmin, status: "APPROVED", can_approve: false }),
    );
    const { user } = renderWithRouter(`/purchasing/requests/${REQ}`);
    const levels = await screen.findByRole("list", { name: "Circuit d'approbation" });
    const [first, second] = within(levels).getAllByRole("listitem");
    expect(first).toHaveTextContent("Responsable maintenance");
    expect(first).toHaveTextContent("Sami Gharbi");
    expect(first).toHaveTextContent("Conforme au budget");
    expect(second).toHaveTextContent("Administrateur");
    expect(second).toHaveTextContent("En attente");
    await user.click(screen.getByRole("button", { name: "Approuver" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Approuver" }));
    await waitFor(() => expect(approved).toEqual([{ comment: "" }]));
  });

  it("exige un commentaire pour rejeter", async () => {
    current = awaitingAdmin;
    const rejected = capture("post", "purchase-requests/:id/reject/", () =>
      request({ ...awaitingAdmin, status: "REJECTED" }),
    );
    const { user } = renderWithRouter(`/purchasing/requests/${REQ}`);
    await user.click(await screen.findByRole("button", { name: "Rejeter" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Rejeter" }));
    expect(await within(dialog).findByText("Indiquez le motif du rejet.")).toBeInTheDocument();
    expect(rejected).toHaveLength(0);
    await user.type(within(dialog).getByLabelText("Motif du rejet"), "Budget épuisé");
    await user.click(within(dialog).getByRole("button", { name: "Rejeter" }));
    await waitFor(() => expect(rejected).toEqual([{ comment: "Budget épuisé" }]));
  });

  it("crée le BC à partir des lignes cochées", async () => {
    server.use(
      http.get("*/api/v1/purchase-requests/", ({ request: incoming }) => {
        const status = new URL(incoming.url).searchParams.get("status");
        return HttpResponse.json(
          page(status === "APPROVED" ? [request({ status: "APPROVED" })] : []),
        );
      }),
    );
    const created = capture("post", "purchase-orders/from-requests/", () => order(), 201);
    const { user } = renderWithRouter("/purchasing/orders");
    await user.click(await screen.findByRole("button", { name: "Créer le BC" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(
      await within(dialog).findByRole("checkbox", { name: "DA-2026-00007 · Courroie XPZ 1250" }),
    );
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: "Sotu Roulements" })).toBeInTheDocument(),
    );
    await user.selectOptions(within(dialog).getByLabelText("Fournisseur"), LOCAL);
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(created).toEqual([{ line_ids: [LINE], supplier: LOCAL }]));
    expect(await screen.findByRole("heading", { name: /BC-2026-00003/ })).toBeInTheDocument();
  });

  it("affiche l'adresse du fournisseur avant d'envoyer le BC", async () => {
    const sent = capture("post", "purchase-orders/:id/send/", () => order({ status: "SENT" }));
    const { user } = renderWithRouter(`/purchasing/orders/${ORDER}`);
    expect(await screen.findByText("107,100 TND")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Envoyer au fournisseur" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("salma@soturoul.tn");
    await user.click(within(dialog).getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(sent).toHaveLength(1));
  });

  it("demande l'achat d'une pièce non stockée depuis l'OT et ouvre la DA", async () => {
    const part = {
      id: PART,
      item: ITEM,
      item_code: "MEC-COU-00001",
      item_name: "Courroie XPZ 1250",
      description: "",
      quantity_planned: "2.000",
      quantity_used: "0.000",
      unit_cost: "45.000",
      cost: "90.000",
      unit_code: "pce",
      warehouse: null,
      warehouse_code: null,
      is_stocked: false,
      qty_reserved: "0.000",
      qty_available: null,
      purchase_request: null,
    };
    server.use(
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/parts/", () => HttpResponse.json([part])),
      http.get("*/api/v1/work-orders/:id/tools/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/services/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/time-entries/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ base_state: "PLANNED", can_execute: true })),
      ),
      http.get("*/api/v1/trades/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lots/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
    );
    const asked = capture(
      "post",
      "work-orders/:id/parts/:pid/request-purchase/",
      () => ({ id: REQ, code: "DA-2026-00007", status: "DRAFT" }),
      201,
    );
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Ressources" }));
    await user.click(
      await screen.findByRole("button", { name: "Demander l'achat de Courroie XPZ 1250" }),
    );
    await waitFor(() => expect(asked).toHaveLength(1));
    expect(await screen.findByRole("heading", { name: /DA-2026-00007/ })).toBeInTheDocument();
  });
});
