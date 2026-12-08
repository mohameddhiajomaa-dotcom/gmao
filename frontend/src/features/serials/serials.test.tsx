import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState, type ReactNode } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { MovementDialog } from "@/features/stock/MovementDialogs";
import { workOrder } from "@/features/work-orders/fixtures";
import { ReplaceComponentDialog } from "@/features/work-orders/ReplaceComponentDialog";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { SerialNumbersInput } from "./SerialNumbersInput";
import { SerialUnitsTab } from "./SerialUnitsTab";

const ITEM = "0193a1b2-0000-7000-8000-00000000a001";
const STORE = "0193a1b2-0000-7000-8000-00000000a002";
const ANNEX = "0193a1b2-0000-7000-8000-00000000a003";
const UNIT_1 = "0193a1b2-0000-7000-8000-00000000a011";
const UNIT_2 = "0193a1b2-0000-7000-8000-00000000a012";
const MACHINE = "0193a1b2-0000-7000-8000-00000000a021";
const COMPONENT = "0193a1b2-0000-7000-8000-00000000a022";

function unit(id: string, serial: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    serial_number: serial,
    item: ITEM,
    item_code: "ELE-MOT-00007",
    item_name: "Moteur 15 kW",
    state: "IN_STOCK",
    state_display: "En stock",
    condition: "NEW",
    condition_display: "Neuve",
    warehouse: STORE,
    warehouse_code: "MAG-SFX",
    site: null,
    site_code: "SFX",
    machine: null,
    machine_code: null,
    component: null,
    component_code: null,
    supplier: null,
    supplier_name: null,
    received_on: "2026-11-02",
    warranty_end: null,
    cumulative_usage: "0.0",
    usage_since_repair: "0.0",
    usage_unit: "",
    notes: "",
    can_change: true,
    ...extra,
  };
}

