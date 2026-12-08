import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Asset } from "./api";
import { LINE_ID, machine, MACHINE_ID, pressFamily } from "./fixtures";

const NEIGHBOUR_ID = "0193a1b2-0000-7000-8000-000000000598";
const node = (id: string, code: string, name: string) => ({
  id,
  code,
  name,
  node_type: "MACHINE",
  status: "IN_SERVICE",
  criticality: "B",
  asset_class_name: "Presse",
  has_children: false,
});

describe("onglet Localisation (bloc 3.3)", () => {
  let current: Asset;
  let treeRequests: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    current = machine();
    treeRequests = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", ({ request }) => {
        treeRequests.push(new URL(request.url).searchParams);
        return HttpResponse.json([
          node(MACHINE_ID, "PR-400", "Presse 400 t"),
          node(NEIGHBOUR_ID, "PR-250", "Presse 250 t"),
        ]);
      }),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/assets/:id/movements/", () =>
        HttpResponse.json(
          page([
            {
              id: "m2",
              moved_at: "2026-10-02T09:00:00Z",
              moved_by: { id: meFixture.id, full_name: meFixture.full_name },
              from_location: { id: "l9", code: "A-E2", name: "Ligne E2" },
              to_location: { id: LINE_ID, code: "A-E1", name: "Ligne E1" },
              from_parent: null,
              to_parent: null,
              reason: "Réimplantation",
            },
            {
              id: "m1",
              moved_at: "2025-03-01T09:00:00Z",
              moved_by: null,
              from_location: null,
              to_location: { id: "l9", code: "A-E2", name: "Ligne E2" },
              from_parent: null,
              to_parent: null,
              reason: "",
            },
          ]),
        ),
      ),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  async function openTab() {
    const rendered = renderWithRouter(`/assets/${MACHINE_ID}`);
    await rendered.user.click(await screen.findByRole("tab", { name: "Localisation" }));
    return rendered;
  }

  it("montre le chemin en noms, les machines voisines et le bouton Déplacer", async () => {
    await openTab();
    const path = await screen.findByRole("navigation", { name: "Emplacement actuel" });
    expect(within(path).getByRole("link", { name: "Ligne E1" })).toHaveAttribute(
      "href",
      `/locations?location=${LINE_ID}`,
    );
    const neighbours = await screen.findByRole("list", { name: "Machines voisines" });
    expect(within(neighbours).getByRole("link", { name: /PR-250/ })).toHaveAttribute(
      "href",
      `/assets/${NEIGHBOUR_ID}`,
    );
    expect(within(neighbours).queryByText(/PR-400/)).not.toBeInTheDocument();
    expect(treeRequests[0]?.get("location")).toBe(LINE_ID);
    expect(screen.getByRole("button", { name: "Déplacer" })).toBeInTheDocument();
  });

  it("affiche les déplacements en frise, du plus récent au plus ancien", async () => {
    await openTab();
    const timeline = await screen.findByRole("list", { name: "Historique des mouvements" });
    const items = within(timeline).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Ligne E2 → Ligne E1");
    expect(items[0]).toHaveTextContent("Réimplantation");
    expect(items[1]).toHaveTextContent("Non installée → Ligne E2");
  });

  it("une machine non installée n'a pas de voisines", async () => {
    current = machine({ location: null, location_path: [] });
    await openTab();
    expect(await screen.findByText("Non installée", { selector: "p *" })).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Machines voisines" })).not.toBeInTheDocument();
    expect(treeRequests).toHaveLength(0);
  });

  it("montre les positions sur le plan et le lien « Voir sur le plan » (lot 19.1)", async () => {
    const PLAN = "0193a1b2-0000-7000-8000-000000000990";
    const position = (id: string, x: string, from: string, to: string | null, reason: string) => ({
      id,
      floor_plan: PLAN,
      floor_plan_name: "Bâtiment A — Rez-de-chaussée",
      floor_plan_location: "Rez-de-chaussée",
      x_m: x,
      y_m: "10.000",
      rotation_deg: 0,
      width_m: null,
      depth_m: null,
      valid_from: from,
      valid_to: to,
      moved_by: null,
      reason,
    });
    server.use(
      http.get("*/api/v1/assets/:id/positions/", () =>
        HttpResponse.json([
          position("p2", "14.500", "2026-10-02T09:00:00Z", null, "Réimplantation"),
          position("p1", "12.000", "2025-03-01T09:00:00Z", "2026-10-02T09:00:00Z", ""),
        ]),
      ),
    );
    await openTab();
    const timeline = await screen.findByRole("list", { name: "Positions sur le plan" });
    const items = within(timeline).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("x 14,5 m, y 10 m");
    expect(items[0]).toHaveTextContent("actuelle");
    expect(items[0]).toHaveTextContent("Réimplantation");
    const link = screen.getByRole("link", { name: "Voir sur le plan" });
    expect(link.getAttribute("href")).toContain(`plan=${PLAN}`);
    expect(link.getAttribute("href")).toContain(`asset=${MACHINE_ID}`);
  });
});
