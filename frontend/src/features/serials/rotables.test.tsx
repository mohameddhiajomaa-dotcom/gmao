import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ITEM = "0193a1b2-0000-7000-8000-00000000b001";
const STORE = "0193a1b2-0000-7000-8000-00000000b002";
const UNIT = "0193a1b2-0000-7000-8000-00000000b011";
const REPAIR = "0193a1b2-0000-7000-8000-00000000b021";
const REPAIRER = "0193a1b2-0000-7000-8000-00000000b031";

const removedUnit = {
  id: UNIT,
  serial_number: "VF22-21-0001",
  item: ITEM,
  item_code: "ELN-VAR-00006",
  item_name: "Variateur de vitesse 22 kW",
  state: "REMOVED",
  state_display: "Déposée, à réparer",
  condition: "USED",
  condition_display: "D'occasion",
  warehouse: null,
  warehouse_code: null,
  site: SITE_SFX,
  site_code: "SFX",
  machine: null,
  machine_code: null,
  component: null,
  component_code: null,
  supplier: null,
  supplier_name: null,
  received_on: null,
  warranty_end: null,
  cumulative_usage: "15200.0",
  usage_since_repair: "9100.0",
  usage_unit: "HOURS",
  notes: "",
  can_change: true,
};

const openRepair = {
  id: REPAIR,
  code: "REP-2026-00001",
  serial_unit: UNIT,
  serial_number: "VF22-21-0001",
  item: ITEM,
  item_code: "ELN-VAR-00006",
  item_name: "Variateur de vitesse 22 kW",
  repair_type: "EXTERNAL",
  status: "IN_REPAIR",
  result: "",
  origin_state: "REMOVED",
  repairer: REPAIRER,
  repairer_name: "Rebobinage du Sud",
  work_order: null,
  work_order_code: null,
  work_order_state: null,
  purchase_order: "0193a1b2-0000-7000-8000-00000000b041",
  purchase_order_code: "BC-2026-00099",
  purchase_order_status: "SENT",
  warehouse: STORE,
  warehouse_code: "MAG-SFX",
  site: SITE_SFX,
  site_code: "SFX",
  component_code: "CP-11-AR01-VA1",
  machine_code: "CP-11",
  sent_at: "2026-11-01T08:00:00Z",
  expected_return_on: "2026-11-10",
  returned_at: null,
  cost: null,
  failure_description: "",
  diagnosis: "",
  is_overdue: true,
  can_change: true,
};

describe("page « Rotables »", () => {
  let sent: unknown[];
  beforeEach(() => {
    tokenStore.set("token");
    sent = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/serial-units/summary/", () =>
        HttpResponse.json([
          { state: "IN_STOCK", count: 3 },
          { state: "MOUNTED", count: 42 },
          { state: "REMOVED", count: 1 },
          { state: "IN_REPAIR", count: 1 },
          { state: "MISSING", count: 0 },
          { state: "RETURNED", count: 0 },
          { state: "SCRAPPED", count: 1 },
        ]),
      ),
      http.get("*/api/v1/serial-units/", () => HttpResponse.json(page([removedUnit]))),
      http.get("*/api/v1/warehouses/", () =>
        HttpResponse.json(
          page([{ id: STORE, code: "MAG-SFX", name: "Magasin central", is_default: true }]),
        ),
      ),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(page([{ id: REPAIRER, code: "REBOB", name: "Rebobinage du Sud" }])),
      ),
      http.get("*/api/v1/component-repairs/", () => HttpResponse.json(page([openRepair]))),
      http.post("*/api/v1/component-repairs/", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ ...openRepair, code: "REP-2026-00002" }, { status: 201 });
      }),
      http.post("*/api/v1/component-repairs/:id/return/", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ ...openRepair, status: "CLOSED", result: "REPAIRED" });
      }),
    );
  });

  it("compte les unités par état et envoie une unité déposée chez un réparateur", async () => {
    const { user } = renderWithRouter("/stock/rotables");
    expect(await screen.findByRole("heading", { name: "Rotables" })).toBeInTheDocument();
    expect(await screen.findByText("42")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Unités" });
    await user.click(within(table).getByRole("button", { name: "Envoyer en réparation" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Type"), "EXTERNAL");
    await user.selectOptions(await within(dialog).findByLabelText("Réparateur"), REPAIRER);
    await user.type(within(dialog).getByLabelText("Prix convenu (devise du réparateur)"), "300");
    await user.click(within(dialog).getByRole("button", { name: "Envoyer en réparation" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({
      serial_unit: UNIT,
      repair_type: "EXTERNAL",
      repairer: REPAIRER,
      unit_price: "300",
      warehouse: STORE,
    });
  });

  it("liste les réparations en retard et enregistre un retour", async () => {
    const { user } = renderWithRouter("/stock/rotables");
    await user.click(await screen.findByRole("tab", { name: "Réparations" }));
    const table = await screen.findByRole("table", { name: "Réparations" });
    expect(within(table).getByText("En retard")).toBeInTheDocument();
    expect(within(table).getByText("BC-2026-00099")).toBeInTheDocument();
    await user.click(within(table).getByRole("button", { name: "Retour" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Diagnostic"), "Condensateurs remplacés");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer le retour" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({
      result: "REPAIRED",
      warehouse: STORE,
      diagnosis: "Condensateurs remplacés",
    });
  });
});