/** Rend un composant seul, dans un routeur minimal (ses liens en ont besoin). */
function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createRouter({
    routeTree: createRootRoute({ component: () => <>{node}</> }),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { user };
}

function Numbers({ expected }: { expected?: number }) {
  const [value, setValue] = useState<string[]>([]);
  return <SerialNumbersInput id="sn" value={value} onChange={setValue} expected={expected} />;
}

beforeEach(() => {
  tokenStore.set("token");
  server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
});

describe("saisie des n° de série", () => {
  it("ajoute à Entrée, découpe un collage, ignore les doublons et compte", async () => {
    const { user } = wrap(<Numbers expected={3} />);
    const input = await screen.findByLabelText("N° de série");
    await user.type(input, "sn-1{Enter}");
    await user.click(input);
    await user.paste("SN-2, SN-3\nsn-1");
    const list = screen.getByRole("list", { name: "N° saisis" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((row) => row.textContent),
    ).toEqual(["SN-1", "SN-2", "SN-3"]);
    expect(screen.getByTestId("sn-counter")).toHaveTextContent("3 / 3");
    await user.click(screen.getByRole("button", { name: "Retirer SN-2" }));
    expect(screen.getByTestId("sn-counter")).toHaveTextContent("2 / 3");
  });
});

describe("mouvements d'un article sérialisé", () => {
  let sent: unknown[];
  beforeEach(() => {
    sent = [];
    server.use(
      http.get("*/api/v1/warehouses/", () =>
        HttpResponse.json(
          page([
            { id: STORE, code: "MAG-SFX", name: "Magasin central", is_default: true },
            { id: ANNEX, code: "MAG-ELE", name: "Atelier électrique", is_default: false },
          ]),
        ),
      ),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lots/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/items/:id/", () =>
        HttpResponse.json({ id: ITEM, code: "ELE-MOT-00007", tracking: "SERIAL" }),
      ),
      http.get("*/api/v1/scan/", () =>
        HttpResponse.json({
          kind: "serial",
          id: UNIT_1,
          code: "SN-1",
          label: "Moteur 15 kW",
          item: ITEM,
          warehouse: STORE,
        }),
      ),
      http.get("*/api/v1/serial-units/", () =>
        HttpResponse.json(page([unit(UNIT_1, "SN-1"), unit(UNIT_2, "SN-2")])),
      ),
      http.post("*/api/v1/stock-movements/transfer/", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json([], { status: 201 });
      }),
    );
  });

  it("un transfert part avec les unités choisies, la quantité suit", async () => {
    const { user } = wrap(<MovementDialog kind="transfer" onClose={() => {}} />);
    await user.type(await screen.findByLabelText("Code scanné"), "SN:ELE-MOT-00007:SN-1{Enter}");
    const picker = await screen.findByRole("checkbox", { name: "SN-1" });
    await waitFor(() => expect(picker).toBeChecked());
    await user.click(screen.getByRole("checkbox", { name: "SN-2" }));
    expect(screen.queryByLabelText("Quantité")).toBeNull();
    await user.selectOptions(screen.getByLabelText("Vers le magasin"), ANNEX);
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({
      item: ITEM,
      warehouse: STORE,
      target: ANNEX,
      quantity: "2",
      serial_units: [UNIT_1, UNIT_2],
    });
  });

  it("la sortie d'un article sérialisé renvoie vers le remplacement de composant", async () => {
    const { user } = wrap(<MovementDialog kind="issue" onClose={() => {}} />);
    await user.type(await screen.findByLabelText("Code scanné"), "SN-1{Enter}");
    expect(await screen.findByRole("note")).toHaveTextContent("Remplacer un composant");
    expect(screen.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  });
});

describe("onglet « Numéros de série »", () => {
  it("liste les unités de l'article et propose leurs étiquettes", async () => {
    server.use(
      http.get("*/api/v1/serial-units/", () =>
        HttpResponse.json(
          page([
            unit(UNIT_1, "SN-1"),
            unit(UNIT_2, "SN-2", {
              state: "MOUNTED",
              state_display: "Montée",
              warehouse: null,
              warehouse_code: null,
              machine: MACHINE,
              machine_code: "PR-400",
              component: COMPONENT,
              component_code: "PR-400-M1",
            }),
          ]),
        ),
      ),
    );
    const { user } = wrap(<SerialUnitsTab itemId={ITEM} tracking="SERIAL" />);
    const table = await screen.findByRole("table", { name: "Numéros de série" });
    expect(within(table).getByText("PR-400-M1 (PR-400)")).toBeInTheDocument();
    expect(within(table).getByText("Montée")).toBeInTheDocument();
    const labels = screen.getByRole("button", { name: "Étiquettes (0)" });
    expect(labels).toBeDisabled();
    await user.click(within(table).getByRole("checkbox", { name: "SN-1" }));
    expect(screen.getByRole("button", { name: "Étiquettes (1)" })).toBeEnabled();
  });

  it("un article réparable non suivi propose le passage, n° par magasin", async () => {
    let body: unknown = null;
    server.use(
      http.get("*/api/v1/stock/", () =>
        HttpResponse.json(
          page([
            {
              id: "line",
              warehouse: STORE,
              warehouse_code: "MAG-SFX",
              qty_on_hand: "2.000",
              stock_unit: "pce",
            },
          ]),
        ),
      ),
      http.post("*/api/v1/items/:id/convert-to-serial/", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ units: 2 });
      }),
    );
    const { user } = wrap(<SerialUnitsTab itemId={ITEM} tracking="NONE" />);
    await user.click(
      await screen.findByRole("button", { name: "Passer au suivi par n° de série" }),
    );
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("MAG-SFX · 2 pce"), "A-1{Enter}");
    await user.click(
      within(dialog).getByRole("button", { name: "Passer au suivi par n° de série" }),
    );
    await waitFor(() => expect(body).toEqual({ numbers: { [STORE]: ["A-1"] } }));
  });
});

