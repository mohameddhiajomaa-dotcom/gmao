import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const BELT = "0193a1b2-0000-7000-8000-000000000f41";

function analyses() {
  return {
    value: "295234.698",
    rotation: { issued_value: "32317.232", average_value: "300920.954", rate: "0.11" },
    service: {
      served: 39,
      stockouts: 1,
      requested: 40,
      rate: "0.975",
      by_criticality: [
        { criticality: "VITAL", served: 1, stockouts: 1, rate: "0.500", target: "0.990" },
        { criticality: "IMPORTANT", served: 8, stockouts: 0, rate: "1.000", target: "0.950" },
        { criticality: "STANDARD", served: 30, stockouts: 0, rate: "1.000", target: "0.900" },
      ],
    },
    stockouts: [],
    abc: [{ importance: "A", criticality: "VITAL", items: 3, value: "12000.000" }],
    dormant: [
      {
        item: BELT,
        item_code: "ART-00041",
        item_name: "Courroie SPA 1250",
        criticality: "STANDARD",
        qty: "5.000",
        value: "100.000",
        last_issue_at: null,
      },
    ],
    obsolete: [],
  };
}

describe("Stock › Analyses (lot 25.1)", () => {
  let months: string[];

  beforeEach(() => {
    tokenStore.set("token");
    months = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/stock-analyses/", ({ request }) => {
        months.push(new URL(request.url).searchParams.get("months") ?? "");
        return HttpResponse.json(analyses());
      }),
    );
  });

  it("montre le taux de service par criticité, l'ABC et le stock dormant", async () => {
    const { user } = renderWithRouter("/stock/analyses");
    const service = await screen.findByRole("table", { name: "Taux de service par criticité" });
    const vital = within(service).getByRole("row", { name: /Vitale/ });
    expect(vital).toHaveTextContent("50,0 %");
    expect(vital).toHaveTextContent("99,0 %");
    const abc = screen.getByRole("table", { name: "Importance × criticité" });
    expect(within(abc).getByRole("row", { name: /^A/ })).toHaveTextContent("3 art.");
    expect(screen.getByRole("table", { name: "Stock dormant" })).toHaveTextContent(
      "Courroie SPA 1250",
    );
    await user.selectOptions(screen.getByLabelText("Sans sortie depuis"), "24");
    await waitFor(() => expect(months).toContain("24"));
  });
});
