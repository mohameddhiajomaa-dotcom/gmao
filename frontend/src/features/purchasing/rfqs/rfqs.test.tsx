import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const RFQ = "0193a1b2-0000-7000-8000-000000000e01";
const LINE_A = "0193a1b2-0000-7000-8000-000000000e11";
const LINE_B = "0193a1b2-0000-7000-8000-000000000e12";
const ROW_SE = "0193a1b2-0000-7000-8000-000000000e21";
const ROW_EMS = "0193a1b2-0000-7000-8000-000000000e22";
const SE = "0193a1b2-0000-7000-8000-000000000e31";
const EMS = "0193a1b2-0000-7000-8000-000000000e32";
const QUOTE_SE = "0193a1b2-0000-7000-8000-000000000e41";
const QUOTE_EMS = "0193a1b2-0000-7000-8000-000000000e42";
const REQ = "0193a1b2-0000-7000-8000-000000000e51";
const REQ_LINE = "0193a1b2-0000-7000-8000-000000000e52";
const ORDER = "0193a1b2-0000-7000-8000-000000000e61";

const line = (id: string, position: number, code: string, name: string) => ({
  id,
  position,
  item: `${id}-item`,
  item_code: code,
  item_name: name,
  description: name,
  quantity: "6.000",
  unit_code: "pce",
  needed_by: null,
  request_codes: ["DA-2026-00031"],
  request_line_ids: [REQ_LINE],
  awarded_quote: null,
});

const supplierRow = (id: string, supplier: string, name: string, status = "APPROVED") => ({
  id,
  supplier,
  supplier_name: name,
  supplier_status: status,
  supplier_currency: "TND",
  contact: null,
  contact_name: null,
  status: "INVITED",
  sent_at: null,
  last_sent_at: null,
  reminder_count: 0,
  decline_reason: "",
  recipients: [`devis@${name.toLowerCase().replace(/\W+/g, "")}.tn`],
  quote: null,
});

function rfq(overrides: Record<string, unknown> = {}) {
  return {
    id: RFQ,
    site: SITE_SFX,
    site_code: "SFX",
    code: "DP-2026-00001",
    status: "DRAFT",
    buyer: "0193a1b2-0000-7000-8000-000000000e71",
    buyer_name: "Walid Khelifi",
    response_due_on: "2026-11-28",
    sent_at: null,
    closed_at: null,
    notes: "",
    cancel_reason: "",
    invited: 2,
    responses: 0,
    is_overdue: false,
    lines: [
      line(LINE_A, 1, "ELE-CON-00001", "Contacteur 9 A"),
      line(LINE_B, 2, "ELE-CON-00002", "Contacteur 12 A"),
    ],
    suppliers: [
      supplierRow(ROW_SE, SE, "Schneider Electric Tunisie"),
      supplierRow(ROW_EMS, EMS, "Électro-Maintenance du Sahel", "UNDER_EVALUATION"),
    ],
    purchase_orders: [],
    created_at: "2026-11-21T08:00:00Z",
    ...overrides,
  };
}

const cell = (quote: string, price: string, best: boolean) => ({
  quote,
  quote_line: `${quote}-${price}`,
  unit_price: price,
  unit_price_tnd: price,
  amount_tnd: (Number(price) * 6).toFixed(3),
  lead_time_days: 6,
  quantity: "6.000",
  offered_item: null,
  offered_item_code: null,
  offered_item_name: null,
  comment: "",
  awarded: false,
  gap_percent: null,
  best_price: best,
});