describe("fiche d'une unité", () => {
  it("montre où elle est, son journal et ses poses", async () => {
    server.use(
      http.get("*/api/v1/serial-units/:id/events/", () =>
        HttpResponse.json([
          {
            id: "e2",
            event_type: "MOUNTED",
            event_display: "Posée",
            at: "2026-11-10T08:00:00Z",
            by_name: "Amine Mansour",
            from_state: "IN_STOCK",
            to_state: "MOUNTED",
            warehouse: STORE,
            warehouse_code: "MAG-SFX",
            machine: MACHINE,
            machine_code: "PR-400",
            component: COMPONENT,
            component_code: "PR-400-M1",
            work_order: null,
            work_order_code: null,
            movement: null,
            comment: "",
          },
        ]),
      ),
      http.get("*/api/v1/serial-units/:id/mountings/", () =>
        HttpResponse.json([
          {
            id: "m1",
            machine: MACHINE,
            machine_code: "PR-400",
            asset: COMPONENT,
            component_code: "PR-400-M1",
            component_name: "Moteur principal",
            mounted_at: "2026-11-10T08:00:00Z",
            removed_at: null,
            removal_reason_label: null,
            removal_destination: "",
            usage: null,
            mount_work_order: null,
            mount_work_order_code: null,
            removal_work_order: null,
            removal_work_order_code: null,
          },
        ]),
      ),
      http.get("*/api/v1/serial-units/:id/", () =>
        HttpResponse.json(
          unit(UNIT_1, "SN-1", {
            state: "MOUNTED",
            state_display: "Montée",
            warehouse: null,
            warehouse_code: null,
            machine: MACHINE,
            machine_code: "PR-400",
            component: COMPONENT,
            component_code: "PR-400-M1",
            cumulative_usage: "1250.0",
            usage_unit: "HOURS",
          }),
        ),
      ),
    );
    renderWithRouter(`/stock/serial-units/${UNIT_1}`);
    expect(await screen.findByRole("heading", { name: /SN-1/ })).toBeInTheDocument();
    expect(screen.getByText(/Montée sur/)).toBeInTheDocument();
    const journal = screen.getByRole("list", { name: "Journal de l'unité" });
    expect(within(journal).getByText("Posée")).toBeInTheDocument();
    expect(screen.getByLabelText("Fin de garantie")).toBeInTheDocument();
  });
});

describe("remplacement d'un composant sérialisé", () => {
  it("demande l'unité posée, le n° de la pièce déposée et sa destination", async () => {
    const CASSE = "0193a1b2-0000-7000-8000-00000000a031";
    let sent: unknown = null;
    server.use(
      http.get("*/api/v1/warehouses/", () =>
        HttpResponse.json(
          page([{ id: STORE, code: "MAG-SFX", name: "Magasin central", is_default: true }]),
        ),
      ),
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(page([{ id: CASSE, code: "CASSE", label_fr: "Casse", label_en: "" }])),
      ),
      http.get("*/api/v1/serial-units/", () => HttpResponse.json(page([unit(UNIT_1, "SN-1")]))),
      http.post("*/api/v1/work-orders/:id/replace-component/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const node = {
      id: COMPONENT,
      code: "PR-400-M1",
      name: "Moteur principal",
      spare_item: ITEM,
      spare_item_code: "ELE-MOT-00007",
      spare_item_name: "Moteur 15 kW",
      stocked: true,
      available: "1.000",
      tracking: "SERIAL",
      mounted_unit: null,
      units_available: 1,
    };
    const { user } = wrap(
      <ReplaceComponentDialog
        workOrder={workOrder({ base_state: "IN_PROGRESS" })}
        nodes={[node]}
        onClose={() => {}}
      />,
    );
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByLabelText("Quantité")).toBeNull();
    await user.selectOptions(await within(dialog).findByLabelText("Motif de dépose"), CASSE);
    await user.click(await within(dialog).findByRole("checkbox", { name: "SN-1" }));
    await user.type(within(dialog).getByLabelText("N° de série de la pièce déposée"), "old-7");
    await user.selectOptions(
      within(dialog).getByLabelText("Destination de la pièce déposée"),
      "STOCK",
    );
    expect(within(dialog).getByLabelText("Magasin de retour")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Remplacer" }));
    await waitFor(() =>
      expect(sent).toMatchObject({
        component: COMPONENT,
        removal_reason: CASSE,
        quantity: "1",
        serial_unit: UNIT_1,
        removed_serial_number: "old-7",
        removed_unit_destination: "STOCK",
        return_warehouse: STORE,
      }),
    );
  });
});
