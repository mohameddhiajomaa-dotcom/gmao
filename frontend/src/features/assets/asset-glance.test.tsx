import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { healthFixture } from "@/features/health/fixtures";
import { predictionsFixture } from "@/features/predictive/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { machine, MACHINE_ID, pressFamily } from "./fixtures";

const PLAN = "0193a1b2-0000-7000-8000-00000000f291";

const summary = {
  id: MACHINE_ID,
  code: "PR-400",
  name: "Presse 400 t",
  status: "BROKEN_DOWN",
  criticality: "A",
  family_name: "Presse",
  open_count: 2,
  open_work_orders: [],
  next_pm: { id: "pm", code: "PM-1", name: "Graissage", due_date: "2026-12-02" },
  isolation_points: [],
  position: {
    id: "pos",
    floor_plan: PLAN,
    floor_plan_name: "RDC",
    floor_plan_location: "Bâtiment A",
    x_m: "2.000",
    y_m: "3.000",
    rotation_deg: 0,
    width_m: null,
    depth_m: null,
    valid_from: "2026-11-01T08:00:00Z",
    valid_to: null,
    moved_by: null,
    reason: "",
  },
};

describe("fiche machine : en un coup d'œil (refonte 1)", () => {
  let healthCalls: number;
  let alertCalls: number;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    healthCalls = 0;
    alertCalls = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/assets/:id/predictions/", () => HttpResponse.json(predictionsFixture())),
      http.get("*/api/v1/reliability/weibull/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/health/", () => {
        healthCalls += 1;
        return HttpResponse.json(
          healthFixture({
            score: 39,
            band: "CRITICAL",
            components: { ...healthFixture().components, caps: [] },
          }),
        );
      }),
      http.get("*/api/v1/assets/:id/plan-summary/", () => HttpResponse.json(summary)),
      http.get("*/api/v1/measurement-alerts/", () => {
        alertCalls += 1;
        return HttpResponse.json({ ...page([]), count: 1 });
      }),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/*", () => HttpResponse.json(page([]))),
    );
  });

  it("leads each tile to the right tab or module", async () => {
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    const glance = await screen.findByRole("region", { name: "En un coup d'œil" });
    const health = await within(glance).findByRole("button", { name: /^Santé/ });
    expect(health).toHaveTextContent("39");
    expect(await within(glance).findByRole("button", { name: /^OT ouverts/ })).toHaveTextContent(
      "2",
    );
    expect(
      await within(glance).findByRole("button", { name: /^Alertes de mesure/ }),
    ).toHaveTextContent("1");
    expect(within(glance).getByRole("button", { name: /^Prochain préventif/ })).toHaveTextContent(
      "02/12",
    );
    expect(within(glance).getByRole("link", { name: /Sur le plan/ })).toHaveAttribute(
      "href",
      `/floor-plans?plan=${PLAN}&asset=${MACHINE_ID}`,
    );
    await user.click(health);
    expect(screen.getByRole("tab", { name: "Santé" })).toHaveAttribute("aria-selected", "true");
    await user.click(within(glance).getByRole("button", { name: /^Alertes de mesure/ }));
    expect(screen.getByRole("tab", { name: "Surveillance" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("shows only the tiles the user may read", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter(`/assets/${MACHINE_ID}`);
    const glance = await screen.findByRole("region", { name: "En un coup d'œil" });
    expect(await within(glance).findByRole("link", { name: /Sur le plan/ })).toBeInTheDocument();
    expect(within(glance).queryByRole("button", { name: /^Santé/ })).toBeNull();
    expect(within(glance).queryByRole("button", { name: /^Alertes de mesure/ })).toBeNull();
    expect(healthCalls).toBe(0);
    expect(alertCalls).toBe(0);
  });
});
