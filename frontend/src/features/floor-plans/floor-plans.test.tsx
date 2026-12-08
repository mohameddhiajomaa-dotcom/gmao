import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { PlanMapProps } from "./PlanMap";

// Leaflet n'a pas de rendu dans jsdom : un double expose les machines et les clics sur le plan.
vi.mock("./PlanMap", () => ({
  PlanMap: (props: PlanMapProps) => (
    <div data-testid="plan-map" data-focus={props.focusId ?? ""}>
      <ul aria-label="machines du plan">
        {props.machines.map((machine) => (
          <li key={machine.id}>
            <button type="button" onClick={() => props.onMachineClick?.(machine.id)}>
              {`${machine.code} ${machine.status} ${machine.openOrders}`}
            </button>
          </li>
        ))}
      </ul>
      <span>{`zones ${props.zones.length} points ${props.points.length}`}</span>
      <ul aria-label="chaleur des zones">
        {props.zones
          .filter((zone) => zone.heat !== undefined)
          .map((zone) => (
            <li key={zone.id}>{`${zone.name} ${zone.heat} ${zone.heatLabel}`}</li>
          ))}
      </ul>
      <button type="button" onClick={() => props.onMapClick?.({ x: 10, y: 5 })}>
        clic A
      </button>
      <button type="button" onClick={() => props.onMapClick?.({ x: 30, y: 5 })}>
        clic B
      </button>
      <button type="button" onClick={() => props.onMapClick?.({ x: 30, y: 20 })}>
        clic C
      </button>
    </div>
  ),
}));

const PLAN_ID = "0193a1b2-0000-7000-8000-000000000901";
const PR400 = "0193a1b2-0000-7000-8000-000000000902";
const PR250 = "0193a1b2-0000-7000-8000-000000000903";
const PR160 = "0193a1b2-0000-7000-8000-000000000904";
const FAMILY = "0193a1b2-0000-7000-8000-000000000905";

const plan = {
  id: PLAN_ID,
  site: SITE_SFX,
  location: "0193a1b2-0000-7000-8000-000000000906",
  location_code: "A-N0",
  location_name: "Rez-de-chaussée",
  location_type: "FLOOR",
  name: "Bâtiment A — Rez-de-chaussée",
  version: 1,
  status: "READY",
  status_message: "",
  width_px: 1600,
  height_px: 1000,
  meters_per_pixel: "0.050000",
  width_m: "80.000",
  height_m: "50.000",
  is_calibrated: true,
  calibration: {},
  image_mime_type: "image/png",
  updated_at: "2026-11-20T09:00:00Z",
};

const placed = (id: string, code: string, status: string, x: string) => ({
  id,
  position_id: `${id}-p`,
  code,
  name: `Presse ${code}`,
  status,
  criticality: code === "PR-400" ? "A" : "B",
  family: FAMILY,
  family_name: "Presse",
  x_m: x,
  y_m: "10.000",
  rotation_deg: 0,
  width_m: null,
  depth_m: null,
});

const layers = {
  machines: [
    placed(PR400, "PR-400", "BROKEN_DOWN", "12.000"),
    placed(PR250, "PR-250", "IN_SERVICE", "20.000"),
  ],
  unplaced: [
    {
      id: PR160,
      code: "PM-160",
      name: "Presse 160 t",
      status: "IN_SERVICE",
      family_name: "Presse",
      location_code: "A-E2",
    },
  ],
  zones: [
    {
      id: "z1",
      floor_plan: PLAN_ID,
      location: null,
      name: "Atelier emboutissage",
      zone_type: "WORKSHOP",
      atex_zone: "",
      polygon: [
        [4, 4],
        [56, 4],
        [56, 44],
      ],
      color: "#2563eb",
    },
  ],
  safety_points: [
    {
      id: "s1",
      code: "Q1-A12",
      label: "Sectionneur Q1 armoire A12",
      point_type: "ELECTRICAL_ISOLATOR",
      energy_type: "ELECTRICAL",
      x_m: "10.000",
      y_m: "23.000",
      machines: [{ id: PR400, code: "PR-400", name: "Presse 400 t" }],
    },
  ],
  warehouses: [],
  site_warehouses: [{ id: "w1", code: "MAG-SFX", name: "Magasin central", x_m: null, y_m: null }],
};

const live = {
  refreshed_at: "2026-11-20T09:00:00Z",
  machines: [
    {
      id: PR400,
      status: "BROKEN_DOWN",
      family: FAMILY,
      criticality: "A",
      open_work_orders: 2,
      overdue_work_orders: 1,
      health: { score: 42, band: "WATCH" },
    },
    {
      id: PR250,
      status: "IN_SERVICE",
      family: FAMILY,
      criticality: "B",
      open_work_orders: 0,
      overdue_work_orders: 0,
      health: null,
    },
  ],
};

