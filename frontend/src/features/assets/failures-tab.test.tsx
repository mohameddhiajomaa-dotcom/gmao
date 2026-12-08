import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { MACHINE_ID, machine, pressFamily } from "./fixtures";

export const failureAnalysis = {
  rows: [
    {
      work_order: "0193a1b2-0000-7000-8000-000000000f71",
      code: "OT-2026-00142",
      title: "Fuite vérin coussin",
      state: "CLOSED",
      occurred_at: "2026-10-12T07:15:00Z",
      start: "2026-10-12T07:15:00Z",
      end: "2026-10-12T13:40:00Z",
      downtime_hours: 6.42,
      target_code: "PR-400",
      symptom: "Fuite",
      mode: "Fuite (graisse, huile)",
      mode_code: "MEC-FUI",
      cause: "Joint détérioré",
      remedy: "Remplacement du joint",
      component_code: "PR-400-V1",
      to_classify: false,
      observed: "",
      production_loss: "5460.000",
    },
    {
      work_order: "0193a1b2-0000-7000-8000-000000000f72",
      code: "OT-2026-00160",
      title: "Huile au sol",
      state: "CLOSED",
      occurred_at: "2026-11-02T09:00:00Z",
      start: null,
      end: null,
      downtime_hours: 0,
      target_code: "PR-400",
      symptom: "",
      mode: "",
      mode_code: "",
      cause: "",
      remedy: "",
      component_code: "",
      to_classify: true,
      observed: "Dégagement d'huile au pied du vérin",
      production_loss: null,
    },
  ],
  pareto: [
    {
      mode: "Fuite (graisse, huile)",
      code: "MEC-FUI",
      count: 1,
      downtime_hours: 6.42,
      to_classify: false,
    },
    { mode: "À classer", code: "", count: 1, downtime_hours: 0, to_classify: true },
  ],
  classified_rate: 50,
  to_classify: 1,
};

describe("onglet Défaillances de la machine (bloc 1.2)", () => {
  let queries: URLSearchParams[];

  beforeEach(() => {
    queries = [];
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/kpis/failures/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json(failureAnalysis);
      }),
    );
  });

  it("liste les pannes et défaillances avec le Pareto par mode", async () => {
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Défaillances" }));
    const table = await screen.findByRole("table", { name: "Historique des défaillances" });
    const leak = within(table).getByRole("row", { name: /OT-2026-00142/ });
    expect(leak).toHaveTextContent("Fuite (graisse, huile)");
    expect(leak).toHaveTextContent("Joint détérioré");
    expect(leak).toHaveTextContent("6,4 h");
    const pending = within(table).getByRole("row", { name: /OT-2026-00160/ });
    expect(pending).toHaveTextContent("À classer");
    expect(pending).toHaveTextContent("Dégagement d'huile au pied du vérin");
    const pareto = screen.getByRole("table", { name: "Pareto par mode de défaillance" });
    expect(within(pareto).getAllByRole("row")).toHaveLength(3);
    expect(screen.getByText("50 % classées")).toBeInTheDocument();
    expect(queries.at(-1)?.get("asset")).toBe(MACHINE_ID);
  });
});
