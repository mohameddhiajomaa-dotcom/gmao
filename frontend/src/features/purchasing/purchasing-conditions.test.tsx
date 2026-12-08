import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { item, SKF_ID } from "@/features/items/fixtures";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, READER_PERMISSIONS, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const LOCAL = "0193a1b2-0000-7000-8000-000000000b01";
const IMPORTER = "0193a1b2-0000-7000-8000-000000000b02";
const MAIN = "0193a1b2-0000-7000-8000-000000000b11";
const SECOND = "0193a1b2-0000-7000-8000-000000000b12";

const PURCHASING_READ = [
  "purchasing.view_supplieritem",
  "purchasing.view_pricehistory",
  "purchasing.view_contract",
];

const buyerFixture: Me = {
  ...technicianFixture,
  email: "acheteur@demo.gmao",
  roles: [{ code: "buyer", name: "Acheteur", site_id: null }],
  permissions: {
    "*": [
      ...READER_PERMISSIONS,
      ...PURCHASING_READ,
      "core.view_company",
      "purchasing.add_supplieritem",
      "purchasing.change_supplieritem",
      "purchasing.delete_supplieritem",
      "purchasing.add_contract",
      "purchasing.change_contract",
      "purchasing.delete_contract",
    ],
  },
};

const storekeeperFixture: Me = {
  ...technicianFixture,
  email: "magasinier@demo.gmao",
  roles: [{ code: "storekeeper", name: "Magasinier", site_id: SITE_SFX }],
  permissions: { [SITE_SFX]: [...READER_PERMISSIONS, ...PURCHASING_READ] },
};

function condition(overrides: Record<string, unknown> = {}) {
  return {
    id: MAIN,
    item: SKF_ID,
    item_code: "MEC-ROU-00001",
    item_name: "Roulement à billes 6205-2RS 25x52x15",
    supplier: LOCAL,
    supplier_name: "Sotu Roulements",
    supplier_status: "APPROVED",
    supplier_reference: "6205-2RS-C3",
    unit_price: "18.5000",
    currency: "TND",
    purchase_unit: null,
    purchase_unit_code: "pce",
    pack_quantity: "1.000",
    min_order_qty: "10.000",
    lead_time_days: 7,
    price_valid_until: "2026-12-31",
    preference_rank: 1,
    is_active: true,
    is_main: true,
    ...overrides,
  };
}

const conditions = [
  condition({
    id: SECOND,
    supplier: IMPORTER,
    supplier_name: "SKF Europe",
    supplier_reference: "6205-2RSH",
    unit_price: "4.2000",
    currency: "EUR",
    lead_time_days: 22,
    preference_rank: 2,
    is_main: false,
  }),
  condition(),
];

const prices = [
  {
    id: "0193a1b2-0000-7000-8000-000000000b21",
    unit_price: "17.2000",
    currency: "TND",
    effective_on: "2026-03-01",
    source: "MANUAL",
    source_object_id: null,
  },
  {
    id: "0193a1b2-0000-7000-8000-000000000b22",
    unit_price: "18.5000",
    currency: "TND",
    effective_on: "2026-09-15",
    source: "PURCHASE_ORDER",
    source_object_id: null,
  },
];

function contract(overrides: Record<string, unknown> = {}) {
  return {
    id: "0193a1b2-0000-7000-8000-000000000b31",
    site: SITE_SFX,
    site_code: "SFX",
    company: LOCAL,
    company_name: "Hydro Services",
    code: "CT-2026-HYD",
    contract_type: "MAINTENANCE",
    title: "Maintenance des centrales hydrauliques",
    starts_on: "2025-12-01",
    ends_on: "2026-11-30",
    amount: "12000.000",
    notice_days: 30,
    assets: [],
    asset_codes: ["PR-400"],
    days_left: 20,
    alerted_on: null,
    ...overrides,
  };
}

function useMe(fixture: Me) {
  server.use(http.get("*/api/v1/me/", () => HttpResponse.json(fixture)));
}

