import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const PERSON = "0193a1b2-0000-7000-8000-000000000e01";
const ORDER = "0193a1b2-0000-7000-8000-000000000e02";
const MACHINE = "0193a1b2-0000-7000-8000-000000000e03";

function row(kind: string, id: string, code: string, title: string) {
  return {
    id,
    kind,
    code,
    title,
    detail: "",
    state: "",
    state_label: "",
    color: "",
    date: null,
    overdue: false,
  };
}

const WIDGETS: Record<string, { title: string; body: Record<string, unknown> }> = {
  training_needs: {
    title: "Besoins de formation",
    body: { total: 2, items: [row("employee", PERSON, "M0012", "Ali Ben Salah")] },
  },
  assignments_to_reassign: {
    title: "Affectations à réaffecter",
    body: { total: 1, items: [row("work_order", ORDER, "OT-2026-00042", "Graissage")] },
  },
  parameter_alerts: {
    title: "Paramètres hors tolérance",
    body: { total: 1, items: [row("asset", MACHINE, "PR-400", "Température du moule")] },
  },
  week_load: {
    title: "Charge de la semaine",
    body: {
      total: 0,
      items: [],
      values: [
        { key: "load", label: "Heures planifiées", value: 120, unit: "h" },
        { key: "rate", label: "Taux de charge", value: 0.64, unit: "%" },
      ],
    },
  },
};

describe("widgets de la phase 2B (lot 19.2)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/dashboard/", () =>
        HttpResponse.json({
          widgets: Object.entries(WIDGETS).map(([code, { title }]) => ({
            code,
            title,
            visible: true,
            fields: ["site"],
          })),
        }),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/", ({ params }) => {
        const code = String(params.code);
        return HttpResponse.json({
          code,
          title: WIDGETS[code].title,
          items: [],
          values: [],
          ...WIDGETS[code].body,
        });
      }),
    );
  });

  it("ouvre la fiche de la personne, l'OT et la machine", async () => {
    renderWithRouter("/");
    const training = await screen.findByRole("region", { name: "Besoins de formation" });
    expect(await within(training).findByRole("link", { name: /M0012/ })).toHaveAttribute(
      "href",
      `/employees/${PERSON}`,
    );
    expect(within(training).getByRole("link", { name: "Voir tout (2)" })).toHaveAttribute(
      "href",
      "/skills",
    );
    const reassign = screen.getByRole("region", { name: "Affectations à réaffecter" });
    expect(await within(reassign).findByRole("link", { name: /OT-2026-00042/ })).toHaveAttribute(
      "href",
      `/work-orders/${ORDER}`,
    );
    const alerts = screen.getByRole("region", { name: "Paramètres hors tolérance" });
    expect(await within(alerts).findByRole("link", { name: /PR-400/ })).toHaveAttribute(
      "href",
      `/assets/${MACHINE}`,
    );
  });

  it("affiche la charge de la semaine en heures et en pourcentage", async () => {
    renderWithRouter("/");
    const card = await screen.findByRole("region", { name: "Charge de la semaine" });
    await waitFor(() => expect(within(card).getByText("Taux de charge")).toBeInTheDocument());
    expect(within(card).getByText(/64/)).toBeInTheDocument();
  });
});
