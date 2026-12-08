import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import "@/lib/i18n";
import { tokenStore } from "@/lib/auth/token-store";
import { machine, MACHINE_ID, pressFamily } from "@/features/assets/fixtures";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { predictionsFixture } from "@/features/predictive/fixtures";
import { healthFixture, PRESS } from "./fixtures";
import { HealthTab } from "./HealthTab";

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const root = createRootRoute({ component: () => <>{node}</> });
  const router = createRouter({
    routeTree: root.addChildren([
      createRoute({ getParentRoute: () => root, path: "/", component: () => null }),
    ]),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

function component(name: string) {
  return screen.getByRole("region", { name: new RegExp(`^${name}`) });
}

describe("onglet Santé de la fiche machine (lot 28.2)", () => {
  let health: ReturnType<typeof healthFixture>;

  beforeEach(() => {
    tokenStore.set("token");
    health = healthFixture();
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/:id/health/", () => HttpResponse.json(health)),
      http.get("*/api/v1/assets/:id/predictions/", () => HttpResponse.json(predictionsFixture())),
      http.get("*/api/v1/reliability/weibull/", () => HttpResponse.json(page([]))),
    );
  });

  it("affiche le score coloré, sa bande et les quatre composantes expliquées", async () => {
    wrap(<HealthTab assetId={PRESS} />);
    const score = await screen.findByTestId("health-score");
    expect(score).toHaveTextContent("42");
    expect(score).toHaveAttribute("data-band", "WATCH");
    expect(screen.getAllByText("À surveiller").length).toBeGreaterThan(0);
    // Le plafond « alerte » (69) ne joue pas sur un score de 42 : il n'est pas annoncé.
    expect(screen.queryByText(/Score plafonné/)).not.toBeInTheDocument();

    const measures = component("Mesures");
    expect(measures).toHaveTextContent("50 / 100");
    expect(measures).toHaveTextContent("Poids 30 %");
    expect(measures).toHaveTextContent("Point le plus mauvais en alerte : VIB-1.");
    expect(measures).toHaveTextContent(
      "Non relevés depuis plus de 30 jours, non comptés : TEMP-9.",
    );

    const failures = component("Pannes");
    expect(failures).toHaveTextContent("70 / 100");
    expect(failures).toHaveTextContent("2 pannes sur les 12 derniers mois (−15 par panne).");

    const backlog = component("Backlog");
    expect(backlog).toHaveTextContent("Correctifs ouverts : 1 (−20 chacun).");
    expect(backlog).toHaveTextContent("Autres OT en retard : 1 (−10 chacun).");

    const wear = component("Usure");
    expect(wear).toHaveTextContent("64 / 100");
    expect(wear).toHaveTextContent("Âge : 40 % de la durée de vie de conception (20 ans).");
    expect(wear).toHaveTextContent(
      "Usure moyenne des 3 composants suivis : 32 % ; le plus usé : PR-400-VER Vérin principal (81 %).",
    );

    const trend = screen.getByRole("region", { name: "Tendance sur 6 mois" });
    expect(trend).toHaveTextContent("Il y a 30 jours : 61");
  });

  it("explique la composante « mesures » absente et les poids recalculés", async () => {
    health = healthFixture({
      score: 70,
      band: "GOOD",
      weights: { failures: 30, backlog: 20, wear: 20 },
      components: {
        ...healthFixture().components,
        measurements: {
          present: false,
          score: null,
          alarm: [],
          warning: [],
          normal: 0,
          stale: ["VIB-1"],
        },
        wear: {
          present: true,
          score: 68,
          age_pct: null,
          components_pct: 32,
          tracked_components: 3,
          most_worn: null,
        },
        caps: [],
      },
      history: [],
    });
    wrap(<HealthTab assetId={PRESS} />);
    expect(await screen.findByTestId("health-score")).toHaveAttribute("data-band", "GOOD");
    expect(screen.queryByText(/Score plafonné/)).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Poids recalculés : la composante « Mesures » ne compte pas, faute de relevé récent.",
      ),
    ).toBeInTheDocument();

    const measures = component("Mesures");
    expect(measures).toHaveTextContent("Non comptée");
    expect(measures).toHaveTextContent(
      "Aucun point relevé depuis 30 jours : la composante ne compte pas.",
    );
    expect(component("Pannes")).toHaveTextContent("Poids 43 %");
    expect(component("Usure")).toHaveTextContent(
      "Âge inconnu (ni date de mise en service ni année de fabrication).",
    );
    expect(screen.getByRole("region", { name: "Tendance sur 6 mois" })).toHaveTextContent(
      "Pas encore d'historique.",
    );
  });

  it("explique les plafonds « alarme » et « machine en panne »", async () => {
    health = healthFixture({
      score: 39,
      band: "CRITICAL",
      components: { ...healthFixture().components, caps: ["ALARM", "BROKEN_DOWN"] },
    });
    wrap(<HealthTab assetId={PRESS} />);
    expect(await screen.findByTestId("health-score")).toHaveAttribute("data-band", "CRITICAL");
    expect(
      screen.getByText("Score plafonné à 39 : un point de mesure est en alarme."),
    ).toBeInTheDocument();
    expect(screen.getByText("Score plafonné à 39 : la machine est en panne.")).toBeInTheDocument();
  });

  it("annonce le plafond « alerte » quand il abaisse le score à 69", async () => {
    health = healthFixture({
      score: 69,
      band: "WATCH",
      components: { ...healthFixture().components, caps: ["WARNING"] },
    });
    wrap(<HealthTab assetId={PRESS} />);
    expect(
      await screen.findByText("Score plafonné à 69 : un point de mesure est en alerte."),
    ).toBeInTheDocument();
  });
});

describe("fiche machine : onglet Santé (lot 28.2)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/health/", () => HttpResponse.json(healthFixture())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      // Lot 29 : prédictif et Weibull dans l'onglet ; résumé de la fiche (alertes, plan).
      http.get("*/api/v1/assets/:id/predictions/", () => HttpResponse.json(predictionsFixture())),
      http.get("*/api/v1/reliability/weibull/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/measurement-alerts/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/plan-summary/", () => new HttpResponse(null, { status: 404 })),
    );
  });

  it("ouvre l'onglet Santé depuis le lien ?tab=health, à côté de Surveillance", async () => {
    renderWithRouter(`/assets/${MACHINE_ID}?tab=health`);
    const tab = await screen.findByRole("tab", { name: "Santé" });
    expect(tab).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByTestId("health-score")).toHaveTextContent("42");
    // Surveillance est un onglet à part entière, pas un bouton dans « Paramètres et recettes ».
    const tabs = screen.getByRole("tablist");
    expect(within(tabs).getByRole("tab", { name: "Paramètres et recettes" })).not.toContainElement(
      within(tabs).getByRole("tab", { name: "Surveillance" }),
    );
  });
});
