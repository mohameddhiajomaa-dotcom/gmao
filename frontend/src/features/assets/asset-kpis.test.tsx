import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { workOrder } from "@/features/work-orders/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { machine, MACHINE_ID, pressFamily } from "./fixtures";

function summary(overrides: Record<string, unknown> = {}) {
  return {
    period: { from: "2025-12-01", to: "2026-11-09" },
    reliability: {
      machines: 1,
      failures: 3,
      operating_hours: 293,
      downtime_hours: 6,
      mtbf_hours: 97.7,
      mttr_hours: 2,
      availability: 0.9799,
      production_loss: "150.500",
      request_response_hours: 2,
      ...overrides,
    },
    costs: {
      labor: "220.000",
      parts: "60.000",
      services: "20.000",
      total: "300.000",
      production_loss: "150.500",
      work_orders: 2,
    },
    replacement_ratio: 0.1,
  };
}

const months = [
  {
    month: "2026-01-01",
    labor: "220.000",
    parts: "60.000",
    services: "20.000",
    total: "300.000",
    production_loss: "150.500",
  },
  {
    month: "2026-02-01",
    labor: "0.000",
    parts: "0.000",
    services: "0.000",
    total: "0.000",
    production_loss: "0.000",
  },
];

describe("indicateurs de la fiche machine", () => {
  let reliability: Record<string, unknown>;
  let costQueries: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    reliability = {};
    costQueries = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/kpis/summary/", () => HttpResponse.json(summary(reliability))),
      http.get("*/api/v1/kpis/costs-by-month/", ({ request }) => {
        costQueries.push(new URL(request.url).searchParams);
        return HttpResponse.json(months);
      }),
      http.get("*/api/v1/work-orders/", () =>
        HttpResponse.json(
          page([
            workOrder({
              base_state: "CLOSED",
              actual_start: "2026-01-05T07:00:00Z",
              downtime_hours: 3,
              total_cost: "300.000",
            }),
          ]),
        ),
      ),
    );
  });

  async function openTab(name: string) {
    const result = renderWithRouter(`/assets/${MACHINE_ID}`);
    await result.user.click(await screen.findByRole("tab", { name }));
    return result;
  }

  it("montre MTBF, MTTR, disponibilité et les OT de la machine", async () => {
    await openTab("Historique OT");
    expect(await screen.findByText("97,7 h")).toBeInTheDocument();
    expect(screen.getByText("2,0 h")).toBeInTheDocument();
    expect(screen.getByText("98,0 %")).toBeInTheDocument();
    const link = await screen.findByRole("link", { name: "OT-2026-00142" });
    expect(link).toHaveAttribute("href", expect.stringContaining("/work-orders/"));
  });

  it("explique un MTBF vide", async () => {
    reliability = { failures: 0, mtbf_hours: null, mttr_hours: null, availability: 1 };
    await openTab("Historique OT");
    expect(await screen.findAllByText("Aucune défaillance sur la période")).not.toHaveLength(0);
  });

  it("montre les coûts par mois et le ratio à la valeur de remplacement", async () => {
    await openTab("Coûts");
    const table = await screen.findByRole("table", { name: "Coûts par mois" });
    // En-tête, deux mois, et le pied « Total » (bloc 4.2).
    expect(within(table).getAllByRole("row")).toHaveLength(4);
    expect(within(table).getAllByText("Total").length).toBeGreaterThan(1); // en-tête et pied
    expect(within(table).getAllByText("300,000").length).toBeGreaterThan(0);
    expect(screen.getByText("10,0 %")).toBeInTheDocument();
  });

  it("exclut les composants à la demande", async () => {
    const { user } = await openTab("Coûts");
    await screen.findByRole("table", { name: "Coûts par mois" });
    expect(costQueries.at(-1)?.get("include_components")).toBe("true");
    await user.click(screen.getByLabelText("Inclure les composants"));
    await waitFor(() => expect(costQueries.at(-1)?.get("include_components")).toBe("false"));
  });

  it("n'apparaît pas sans le droit de lire les OT", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter(`/assets/${MACHINE_ID}`);
    await screen.findByRole("tab", { name: "Général" });
    expect(screen.queryByRole("tab", { name: "Historique OT" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Coûts" })).not.toBeInTheDocument();
  });
});
