import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import "@/lib/i18n";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { server } from "@/test/server";
import { PRESS, predictionsFixture } from "./fixtures";
import { PredictiveSection } from "./PredictiveSection";

const SITE = "0193a1b2-0000-7000-8000-0000000000a1";
const READ = ["monitoring.view_measurementpoint"];

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <PredictiveSection assetId={PRESS} siteId={SITE} />
    </QueryClientProvider>,
  );
}

function me(perms: string[]) {
  return { ...meFixture, is_superuser: false, permissions: { [SITE]: perms } };
}

describe("section « Prédictif » de l'onglet Santé (lot 29.1)", () => {
  let body: ReturnType<typeof predictionsFixture>;
  let refreshed = 0;

  beforeEach(() => {
    tokenStore.set("token");
    body = predictionsFixture();
    refreshed = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(me(READ))),
      http.get("*/api/v1/assets/:id/predictions/", () => HttpResponse.json(body)),
      http.post("*/api/v1/assets/:id/predictions/refresh/", () => {
        refreshed += 1;
        return HttpResponse.json(body);
      }),
    );
  });

  it("summarises anomalies and the shortest residual life", async () => {
    show();
    const section = await screen.findByRole("region", { name: "Prédictif" });
    expect(
      await within(section).findByText("1 point en anomalie · seuil d'alarme dans ≈ 18 j (TEMP-1)"),
    ).toBeInTheDocument();
  });

  it("lists each point with its states", async () => {
    show();
    const table = await screen.findByRole("table", { name: "Points de mesure" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(4);
    expect(rows[0]).toHaveTextContent("VIB-1");
    expect(rows[0]).toHaveTextContent("Anomalie depuis le 10/11");
    expect(rows[0]).toHaveTextContent("≈ 312 j (202 j – au-delà d'un an)");
    expect(rows[1]).toHaveTextContent("Normal");
    expect(rows[1]).toHaveTextContent("≈ 18 j (12 – 27 j)");
    expect(rows[2]).toHaveTextContent("Données insuffisantes");
    expect(rows[2]).toHaveTextContent("Seuil d'alarme atteint");
    expect(rows[3]).toHaveTextContent("Pas encore calculé");
    expect(rows[3]).toHaveTextContent("Pas de seuil d'alarme");
  });

  it("draws the chosen point with anomalous days and the projection", async () => {
    show();
    const first = await screen.findByRole("figure", { name: /VIB-1/ });
    expect(first).toHaveAttribute("data-anomalies", "12");
    expect(first).toHaveAttribute("data-projection", "3");
    expect(first).toHaveTextContent("12 jours anormaux sur 60");
    await userEvent.click(screen.getByRole("button", { name: /TEMP-1/ }));
    const second = await screen.findByRole("figure", { name: /TEMP-1/ });
    expect(second).toHaveAttribute("data-anomalies", "0");
    expect(screen.getByRole("button", { name: /TEMP-1/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("offers Recalculer only with the right", async () => {
    show();
    await screen.findByRole("table", { name: "Points de mesure" });
    expect(screen.queryByRole("button", { name: "Recalculer" })).not.toBeInTheDocument();
    cleanup();

    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json(me([...READ, "monitoring.change_measurementpoint"])),
      ),
    );
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Recalculer" }));
    await screen.findByRole("table", { name: "Points de mesure" });
    expect(refreshed).toBe(1);
  });

  it("says when nothing has been computed yet", async () => {
    body = predictionsFixture({
      computed_at: null,
      summary: { points: 0, anomalous_points: 0, shortest_rul: null },
      points: [],
    });
    show();
    const section = await screen.findByRole("region", { name: "Prédictif" });
    expect(
      await within(section).findByText("Aucun point de mesure sur cette machine."),
    ).toBeInTheDocument();
  });
});
