import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import "@/lib/i18n";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { server } from "@/test/server";
import { MACHINE, MM_S, POINT, pointFixture, seriesFixture, VIB } from "./fixtures";
import { MonitoringTab } from "./MonitoringTab";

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
  return userEvent.setup();
}

describe("onglet Surveillance de la fiche machine (lot 27.1)", () => {
  let readings: unknown[];
  let created: Record<string, unknown>[];

  beforeEach(() => {
    tokenStore.set("token");
    readings = [];
    created = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/measurement-points/", () => HttpResponse.json(page([pointFixture()]))),
      http.get("*/api/v1/measurement-points/:id/series/", () => HttpResponse.json(seriesFixture)),
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(
          page([
            {
              id: VIB,
              domain: "measure_type",
              code: "VIB",
              label_fr: "Vibration",
              label_en: "Vibration",
              rank: 1,
              is_active: true,
            },
          ]),
        ),
      ),
      http.get("*/api/v1/units/", () =>
        HttpResponse.json(page([{ id: MM_S, code: "mm/s", label: "Millimètre par seconde" }])),
      ),
      http.post("*/api/v1/measurement-points/:id/measurements/", async ({ request }) => {
        readings.push(await request.json());
        return HttpResponse.json(
          {
            id: 1,
            value: "3.4000",
            measured_at: "2026-11-22T08:00:00Z",
            source: "MANUAL",
            status: "NORMAL",
            recorded_by_name: "Nadia",
          },
          { status: 201 },
        );
      }),
      http.post("*/api/v1/measurement-points/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        created.push(body);
        return HttpResponse.json(pointFixture({ id: "new", ...body }), { status: 201 });
      }),
    );
  });

  it("points avec dernière valeur et état, seuils de la courbe et saisie d'un relevé", async () => {
    const user = wrap(<MonitoringTab assetId={MACHINE} siteId={SITE_SFX} />);
    const row = await screen.findByRole("row", { name: /VIB-1/ });
    expect(within(row).getByText("8,2 mm/s")).toBeInTheDocument();
    expect(within(row).getByText("Alarme")).toBeInTheDocument();
    expect(
      await screen.findByText("Alerte au-dessus de 4,5 · alarme au-dessus de 7,1 mm/s"),
    ).toBeInTheDocument();
    await user.type(screen.getByLabelText("Valeur du relevé"), "3,4");
    await user.click(screen.getByRole("button", { name: "Enregistrer le relevé" }));
    await waitFor(() => expect(readings).toEqual([{ value: "3.4" }]));
  });

  it("nouveau point : des seuils mal ordonnés sont refusés avant l'envoi", async () => {
    const user = wrap(<MonitoringTab assetId={MACHINE} siteId={SITE_SFX} />);
    await user.click(await screen.findByRole("button", { name: "Nouveau point" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "temp-1");
    await user.type(within(dialog).getByLabelText("Nom"), "Température huile");
    await user.selectOptions(within(dialog).getByLabelText("Type de mesure"), VIB);
    await user.type(within(dialog).getByLabelText("Seuil d'alerte haut"), "8");
    await user.type(within(dialog).getByLabelText("Seuil d'alarme haut"), "7");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(
      await within(dialog).findByText("Doit être supérieur ou égal au seuil d'alerte haut."),
    ).toBeInTheDocument();
    expect(created).toEqual([]);
    await user.clear(within(dialog).getByLabelText("Seuil d'alarme haut"));
    await user.type(within(dialog).getByLabelText("Seuil d'alarme haut"), "9");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      asset: MACHINE,
      code: "temp-1",
      name: "Température huile",
      measure_type: VIB,
      warning_high: "8",
      alarm_high: "9",
      alarm_action: "ALERT",
    });
  });

  it("le technicien saisit un relevé mais ne crée pas de point", async () => {
    const technician = {
      ...technicianFixture,
      permissions: {
        [SITE_SFX]: [
          ...technicianFixture.permissions[SITE_SFX],
          "monitoring.view_measurementpoint",
          "monitoring.add_measurement",
        ],
      },
    };
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technician)));
    wrap(<MonitoringTab assetId={MACHINE} siteId={SITE_SFX} />);
    await screen.findByRole("row", { name: /VIB-1/ });
    expect(screen.queryByRole("button", { name: "Nouveau point" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enregistrer le relevé" })).toBeInTheDocument();
    expect(POINT).toBeTruthy();
  });
});