const summary = {
  id: PR400,
  code: "PR-400",
  name: "Presse 400 t",
  status: "BROKEN_DOWN",
  criticality: "A",
  family_name: "Presse",
  open_count: 2,
  open_work_orders: [
    {
      id: "wo1",
      code: "OT-2026-0142",
      title: "Fuite vérin",
      priority: 2,
      status_label: "En cours",
      status_color: "#f59e0b",
      overdue: true,
    },
  ],
  next_pm: { id: "pm1", code: "PM-01", name: "Graissage", due_date: "2026-12-12" },
  isolation_points: [
    {
      sequence: 1,
      energy_type: "ELECTRICAL",
      isolation_point: "Sectionneur Q1 armoire A12",
      instruction: "",
      safety_point: "s1",
      safety_point_code: "Q1-A12",
      floor_plan: PLAN_ID,
    },
  ],
  position: null,
};

describe("plan d'usine (lot 19.1)", () => {
  let requests: { method: string; url: string; body: unknown }[];

  beforeEach(() => {
    tokenStore.set("token");
    requests = [];
    globalThis.URL.createObjectURL ??= () => "blob:plan";
    globalThis.URL.revokeObjectURL ??= () => {};
    const record = async ({ request }: { request: Request }) => {
      requests.push({
        method: request.method,
        url: new URL(request.url).pathname,
        body: await request.json().catch(() => null),
      });
    };
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/floor-plans/", () => HttpResponse.json(page([plan]))),
      http.get("*/api/v1/floor-plans/:id/", () => HttpResponse.json(plan)),
      http.get("*/api/v1/floor-plans/:id/layers/", () => HttpResponse.json(layers)),
      http.get("*/api/v1/floor-plans/:id/live/", () => HttpResponse.json(live)),
      http.get("*/api/v1/floor-plans/:id/image/", () =>
        HttpResponse.arrayBuffer(new ArrayBuffer(8), { headers: { "Content-Type": "image/png" } }),
      ),
      http.get("*/api/v1/assets/:id/plan-summary/", () => HttpResponse.json(summary)),
      http.get("*/api/v1/locations/", () => HttpResponse.json(page([]))),
      http.put("*/api/v1/assets/:id/position/", async (info) => {
        await record(info);
        return HttpResponse.json({ id: "pos", x_m: "10.000" });
      }),
      http.post("*/api/v1/floor-plans/:id/calibrate/", async (info) => {
        await record(info);
        return HttpResponse.json(plan);
      }),
      http.post("*/api/v1/plan-zones/", async (info) => {
        await record(info);
        return HttpResponse.json({ ...layers.zones[0], id: "z2" }, { status: 201 });
      }),
      http.put("*/api/v1/warehouses/:id/position/", async (info) => {
        await record(info);
        return HttpResponse.json({ id: "w1", code: "MAG-SFX", name: "M", x_m: "10", y_m: "5" });
      }),
    );
  });

  it("montre les machines en direct et la fiche résumée au clic", async () => {
    const { user } = renderWithRouter("/floor-plans");
    const machines = await screen.findByRole("list", { name: "machines du plan" });
    expect(await within(machines).findByText("PR-400 BROKEN_DOWN 2")).toBeInTheDocument();
    expect(screen.getByText("zones 1 points 1")).toBeInTheDocument();
    await user.click(within(machines).getByText("PR-400 BROKEN_DOWN 2"));
    const panel = await screen.findByRole("complementary", { name: "Fiche résumée" });
    expect(await within(panel).findByText("OT-2026-0142")).toBeInTheDocument();
    expect(within(panel).getByText("2 OT ouverts")).toBeInTheDocument();
    expect(within(panel).getByText("(Q1-A12)")).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "Ouvrir la fiche" })).toHaveAttribute(
      "href",
      `/assets/${PR400}`,
    );
    // Santé de la machine (lot 28.2), colorée par sa bande, menant à l'onglet Santé.
    const health = within(panel).getByTestId("plan-health");
    expect(health).toHaveTextContent("Santé : 42");
    expect(health.querySelector("[data-band]")).toHaveAttribute("data-band", "WATCH");
    expect(within(health).getByRole("link")).toHaveAttribute("href", `/assets/${PR400}?tab=health`);
  });

  it("affiche « Santé : — » sans score lisible (lot 28.2)", async () => {
    const { user } = renderWithRouter("/floor-plans");
    const machines = await screen.findByRole("list", { name: "machines du plan" });
    await user.click(await within(machines).findByText("PR-250 IN_SERVICE 0"));
    const panel = await screen.findByRole("complementary", { name: "Fiche résumée" });
    await within(panel).findByText("OT-2026-0142");
    expect(within(panel).getByTestId("plan-health")).toHaveTextContent("Santé : —");
    expect(within(within(panel).getByTestId("plan-health")).queryByRole("link")).toBeNull();
  });

  it("filtre les machines et trouve « Où est la machine ? »", async () => {
    const { user } = renderWithRouter("/floor-plans");
    const machines = await screen.findByRole("list", { name: "machines du plan" });
    await within(machines).findByText("PR-250 IN_SERVICE 0");
    await user.selectOptions(screen.getByLabelText("Filtrer par statut"), "BROKEN_DOWN");
    expect(within(machines).queryByText("PR-250 IN_SERVICE 0")).not.toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "OT en retard" }));
    expect(within(machines).getByText("PR-400 BROKEN_DOWN 2")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Où est la machine ?"), "pr-250");
    await user.click(screen.getByRole("button", { name: "Trouver" }));
    // La recherche lève les filtres, centre le plan et ouvre la fiche.
    expect(await within(machines).findByText("PR-250 IN_SERVICE 0")).toBeInTheDocument();
    expect(screen.getByTestId("plan-map")).toHaveAttribute("data-focus", PR250);
  });

  it("colore les zones selon les pannes (carte de chaleur, lot 25.3)", async () => {
    const metrics: string[] = [];
    server.use(
      http.get("*/api/v1/floor-plans/:id/heatmap/", ({ request }) => {
        metrics.push(new URL(request.url).searchParams.get("metric") ?? "");
        return HttpResponse.json({
          metric: "failures",
          from: "2025-12-01",
          to: "2026-11-22",
          labor_included: false,
          zones: [
            {
              zone: "z1",
              name: "Atelier emboutissage",
              machines: 2,
              value: "4.000",
              intensity: "1.000",
            },
          ],
        });
      }),
    );
    const { user } = renderWithRouter("/floor-plans");
    await screen.findByRole("list", { name: "machines du plan" });
    await user.selectOptions(screen.getByLabelText("Carte de chaleur"), "failures");
    const heat = await screen.findByRole("list", { name: "chaleur des zones" });
    expect(await within(heat).findByText("Atelier emboutissage 1 4 pannes")).toBeInTheDocument();
    expect(metrics).toEqual(["failures"]);
  });

  it("ouvre la fiche de la machine passée dans l'adresse", async () => {
    renderWithRouter(`/floor-plans?asset=${PR400}`);
    const panel = await screen.findByRole("complementary", { name: "Fiche résumée" });
    expect(await within(panel).findByText("Presse 400 t")).toBeInTheDocument();
    expect(screen.getByTestId("plan-map")).toHaveAttribute("data-focus", PR400);
  });

  it("place une machine non placée au clic sur le plan", async () => {
    const { user } = renderWithRouter("/floor-plans");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    const panel = screen.getByRole("region", { name: "Modification du plan" });
    await user.click(within(panel).getByRole("button", { name: "Placer PM-160" }));
    expect(screen.getByText("Cliquez sur le plan à l'endroit de PM-160.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "clic A" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0]).toEqual({
      method: "PUT",
      url: `/api/v1/assets/${PR160}/position/`,
      body: { floor_plan: PLAN_ID, x_m: "10.000", y_m: "5.000", rotation_deg: 0, reason: "" },
    });
  });

  it("calibre le plan avec deux clics et la distance réelle", async () => {
    const { user } = renderWithRouter("/floor-plans");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.click(screen.getByRole("button", { name: "Calibrer" }));
    await user.click(screen.getByRole("button", { name: "clic A" }));
    await user.click(screen.getByRole("button", { name: "clic B" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(
      within(dialog).getByLabelText("Distance réelle entre les deux points (m)"),
      "20",
    );
    await user.click(within(dialog).getByRole("button", { name: "Calibrer" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    // Clics en mètres (0,05 m/px) → pixels de l'image.
    expect(requests[0].body).toEqual({ p1: [200, 100], p2: [600, 100], distance_m: "20.000" });
  });

  it("dessine une zone point par point", async () => {
    const { user } = renderWithRouter("/floor-plans");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.click(screen.getByRole("button", { name: "Dessiner une zone" }));
    const finish = screen.getByRole("button", { name: "Terminer la zone" });
    expect(finish).toBeDisabled();
    for (const name of ["clic A", "clic B", "clic C"]) {
      await user.click(screen.getByRole("button", { name }));
    }
    await user.click(finish);
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nom"), "Zone presses");
    await user.selectOptions(within(dialog).getByLabelText("Type"), "DANGER");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0].body).toMatchObject({
      floor_plan: PLAN_ID,
      name: "Zone presses",
      zone_type: "DANGER",
      atex_zone: "",
      polygon: [
        [10, 5],
        [30, 5],
        [30, 20],
      ],
    });
  });

  it("place un magasin", async () => {
    const { user } = renderWithRouter("/floor-plans");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    const panel = screen.getByRole("region", { name: "Modification du plan" });
    const row = within(panel).getByText("MAG-SFX").closest("li") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Placer" }));
    await user.click(screen.getByRole("button", { name: "clic B" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0]).toMatchObject({
      url: "/api/v1/warehouses/w1/position/",
      body: { floor_plan: PLAN_ID, x_m: "30.000", y_m: "5.000" },
    });
  });

  it("un technicien consulte sans pouvoir modifier", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/floor-plans");
    await screen.findByRole("list", { name: "machines du plan" });
    expect(screen.queryByRole("button", { name: "Modifier" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouveau plan" })).not.toBeInTheDocument();
  });
});
