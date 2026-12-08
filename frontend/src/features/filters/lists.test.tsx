import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { listQuery as assetsQuery } from "@/features/assets/api";
import { listQuery as employeesQuery } from "@/features/employees/api";
import { listQuery as itemsQuery } from "@/features/items/api";
import { statuses, workOrder, woTypes } from "@/features/work-orders/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const TEAM = "0193a1b2-0000-7000-8000-00000000f101";

describe("listes branchées sur le filtre sur mesure (bloc 6.3)", () => {
  let queries: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    window.history.replaceState(null, "", "/");
    queries = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json(page([workOrder()]));
      }),
      http.get("*/api/v1/work-order-statuses/", () => HttpResponse.json(page(statuses))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page(woTypes))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/filters/:resource/options/:field/", () =>
        HttpResponse.json([{ id: TEAM, label: "EQ-MEC — Mécanique" }]),
      ),
    );
  });

  it("la liste des OT envoie `where` et garde les filtres existants", async () => {
    const { user } = renderWithRouter("/work-orders");
    await screen.findByRole("link", { name: "OT-2026-00142" });
    await user.click(await screen.findByRole("button", { name: /^Équipe/ }));
    await user.click(await screen.findByLabelText("EQ-MEC — Mécanique"));
    await user.click(screen.getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(queries.at(-1)?.get("where")).toBeTruthy());
    expect(JSON.parse(queries.at(-1)?.get("where") ?? "{}")).toEqual({
      op: "and",
      rules: [{ field: "team", operator: "in", value: [TEAM] }],
    });
    expect(queries.at(-1)?.get("open")).toBe("true");
    expect(screen.getByRole("status")).toHaveTextContent("1 résultat");
    expect(window.location.search).toMatch(/[?&]f=/);
  });

  it("machines, articles et personnel passent `where` à l'API (et à l'export)", () => {
    const where = JSON.stringify({ op: "and", rules: [] });
    expect(assetsQuery({ page: 1, search: "", where, nodeType: "MACHINE" }).where).toBe(where);
    expect(itemsQuery({ page: 1, search: "", where }).where).toBe(where);
    expect(employeesQuery({ page: 1, search: "", where }).where).toBe(where);
  });
});