describe("conditions d'achat et contrats", () => {
  let contractQueries: URLSearchParams[];
  let posted: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    contractQueries = [];
    posted = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(item())),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
      http.get("*/api/v1/supplier-items/", () => HttpResponse.json(page(conditions))),
      http.get("*/api/v1/supplier-items/:id/price-history/", () => HttpResponse.json(prices)),
      http.get("*/api/v1/items/:id/supplier-ranking/", () =>
        HttpResponse.json({ weights: {}, consistency_ratio: 0, rows: [] }),
      ),
      http.post("*/api/v1/supplier-items/", async ({ request }) => {
        posted.push(await request.json());
        return HttpResponse.json(condition({ id: "new" }), { status: 201 });
      }),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(
          page([
            { id: LOCAL, code: "SOTUROUL", name: "Sotu Roulements" },
            { id: IMPORTER, code: "SKF-EU", name: "SKF Europe" },
          ]),
        ),
      ),
      http.get("*/api/v1/contracts/", ({ request }) => {
        const query = new URL(request.url).searchParams;
        contractQueries.push(query);
        const rows = query.get("expiring_within")
          ? [contract()]
          : [contract(), contract({ id: "late", code: "CT-2027", days_left: 300 })];
        return HttpResponse.json(page(rows));
      }),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
    );
  });

  it("montre le fournisseur principal en tête et l'historique des prix en tableau", async () => {
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Fournisseurs et prix" }));
    const table = await screen.findByRole("table", { name: "Fournisseurs et prix" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("Sotu Roulements");
    expect(rows[0]).toHaveTextContent("Principal");
    expect(rows[1]).toHaveTextContent("SKF Europe");
    expect(rows[1]).toHaveTextContent("EUR");
    const history = await screen.findByRole("table", { name: "Historique des prix" });
    expect(within(history).getAllByRole("row")).toHaveLength(3);
    expect(history).toHaveTextContent("Bon de commande");
    // Le nom du fournisseur ouvre sa fiche (retour du 2026-11-16).
    expect(within(rows[0]).getByRole("link", { name: "Sotu Roulements" })).toHaveAttribute(
      "href",
      `/companies/${LOCAL}`,
    );
  });

  it("l'acheteur ajoute une condition d'achat", async () => {
    useMe(buyerFixture);
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Fournisseurs et prix" }));
    await user.click(await screen.findByRole("button", { name: "Ajouter un fournisseur" }));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: "SKF Europe" })).toBeInTheDocument(),
    );
    await user.selectOptions(within(dialog).getByLabelText("Fournisseur"), IMPORTER);
    await user.type(within(dialog).getByLabelText("Prix unitaire"), "4.35");
    await user.type(within(dialog).getByLabelText("Référence fournisseur"), "6205-2RSH");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({
      item: SKF_ID,
      supplier: IMPORTER,
      unit_price: "4.35",
      supplier_reference: "6205-2RSH",
    });
  });

  it("le magasinier lit les conditions sans pouvoir en ajouter", async () => {
    useMe(storekeeperFixture);
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Fournisseurs et prix" }));
    await screen.findByRole("table", { name: "Fournisseurs et prix" });
    expect(screen.queryByRole("button", { name: "Ajouter un fournisseur" })).toBeNull();
  });

  it("filtre les contrats à échéance proche et les signale", async () => {
    useMe(buyerFixture);
    const { user } = renderWithRouter("/purchasing/contracts");
    const table = await screen.findByRole("table", { name: "Contrats" });
    await waitFor(() => expect(within(table).getAllByRole("row")).toHaveLength(3));
    const [, soon, late] = within(table).getAllByRole("row");
    expect(soon).toHaveTextContent("Échéance proche");
    expect(late).not.toHaveTextContent("Échéance proche");
    await user.click(screen.getByLabelText("Échéance sous 60 jours"));
    await waitFor(() => expect(within(table).getAllByRole("row")).toHaveLength(2));
    expect(contractQueries.at(-1)?.get("expiring_within")).toBe("60");
  });
});
