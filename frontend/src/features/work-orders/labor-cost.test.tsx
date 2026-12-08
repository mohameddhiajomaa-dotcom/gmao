import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { workOrder, WO_ID } from "./fixtures";

const TECH = "0193a1b2-0000-7000-8000-000000000f42";
const OTHER = "0193a1b2-0000-7000-8000-000000000f44";

function entry(id: string, employee: string, name: string, hours: string, extra: object) {
  return {
    id,
    employee,
    employee_name: name,
    started_at: "2026-11-09T08:00:00Z",
    ended_at: "2026-11-09T10:00:00Z",
    hours,
    origin: "MANUAL",
    comment: "",
    is_running: false,
    ...extra,
  };
}

function serve(visible: boolean) {
  const entries = visible
    ? [
        entry("e1", TECH, "Amine Mansour", "2.00", {
          hourly_rate: "26.800",
          cost: "53.600",
          rate_basis: "INDIVIDUAL",
        }),
        entry("e2", OTHER, "Bilel Haddad", "1.50", {
          hourly_rate: "18.500",
          cost: "27.750",
          rate_basis: "STANDARD",
        }),
      ]
    : [
        entry("e1", TECH, "Amine Mansour", "2.00", {
          hourly_rate: null,
          cost: null,
          rate_basis: "INDIVIDUAL",
        }),
      ];
  const hidden = { labor: null, total: null };
  server.use(
    http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
    http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
    http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
    http.get("*/api/v1/work-orders/:id/time-entries/", () => HttpResponse.json(entries)),
    http.get("*/api/v1/work-orders/:id/costs/", () =>
      HttpResponse.json({
        planned: { labor: "40.000", parts: "24.800", services: "0.000", total: "64.800" },
        actual: {
          labor: "81.350",
          parts: "24.800",
          services: "10.000",
          total: "116.150",
          ...(visible ? {} : hidden),
        },
        production_loss: null,
        downtime_hours: null,
        downtime_cost_per_hour: null,
        incomplete: [],
        labor_cost_visible: visible,
        ...(visible
          ? {}
          : { planned: { labor: null, parts: "24.800", services: "0.000", total: null } }),
      }),
    ),
    http.get("*/api/v1/work-orders/:id/", () =>
      HttpResponse.json(
        workOrder({
          base_state: "IN_PROGRESS",
          actual_start: "2026-11-09T07:00:00Z",
          actual_hours: "3.50",
          planned_hours: "2.00",
          labor_cost_visible: visible,
        }),
      ),
    ),
    http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/work-orders/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
    http.get("*/api/v1/employees/", () =>
      HttpResponse.json(page([{ id: TECH, full_name: "Amine Mansour", site: SITE_SFX }])),
    ),
  );
}

async function openCosts() {
  const view = renderWithRouter(`/work-orders/${WO_ID}`);
  await view.user.click(await screen.findByRole("tab", { name: "Coûts" }));
  return screen.findByRole("table", { name: "Coûts de l'OT" });
}

describe("coût réel de la main-d'œuvre (E56)", () => {
  beforeEach(() => tokenStore.set("token"));

  it("détaille la main-d'œuvre par personne pour un lecteur autorisé", async () => {
    serve(true);
    const table = await openCosts();
    expect(within(table).getByRole("row", { name: /^Total/ })).toHaveTextContent("116,150");
    const people = await screen.findByRole("table", { name: "Main-d'œuvre par personne" });
    expect(within(people).getByRole("row", { name: /Amine Mansour/ })).toHaveTextContent("53,600");
    const bilel = within(people).getByRole("row", { name: /Bilel Haddad/ });
    expect(bilel).toHaveTextContent("27,750");
    expect(bilel).toHaveTextContent("coût standard");
  });

  it("montre les heures sans les montants à un lecteur non autorisé", async () => {
    serve(false);
    const table = await openCosts();
    const labor = within(table).getByRole("row", { name: /Main d'œuvre/ });
    expect(labor).toHaveTextContent("3,5 h");
    expect(labor).not.toHaveTextContent("81,350");
    expect(within(table).getByRole("row", { name: /Total hors main-d'œuvre/ })).toHaveTextContent(
      "34,800",
    );
    expect(screen.getByText(/Montants de main-d'œuvre réservés/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Main-d'œuvre par personne" })).toBeNull();
  });

  it("masque la colonne des coûts des pointages sans autorisation", async () => {
    serve(false);
    const view = renderWithRouter(`/work-orders/${WO_ID}`);
    await view.user.click(await screen.findByRole("tab", { name: /Temps/ }));
    await screen.findByRole("cell", { name: "Amine Mansour" });
    expect(screen.queryByRole("columnheader", { name: "Coût (TND)" })).toBeNull();
    expect(screen.queryByText("coût non défini")).toBeNull();
  });
});
