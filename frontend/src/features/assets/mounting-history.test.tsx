import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { COMPONENT_ID, machine, MACHINE_ID, pressFamily } from "./fixtures";

const OT_1 = "0193a1b2-0000-7000-8000-000000000801";
const OT_2 = "0193a1b2-0000-7000-8000-000000000802";

function row(overrides: Record<string, unknown>) {
  return {
    id: "0193a1b2-0000-7000-8000-000000000811",
    asset: COMPONENT_ID,
    asset_code: "PR-400-M1",
    asset_name: "Moteur de pompe",
    machine_code: "PR-400",
    item: null,
    item_code: "ELE-MOT-00004",
    item_name: "Moteur asynchrone 4 kW",
    quantity: "1.000",
    mounted_at: "2026-11-16T09:30:00Z",
    removed_at: null,
    removal_reason: null,
    removal_reason_label: null,
    removal_comment: "",
    mount_work_order: OT_2,
    mount_work_order_code: "OT-2026-00042",
    removal_work_order: null,
    removal_work_order_code: null,
    part_cost: "100.000",
    replaced: null,
    ...overrides,
  };
}

const history = [
  row({}),
  row({
    id: "0193a1b2-0000-7000-8000-000000000812",
    mounted_at: "2024-03-01T00:00:00Z",
    removed_at: "2026-11-16T09:30:00Z",
    removal_reason_label: "Casse",
    removal_comment: "Bobinage grillé",
    mount_work_order: null,
    mount_work_order_code: null,
    removal_work_order: OT_1,
    removal_work_order_code: "OT-2026-00041",
    part_cost: null,
  }),
];

describe("poses et déposes d'une machine", () => {
  let rows: ReturnType<typeof row>[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    rows = history;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/mounting-history/", () => HttpResponse.json(page(rows))),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  async function openTab() {
    const result = renderWithRouter(`/assets/${MACHINE_ID}`);
    await result.user.click(await screen.findByRole("tab", { name: "Poses et déposes" }));
    return result;
  }

  it("montre la pose et la dépose avec leurs OT en liens", async () => {
    await openTab();
    const list = await screen.findByRole("list", { name: "Poses et déposes" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0]).getByRole("link", { name: "OT-2026-00042" })).toHaveAttribute(
      "href",
      `/work-orders/${OT_2}`,
    );
    expect(within(items[1]).getByText(/Casse/)).toBeInTheDocument();
    expect(within(items[1]).getByText(/Bobinage grillé/)).toBeInTheDocument();
    expect(within(items[1]).getByRole("link", { name: "OT-2026-00041" })).toBeInTheDocument();
    expect(within(items[1]).getByText(/990 j/)).toBeInTheDocument();
  });

  it("affiche un message quand rien n'est enregistré", async () => {
    rows = [];
    await openTab();
    expect(await screen.findByText("Aucun remplacement enregistré.")).toBeInTheDocument();
  });
});
