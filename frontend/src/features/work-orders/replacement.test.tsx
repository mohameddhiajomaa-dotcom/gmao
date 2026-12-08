import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { workOrder, WO_ID } from "./fixtures";

const COMPONENT = "0193a1b2-0000-7000-8000-000000000c01";
const ITEM = "0193a1b2-0000-7000-8000-000000000c02";
const STORE = "0193a1b2-0000-7000-8000-000000000c03";
const CASSE = "0193a1b2-0000-7000-8000-000000000c04";

const replaceable = [
  {
    id: COMPONENT,
    code: "PR-400-M1",
    name: "Moteur principal",
    spare_item: ITEM,
    spare_item_code: "ELE-MOT-00001",
    spare_item_name: "Moteur 7,5 kW",
    stocked: true,
    available: "3.000",
  },
];

const mounting = {
  id: "0193a1b2-0000-7000-8000-000000000c05",
  asset: COMPONENT,
  asset_code: "PR-400-M1",
  asset_name: "Moteur principal",
  machine_code: "PR-400",
  item: ITEM,
  item_code: "ELE-MOT-00001",
  item_name: "Moteur 7,5 kW",
  quantity: "1.000",
  mounted_at: "2026-11-16T09:30:00Z",
  removed_at: null,
  removal_reason: null,
  removal_reason_label: null,
  removal_comment: "",
  mount_work_order: WO_ID,
  mount_work_order_code: "OT-2026-00001",
  removal_work_order: null,
  removal_work_order_code: null,
  part_cost: "100.000",
  replaced: {
    removed_at: "2026-11-16T09:30:00Z",
    removal_reason_label: "Casse",
    removal_comment: "Bobinage grillé",
    item_code: "ELE-MOT-00001",
  },
};

describe("remplacement d'un composant depuis l'OT", () => {
  let state: "IN_PROGRESS" | "APPROVED";
  let sent: unknown[];
  let replacements: (typeof mounting)[];
  let reply: "ok" | "shortage";

  beforeEach(() => {
    tokenStore.set("token");
    state = "IN_PROGRESS";
    sent = [];
    replacements = [];
    reply = "ok";
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/parts/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/tools/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/services/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/time-entries/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/replaceable-components/", () =>
        HttpResponse.json(replaceable),
      ),
      http.get("*/api/v1/work-orders/:id/replacements/", () => HttpResponse.json(replacements)),
      http.post("*/api/v1/work-orders/:id/replace-component/", async ({ request }) => {
        sent.push(await request.json());
        if (reply === "shortage") {
          return HttpResponse.json(
            {
              type: "validation_error",
              code: "invalid",
              detail: "Données invalides.",
              errors: { quantity: ["Stock insuffisant : 0 disponible(s) pour 1."] },
            },
            { status: 400 },
          );
        }
        replacements = [mounting];
        return HttpResponse.json(mounting, { status: 201 });
      }),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ base_state: state, can_execute: true })),
      ),
      http.get("*/api/v1/warehouses/", () =>
        HttpResponse.json(
          page([{ id: STORE, code: "MAG-SFX", name: "Magasin central", is_default: true }]),
        ),
      ),
      http.get("*/api/v1/lookups/", ({ request }) => {
        const domain = new URL(request.url).searchParams.get("domain");
        return HttpResponse.json(
          page(
            domain === "removal_reason"
              ? [{ id: CASSE, code: "CASSE", label_fr: "Casse", label_en: "Breakage" }]
              : [],
          ),
        );
      }),
      http.get("*/api/v1/trades/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
    );
  });

  async function openResources() {
    const result = renderWithRouter(`/work-orders/${WO_ID}`);
    await result.user.click(await screen.findByRole("tab", { name: "Ressources" }));
    await screen.findByRole("region", { name: "Composants remplacés" });
    return result;
  }

  it("n'offre le remplacement que sur un OT en cours", async () => {
    state = "APPROVED";
    await openResources();
    expect(screen.queryByRole("button", { name: "Remplacer un composant" })).toBeNull();
  });

  it("préremplit la pièce de remplacement et envoie le remplacement", async () => {
    const { user } = await openResources();
    await user.click(await screen.findByRole("button", { name: "Remplacer un composant" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Disponible : 3")).toBeInTheDocument();
    expect(within(dialog).getByText("ELE-MOT-00001")).toBeInTheDocument();
    await user.selectOptions(await within(dialog).findByLabelText("Motif de dépose"), CASSE);
    await user.type(within(dialog).getByLabelText("Remarque"), "Bobinage grillé");
    await user.click(within(dialog).getByRole("button", { name: "Remplacer" }));
    await waitFor(() =>
      expect(sent).toEqual([
        {
          component: COMPONENT,
          removal_reason: CASSE,
          removal_comment: "Bobinage grillé",
          item: ITEM,
          warehouse: STORE,
          quantity: "1",
          removed_unit_destination: "",
          removed_serial_number: "",
          return_warehouse: null,
        },
      ]),
    );
    const section = screen.getByRole("region", { name: "Composants remplacés" });
    expect(await within(section).findByText("PR-400-M1")).toBeInTheDocument();
    expect(within(section).getByText(/Casse/)).toBeInTheDocument();
  });

  it("« Disponible » suit le magasin choisi (audit, défaut 101)", async () => {
    const OTHER = "0193a1b2-0000-7000-8000-00000000f1f2";
    server.use(
      http.get("*/api/v1/warehouses/", () =>
        HttpResponse.json(
          page([
            { id: STORE, code: "MAG-SFX", name: "Magasin central", is_default: true },
            { id: OTHER, code: "MAG-ATL", name: "Magasin atelier", is_default: false },
          ]),
        ),
      ),
      http.get("*/api/v1/stock/", ({ request }) => {
        const url = new URL(request.url);
        const mine = url.searchParams.get("warehouse") === OTHER;
        return HttpResponse.json(page(mine ? [{ id: "l", qty_available: "7.000" }] : []));
      }),
    );
    const { user } = await openResources();
    await user.click(await screen.findByRole("button", { name: "Remplacer un composant" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Disponible : 3")).toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Magasin"), OTHER);
    expect(await within(dialog).findByText("Disponible : 7")).toBeInTheDocument();
  });

  it("affiche le refus du serveur dans la fenêtre", async () => {
    reply = "shortage";
    const { user } = await openResources();
    await user.click(await screen.findByRole("button", { name: "Remplacer un composant" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(await within(dialog).findByLabelText("Motif de dépose"), CASSE);
    await user.click(within(dialog).getByRole("button", { name: "Remplacer" }));
    expect(
      await within(dialog).findByText("Stock insuffisant : 0 disponible(s) pour 1."),
    ).toBeInTheDocument();
  });
});
