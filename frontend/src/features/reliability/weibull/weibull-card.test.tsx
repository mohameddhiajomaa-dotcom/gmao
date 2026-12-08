import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import "@/lib/i18n";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { server } from "@/test/server";
import { analysisFixture, PRESS_250 } from "./fixtures";
import { WeibullCard } from "./WeibullCard";

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const root = createRootRoute({ component: () => <>{node}</> });
  const router = createRouter({
    routeTree: root.addChildren([
      createRoute({ getParentRoute: () => root, path: "/", component: () => null }),
      createRoute({ getParentRoute: () => root, path: "/reliability/weibull" }),
    ]),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("carte « Fiabilité (Weibull) » de l'onglet Santé (lot 29.2)", () => {
  let calls = 0;

  beforeEach(() => {
    tokenStore.set("token");
    calls = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/reliability/weibull/", () => {
        calls += 1;
        return HttpResponse.json(page([analysisFixture()]));
      }),
    );
  });

  it("prefills from the machine card", async () => {
    wrap(<WeibullCard assetId={PRESS_250} siteId={SITE_SFX} />);
    expect(await screen.findByText("PR-250 · Presse 250 t")).toBeInTheDocument();
    expect(
      screen.getByText("Intervalle recommandé : 162 h de fonctionnement (≈ 13 jours)"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Analyser" })).toHaveAttribute(
      "href",
      `/reliability/weibull?asset=${PRESS_250}`,
    );
  });

  it("hides the card without the right", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...meFixture,
          permissions: { [SITE_SFX]: ["monitoring.view_measurementpoint"] },
        }),
      ),
    );
    wrap(
      <>
        <p>onglet</p>
        <WeibullCard assetId={PRESS_250} siteId={SITE_SFX} />
      </>,
    );
    await screen.findByText("onglet");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByRole("region", { name: "Fiabilité (Weibull)" })).not.toBeInTheDocument();
    expect(calls).toBe(0);
  });
});
