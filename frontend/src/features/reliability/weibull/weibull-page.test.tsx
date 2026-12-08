import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { machine } from "@/features/assets/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { analysisFixture, PRESS_250, robotsFixture } from "./fixtures";

const URL = `/reliability/weibull?asset=${PRESS_250}`;

describe("page « Loi de Weibull » (lot 29.2)", () => {
  let history: unknown[];
  let posted: unknown[];
  let answer: () => Response;

  beforeEach(() => {
    tokenStore.set("token");
    history = [];
    posted = [];
    answer = () => HttpResponse.json(analysisFixture(), { status: 201 });
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/:id/", () =>
        HttpResponse.json(machine({ id: PRESS_250, code: "PR-250", name: "Presse 250 t" })),
      ),
      http.get("*/api/v1/reliability/weibull/", () => HttpResponse.json(page(history))),
      http.post("*/api/v1/reliability/weibull/", async ({ request }) => {
        posted.push(await request.json());
        return answer();
      }),
    );
  });

  it("computes an analysis and explains it", async () => {
    const { user } = renderWithRouter(URL);
    await screen.findByText("PR-250");
    await user.click(screen.getByRole("button", { name: "Calculer" }));
    const result = await screen.findByRole("region", { name: "Résultat" });
    expect(posted).toEqual([{ asset: PRESS_250, method: "MLE", target_reliability: 0.9 }]);
    expect(within(result).getByText("PR-250 · Presse 250 t")).toBeInTheDocument();
    expect(within(result).getByText("1,38")).toBeInTheDocument();
    expect(within(result).getByText("824 h")).toBeInTheDocument();
    expect(within(result).getByText("0,89")).toBeInTheDocument();
    expect(result).toHaveTextContent("6 temps entre défaillances · 1 suspension");
    expect(result).toHaveTextContent("Usure (β > 1,2)");
    expect(result).toHaveTextContent(
      "Intervalle recommandé : 162 h de fonctionnement, soit ≈ 13 jours, pour une fiabilité de 90 %.",
    );
    expect(result).toHaveTextContent("MTBF de la loi : 752 h · MTBF observé : 964 h");
    expect(within(result).getByRole("figure", { name: "Papier de Weibull" })).toHaveAttribute(
      "data-points",
      "6",
    );
    expect(within(result).getByRole("figure", { name: "Fiabilité R(t)" })).toBeInTheDocument();
  });

  it("warns when there are few failures", async () => {
    const { user } = renderWithRouter(URL);
    await screen.findByText("PR-250");
    await user.click(screen.getByRole("button", { name: "Calculer" }));
    const result = await screen.findByRole("region", { name: "Résultat" });
    expect(result).toHaveTextContent("Peu de données : 6 temps entre défaillances");
  });

  it("shows the 400 message with the count", async () => {
    answer = () =>
      HttpResponse.json(
        {
          type: "business_rule",
          code: "weibull_too_few_failures",
          detail: "Il faut au moins 3 temps entre défaillances ; 1 trouvé(s) sur la période.",
          errors: { complete: ["1"] },
        },
        { status: 400 },
      );
    const { user } = renderWithRouter(URL);
    await screen.findByText("PR-250");
    await user.click(screen.getByRole("button", { name: "Calculer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Il faut au moins 3 temps entre défaillances ; 1 trouvé(s) sur la période.",
    );
  });

  it("reopens a previous analysis", async () => {
    history = [analysisFixture(), robotsFixture()];
    const { user } = renderWithRouter("/reliability/weibull");
    const previous = await screen.findByRole("table", { name: "Analyses précédentes" });
    const result = await screen.findByRole("region", { name: "Résultat" });
    expect(result).toHaveTextContent("PR-250 · Presse 250 t");
    await user.click(within(previous).getByRole("button", { name: /Robot de soudure/ }));
    expect(result).toHaveTextContent("Robot de soudure · SFX");
    expect(result).toHaveTextContent("Jeunesse (β < 0,9)");
    expect(result).toHaveTextContent("Pas d'intervalle recommandé");
  });

  it("opens the machine's own analysis when coming from its card", async () => {
    history = [robotsFixture(), analysisFixture()]; // la plus récente : les robots
    renderWithRouter(URL);
    const result = await screen.findByRole("region", { name: "Résultat" });
    expect(result).toHaveTextContent("PR-250 · Presse 250 t");
  });
});