const column = (
  rfqSupplier: string,
  supplier: string,
  name: string,
  quote: string,
  total: string,
  complete: boolean,
  extra: Record<string, unknown> = {},
) => ({
  rfq_supplier: rfqSupplier,
  supplier,
  supplier_name: name,
  supplier_status: "APPROVED",
  invitation_status: "RESPONDED",
  sent_at: "2026-11-15T08:00:00Z",
  reminder_count: 0,
  decline_reason: "",
  quote: {
    id: quote,
    reference: "",
    received_on: "2026-11-18",
    valid_until: null,
    expired: false,
    currency: "TND",
    exchange_rate: "1.000000",
    incoterm: "DAP",
    payment_terms: "60 jours",
    shipping_fee: "0.000",
    shipping_fee_tnd: "0.000",
    lead_time_days: 6,
    status: "RECEIVED",
    notes: "",
  },
  quoted_lines: complete ? 2 : 1,
  complete,
  total,
  total_tnd: total,
  rank: 1,
  score: 82,
  no_history: false,
  best_total: complete,
  ...extra,
});

const comparison = {
  rfq: RFQ,
  currency: "TND",
  suppliers: [
    column(ROW_SE, SE, "Schneider Electric Tunisie", QUOTE_SE, "1185.000", true),
    column(ROW_EMS, EMS, "Électro-Maintenance du Sahel", QUOTE_EMS, "507.000", false, {
      supplier_status: "UNDER_EVALUATION",
      rank: null,
      score: null,
      no_history: true,
    }),
  ],
  lines: [
    {
      rfq_line: LINE_A,
      position: 1,
      item: `${LINE_A}-item`,
      item_code: "ELE-CON-00001",
      item_name: "Contacteur 9 A",
      description: "Contacteur 9 A",
      quantity: "6.000",
      unit_code: "pce",
      needed_by: null,
      estimated_unit_price: "90.9150",
      request_codes: ["DA-2026-00031"],
      awarded_quote: null,
      cells: [cell(QUOTE_SE, "90.500", false), cell(QUOTE_EMS, "84.500", true)],
    },
    {
      rfq_line: LINE_B,
      position: 2,
      item: `${LINE_B}-item`,
      item_code: "ELE-CON-00002",
      item_name: "Contacteur 12 A",
      description: "Contacteur 12 A",
      quantity: "6.000",
      unit_code: "pce",
      needed_by: null,
      estimated_unit_price: "106.5600",
      request_codes: ["DA-2026-00031"],
      awarded_quote: null,
      cells: [cell(QUOTE_SE, "107.000", true), null],
    },
  ],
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

describe("demandes de prix", () => {
  let current: ReturnType<typeof rfq>;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    current = rfq();
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/rfqs/", () => HttpResponse.json(page([current]))),
      http.get("*/api/v1/rfqs/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/rfqs/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/rfqs/:id/suggestions/", () => HttpResponse.json([])),
      http.get("*/api/v1/rfqs/:id/comparison/", () => HttpResponse.json(comparison)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/purchase-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les demandes en cours avec les réponses", async () => {
    current = rfq({ status: "SENT", responses: 1, is_overdue: true });
    renderWithRouter("/purchasing/rfqs");
    const table = await screen.findByRole("table", { name: "Demandes de prix" });
    const row = await within(table).findByRole("row", { name: /DP-2026-00001/ });
    expect(row).toHaveTextContent("1 / 2");
    expect(row).toHaveTextContent("Contacteur 9 A + 1 autres");
    expect(row).toHaveTextContent("en retard");
    expect(row).toHaveTextContent("Envoyée");
  });

  it("crée une demande depuis une ligne de DA approuvée", async () => {
    server.use(
      http.get("*/api/v1/purchase-requests/", () =>
        HttpResponse.json(
          page([
            {
              id: REQ,
              site: SITE_SFX,
              site_code: "SFX",
              code: "DA-2026-00031",
              status: "APPROVED",
              lines: [
                {
                  id: REQ_LINE,
                  item: `${LINE_A}-item`,
                  item_code: "ELE-CON-00001",
                  item_name: "Contacteur 9 A",
                  description: "",
                  quantity: "6.000",
                  unit_code: "pce",
                  ordered: false,
                  open_rfq: null,
                  open_rfq_code: null,
                },
              ],
            },
          ]),
        ),
      ),
    );
    const created = capture("post", "rfqs/", () => current, 201);
    const { user } = renderWithRouter("/purchasing/rfqs");
    await user.click(await screen.findByRole("button", { name: "Nouvelle demande de prix" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(
      await within(dialog).findByRole("checkbox", {
        name: "DA-2026-00031 · ELE-CON-00001 Contacteur 9 A",
      }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Créer la demande" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      site: SITE_SFX,
      request_line_ids: [REQ_LINE],
      items: [],
    });
    expect(await screen.findByRole("heading", { name: /DP-2026-00001/ })).toBeInTheDocument();
  });

  it("envoie la demande et affiche le refus de l'API", async () => {
    server.use(
      http.post("*/api/v1/rfqs/:id/send/", () =>
        HttpResponse.json(
          {
            type: "business_rule",
            detail: "Aucune adresse e-mail pour : Électro-Maintenance du Sahel.",
            code: "no_address",
          },
          { status: 409 },
        ),
      ),
    );
    const { user } = renderWithRouter(`/purchasing/rfqs/${RFQ}`);
    expect(await screen.findByText("En évaluation")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Envoyer" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Schneider Electric Tunisie");
    await user.click(within(dialog).getByRole("button", { name: "Envoyer" }));
    expect(
      await screen.findByText("Aucune adresse e-mail pour : Électro-Maintenance du Sahel."),
    ).toBeInTheDocument();
  });

  it("saisit une offre en laissant une ligne non cotée", async () => {
    current = rfq({ status: "SENT" });
    const recorded = capture("post", "rfqs/:id/quotes/", () => current);
    const { user } = renderWithRouter(`/purchasing/rfqs/${RFQ}`);
    const table = await screen.findByRole("table", { name: "Fournisseurs consultés" });
    const row = within(table).getByRole("row", { name: /Électro-Maintenance du Sahel/ });
    await user.click(within(row).getByRole("button", { name: "Saisir l'offre" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Référence de l'offre"), "EMS-DV-0412");
    await user.type(within(dialog).getByLabelText("Prix de ELE-CON-00001 Contacteur 9 A"), "84,5");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer l'offre" }));
    await waitFor(() => expect(recorded).toHaveLength(1));
    expect(recorded[0]).toMatchObject({
      rfq_supplier: ROW_EMS,
      reference: "EMS-DV-0412",
      currency: "TND",
      exchange_rate: null,
      lines: [{ rfq_line: LINE_A, unit_price: "84.5", quantity: null }],
    });
  });

  it("compare les offres et retient la moins chère sur ses lignes", async () => {
    current = rfq({ status: "SENT", responses: 2 });
    const selected = capture("post", "quotes/:id/select/", () => ({
      purchase_order: ORDER,
      purchase_order_code: "BC-2026-00035",
      supplier_items: [],
      rfq_status: "SENT",
    }));
    const { user } = renderWithRouter(`/purchasing/rfqs/${RFQ}`);
    await user.click(await screen.findByRole("tab", { name: "Comparaison" }));
    const table = await screen.findByRole("table", { name: "Comparaison des offres" });
    expect(table).toHaveTextContent("— non coté —");
    expect(table).toHaveTextContent("≥ 507,000 TND");
    expect(table).toHaveTextContent("Sans historique");
    expect(table).toHaveTextContent("82 · rang 1");
    const buttons = within(table).getAllByRole("button", { name: "Retenir" });
    await user.click(buttons[1]);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getAllByRole("checkbox")).toHaveLength(1);
    await user.click(within(dialog).getByRole("button", { name: "Retenir ces lignes" }));
    await waitFor(() => expect(selected).toEqual([{ rfq_line_ids: [LINE_A] }]));
    expect(
      await within(dialog).findByRole("link", { name: "ouvrir BC-2026-00035" }),
    ).toHaveAttribute("href", `/purchasing/orders/${ORDER}`);
  });
});
