import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { workOrder, WO_ID } from "./fixtures";

const PART = "0193a1b2-0000-7000-8000-000000000f61";
const ITEM = "0193a1b2-0000-7000-8000-000000000f62";

function part(overrides: Record<string, unknown> = {}) {
  return {
    id: PART,
    item: ITEM,
    item_code: "HYD-JNT-00001",
    item_name: "Joint de vérin 80 mm",
    description: "",
    quantity_planned: "2.000",
    quantity_used: "0.000",
    unit_cost: null,
    cost: null,
    unit_code: "pce",
    warehouse: "0193a1b2-0000-7000-8000-000000000f63",
    warehouse_code: "MAG-SFX",
    is_stocked: true,
    qty_reserved: "2.000",
    qty_available: "8.000",
    ...overrides,
  };
}

describe("pièces stockées d'un OT", () => {
  let current: ReturnType<typeof part>;
  let issued: unknown[];
  let returned: unknown[];
  let issueReply: { served: string; shortfall: string };

  beforeEach(() => {
    tokenStore.set("token");
    current = part();
    issued = [];
    returned = [];
    issueReply = { served: "2.000", shortfall: "0.000" };
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/parts/", () => HttpResponse.json([current])),
      http.get("*/api/v1/work-orders/:id/tools/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/services/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/time-entries/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/costs/", () =>
        HttpResponse.json({
          planned: { labor: "0.000", parts: "30.000", services: "0.000", total: "30.000" },
          actual: { labor: "0.000", parts: "0.000", services: "0.000", total: "0.000" },
          production_loss: null,
          downtime_hours: null,
          downtime_cost_per_hour: null,
          incomplete: [],
        }),
      ),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ base_state: "IN_PROGRESS", can_execute: true })),
      ),
      http.get("*/api/v1/trades/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lots/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/work-orders/:id/parts/:pid/issue/", async ({ request }) => {
        issued.push(await request.json());
        current = part({ quantity_used: issueReply.served, cost: "30.000", unit_cost: "15.000" });
        return HttpResponse.json({ part: current, ...issueReply });
      }),
      http.post("*/api/v1/work-orders/:id/parts/:pid/return/", async ({ request }) => {
        const body = (await request.json()) as { quantity: string };
        returned.push(body);
        if (Number(body.quantity) > Number(current.quantity_used)) {
          return HttpResponse.json(
            {
              type: "validation_error",
              code: "invalid",
              detail: "Données invalides.",
              errors: { quantity: ["Entre 0 et 2 (quantité sortie)."] },
            },
            { status: 400 },
          );
        }
        return HttpResponse.json(current);
      }),
    );
  });

  async function openResources() {
    const result = renderWithRouter(`/work-orders/${WO_ID}`);
    await result.user.click(await screen.findByRole("tab", { name: "Ressources" }));
    await screen.findByText("HYD-JNT-00001");
    return result;
  }

  it("sort la quantité prévue et met la ligne à jour", async () => {
    const { user } = await openResources();
    await user.click(screen.getByRole("button", { name: "Sortir Joint de vérin 80 mm" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Quantité")).toHaveValue("2");
    await user.click(within(dialog).getByRole("button", { name: "Sortir" }));
    await waitFor(() => expect(issued).toEqual([{ quantity: "2" }]));
    const row = (await screen.findByText("HYD-JNT-00001")).closest("tr")!;
    expect(await within(row).findByText("2")).toBeInTheDocument();
  });

  it("signale une sortie servie en partie", async () => {
    issueReply = { served: "1.000", shortfall: "1.000" };
    const { user } = await openResources();
    await user.click(screen.getByRole("button", { name: "Sortir Joint de vérin 80 mm" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Sortir" }));
    expect(await screen.findByText("Rupture : 1 manquant")).toBeInTheDocument();
  });

  it("le retour ne dépasse pas la quantité sortie", async () => {
    current = part({ quantity_used: "2.000", cost: "30.000", unit_cost: "15.000" });
    const { user } = await openResources();
    await user.click(screen.getByRole("button", { name: "Retour Joint de vérin 80 mm" }));
    const dialog = await screen.findByRole("dialog");
    const quantity = within(dialog).getByLabelText("Quantité");
    await user.clear(quantity);
    await user.type(quantity, "3");
    await user.click(within(dialog).getByRole("button", { name: "Retour" }));
    expect(await within(dialog).findByText("Entre 0 et 2 (quantité sortie).")).toBeInTheDocument();
  });

  it("la quantité utilisée d'une pièce stockée ne se saisit pas", async () => {
    await openResources();
    expect(
      screen.queryByLabelText("Quantité utilisée : Joint de vérin 80 mm"),
    ).not.toBeInTheDocument();
    expect(screen.getByText(/MAG-SFX · réservé 2 · disponible 8/)).toBeInTheDocument();
  });
});
