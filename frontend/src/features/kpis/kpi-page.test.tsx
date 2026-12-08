import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const LINE_E1 = "0193a1b2-0000-7000-8000-000000000c01";
const PRESS = "0193a1b2-0000-7000-8000-000000000c11";

const summary = {
  period: { from: "2025-12-01", to: "2026-11-09" },
  reliability: {
    machines: 40,
    failures: 21,
    operating_hours: 2051.5,
    downtime_hours: 30.2,
    mtbf_hours: 97.7,
    mttr_hours: 1.4,
    availability: 0.9862,
    production_loss: "8450.000",
    request_response_hours: 1.6,
  },
  costs: {
    labor: "5200.000",
    parts: "3100.000",
    services: "900.000",
    total: "9200.000",
    production_loss: "8450.000",
    work_orders: 30,
  },
  replacement_ratio: null,
  labor_cost_visible: true,
};

describe("page Indicateurs", () => {
  let summaryQueries: URLSearchParams[];
  let breakdownQueries: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    summaryQueries = [];
    breakdownQueries = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/kpis/failures/", () =>
        HttpResponse.json({
          rows: [],
          pareto: [
            {
              mode: "Fuite (graisse, huile)",
              code: "MEC-FUI",
              count: 4,
              downtime_hours: 12,
              to_classify: false,
            },
            { mode: "À classer", code: "", count: 1, downtime_hours: 1, to_classify: true },
          ],
          classified_rate: 80,
          to_classify: 1,
        }),
      ),
      http.get("*/api/v1/kpis/summary/", ({ request }) => {
        summaryQueries.push(new URL(request.url).searchParams);
        return HttpResponse.json(summary);
      }),
      http.get("*/api/v1/kpis/costs-by-month/", () =>
        HttpResponse.json([
          {
            month: "2026-10-01",
            labor: "500.000",
            parts: "200.000",
            services: "0.000",
            total: "700.000",
            production_loss: "300.000",
          },
        ]),
      ),
      http.get("*/api/v1/kpis/top-assets/", () =>
        HttpResponse.json([
          {
            asset_id: PRESS,
            code: "PR-250",
            name: "Presse 250 t",
            failures: 7,
            downtime_hours: 9.5,
            production_loss: "2375.000",
            cost: "1840.000",
            criticality: "A",
            fmea_max_criticality: 27,
            fmea: null,
          },
        ]),
      ),
      // Lot 22.2 : Pareto par machine ou par coût, MTBF par type de composant.
      http.get("*/api/v1/kpis/failure-pareto/", ({ request }) => {
        const by = new URL(request.url).searchParams.get("by");
        return HttpResponse.json({
          by,
          labor_included: by !== "cost",
          rows: [
            {
              asset_id: PRESS,
              code: "PR-250",
              name: "Presse 250 t",
              count: 7,
              downtime_hours: 9.5,
              cost: "1840.000",
              cumulative_percent: 70,
            },
            {
              asset_id: "0193a1b2-0000-7000-8000-000000000a99",
              code: "CP-11",
              name: "Compresseur",
              count: 3,
              downtime_hours: 2,
              cost: "420.000",
              cumulative_percent: 100,
            },
          ],
        });
      }),
      http.get("*/api/v1/kpis/component-types/", () =>
        HttpResponse.json([
          {
            asset_class: "0193a1b2-0000-7000-8000-000000000a98",
            code: "MOT",
            name: "Moteur",
            components: 12,
            failures: 4,
            operating_hours: 18000,
            downtime_hours: 10,
            mtbf_hours: 4500,
            mttr_hours: 2.5,
          },
        ]),
      ),
      http.get("*/api/v1/kpis/cost-breakdown/", ({ request }) => {
        const params = new URL(request.url).searchParams;
        breakdownQueries.push(params);
        return HttpResponse.json(
          params.get("by") === "machine"
            ? [
                {
                  id: PRESS,
                  code: "PR-250",
                  name: "Presse 250 t",
                  total: "4100.000",
                  production_loss: "2375.000",
                  work_orders: 9,
                },
              ]
            : [
                {
                  id: LINE_E1,
                  code: "A-E1",
                  name: "Ligne d'emboutissage E1",
                  total: "6100.000",
                  production_loss: "5000.000",
                  work_orders: 18,
                },
                {
                  id: null,
                  code: "",
                  name: "Hors ligne",
                  total: "3100.000",
                  production_loss: "3450.000",
                  work_orders: 12,
                },
              ],
        );
      }),
      http.get("*/api/v1/locations/", () =>
        HttpResponse.json(
          page([
            {
              id: LINE_E1,
              site: SITE_SFX,
              code: "A-E1",
              name: "Ligne d'emboutissage E1",
              location_type: "LINE",
            },
          ]),
        ),
      ),
    );
  });

  it("charge le premier site et affiche les indicateurs", async () => {
    renderWithRouter("/indicators");
    expect(await screen.findByText("97,7 h")).toBeInTheDocument();
    expect(screen.getByText("98,6 %")).toBeInTheDocument();
    expect(screen.getByText("1,6 h")).toBeInTheDocument();
    expect(summaryQueries.at(-1)?.get("site")).toBe(SITE_SFX);
    expect(await screen.findByRole("link", { name: /PR-250/ })).toBeInTheDocument();
  });

  it("affiche la part du préventif, la réalisation des PM et le backlog (lot 25.1)", async () => {
    server.use(
      http.get("*/api/v1/kpis/advanced/", () =>
        HttpResponse.json({
          preventive: {
            preventive_hours: "215.20",
            corrective_hours: "213.90",
            preventive_share: "0.502",
            corrective_share: "0.498",
          },
          pm: { due: 164, on_time: 121, rate: "0.738" },
          backlog: {
            remaining_hours: "41.20",
            weekly_capacity: "756.00",
            weeks: "0.05",
            without_estimate: 12,
          },
          suppliers: { received_lines: 35, on_time_rate: 0.7714, conformity_rate: 0.8763 },
        }),
      ),
      http.get("*/api/v1/stock-analyses/", () => new HttpResponse(null, { status: 403 })),
    );
    renderWithRouter("/indicators");
    const block = await screen.findByRole("region", {
      name: "Préventif, backlog, stock et fournisseurs",
    });
    expect(block).toHaveTextContent("Part du préventif50,2 %");
    expect(block).toHaveTextContent("121 à temps sur 164 échus");
    expect(block).toHaveTextContent("0,1 semaine");
    expect(block).toHaveTextContent("12 OT sans temps estimé");
    expect(block).toHaveTextContent("77,1 %");
  });

  it("change le Pareto par machine puis par coût (lot 22.2)", async () => {
    const { user } = renderWithRouter("/indicators");
    await user.click(await screen.findByRole("tab", { name: "Par machine" }));
    const byMachine = await screen.findByRole("table", { name: "Pareto des pannes par machine" });
    expect(within(byMachine).getByRole("row", { name: /PR-250/ })).toHaveTextContent("70 %");
    await user.click(screen.getByRole("tab", { name: "Par coût" }));
    const byCost = await screen.findByRole("table", { name: "Pareto des pannes par coût" });
    expect(within(byCost).getByRole("row", { name: /CP-11/ })).toHaveTextContent("100 %");
    expect(screen.getByText(/Coût hors main-d'œuvre/)).toBeInTheDocument();
  });

  it("affiche le MTBF par type de composant et la criticité du top 10 (lot 22.2)", async () => {
    renderWithRouter("/indicators");
    const types = await screen.findByRole("table", { name: "MTBF par type de composant" });
    const motors = within(types).getByRole("row", { name: /Moteur/ });
    expect(motors).toHaveTextContent("12");
    expect(motors).toHaveTextContent(/4\s500,0 h/);
    const top = await screen.findByRole("table", { name: "Machines les plus en panne" });
    expect(within(top).getByRole("row", { name: /PR-250/ })).toHaveTextContent("27");
  });

  it("montre le Pareto par mode et le taux de défaillances classées (bloc 1.2)", async () => {
    renderWithRouter("/indicators");
    const pareto = await screen.findByRole("table", { name: "Pareto par mode de défaillance" });
    expect(within(pareto).getByRole("row", { name: /MEC-FUI/ })).toHaveTextContent("4");
    expect(screen.getByText("80 % classées")).toBeInTheDocument();
  });

  it("montre les coûts hors main-d'œuvre à un lecteur non autorisé (E56)", async () => {
    server.use(
      http.get("*/api/v1/kpis/summary/", () =>
        HttpResponse.json({
          ...summary,
          costs: { ...summary.costs, labor: null, total: null },
          labor_cost_visible: false,
        }),
      ),
      http.get("*/api/v1/kpis/costs-by-month/", () =>
        HttpResponse.json([
          {
            month: "2026-10-01",
            labor: null,
            parts: "200.000",
            services: "50.000",
            total: null,
            production_loss: "300.000",
          },
        ]),
      ),
    );
    renderWithRouter("/indicators");
    expect(await screen.findByText("Coût hors main-d'œuvre")).toBeInTheDocument();
    expect(screen.getByText(/4\s000,000/)).toBeInTheDocument();
    const months = await screen.findByRole("table", { name: "Coûts par mois" });
    expect(within(months).queryByRole("columnheader", { name: "Main d'œuvre" })).toBeNull();
    expect(within(months).getByRole("row", { name: /oct/i })).toHaveTextContent("250,000");
  });

  it("garde la période dans l'adresse", async () => {
    const { router, user } = renderWithRouter("/indicators");
    await screen.findByText("97,7 h");
    // Bloc 4.2 : la période se choisit par boutons.
    await user.click(screen.getByRole("button", { name: "Année en cours" }));
    await waitFor(() => expect(router.state.location.search).toMatchObject({ period: "thisYear" }));
    const year = new Date().getFullYear();
    await waitFor(() => expect(summaryQueries.at(-1)?.get("from")).toBe(`${year}-01-01`));
  });

  it("tableau des coûts triable avec total en pied (bloc 4.2)", async () => {
    const { user } = renderWithRouter("/indicators");
    const table = await screen.findByRole("table", { name: "Coûts par ligne" });
    expect(within(table).getAllByText("Total").length).toBeGreaterThan(1); // en-tête et pied
    const header = within(table).getByRole("button", { name: "Trier par Total" });
    await user.click(header);
    expect(header.closest("th")).toHaveAttribute("aria-sort", "ascending");
  });

  it("filtre sur une ligne depuis la répartition des coûts", async () => {
    const { user } = renderWithRouter("/indicators");
    const table = await screen.findByRole("table", { name: "Coûts par ligne" });
    await user.click(within(table).getByRole("button", { name: /Ligne d'emboutissage E1/ }));
    await waitFor(() => expect(summaryQueries.at(-1)?.get("location")).toBe(LINE_E1));
    expect(await screen.findByRole("table", { name: "Coûts par machine" })).toBeInTheDocument();
    expect(breakdownQueries.at(-1)?.get("by")).toBe("machine");
  });

  it("apparaît dans le menu pour qui lit les OT seulement", async () => {
    renderWithRouter("/indicators");
    const menu = await screen.findByRole("navigation", { name: "Navigation" });
    expect(within(menu).getByRole("link", { name: "Indicateurs" })).toBeInTheDocument();
  });

  it("n'apparaît pas dans le menu sans le droit de lire les OT", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/");
    const menu = await screen.findByRole("navigation", { name: "Navigation" });
    expect(within(menu).queryByRole("button", { name: /^Pilotage/ })).toBeNull();
    expect(screen.queryByRole("link", { name: "Indicateurs" })).not.toBeInTheDocument();
  });
});
