import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const INCIDENT = "0193a1b2-0000-7000-8000-000000000f61";
const FMEA = "0193a1b2-0000-7000-8000-000000000f62";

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
  open_incidents: {
    title: "Incidents à traiter",
    body: { total: 1, items: [row("incident", INCIDENT, "INC-2026-00004", "Chute d'une pièce")] },
  },
  fmea_actions: {
    title: "Actions AMDEC",
    body: { total: 2, items: [row("fmea", FMEA, "AMDEC-00003", "Nettoyer la ventilation")] },
  },
};

describe("widgets de la phase 3 (lot 26.4)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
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

  it("mène aux incidents et à l'AMDEC", async () => {
    renderWithRouter("/");
    const incidents = await screen.findByRole("region", { name: "Incidents à traiter" });
    expect(await within(incidents).findByRole("link", { name: /INC-2026-00004/ })).toHaveAttribute(
      "href",
      "/safety/incidents",
    );
    expect(within(incidents).getByRole("link", { name: "Voir tout (1)" })).toHaveAttribute(
      "href",
      "/safety/incidents",
    );
    const fmea = screen.getByRole("region", { name: "Actions AMDEC" });
    expect(await within(fmea).findByRole("link", { name: /AMDEC-00003/ })).toHaveAttribute(
      "href",
      `/reliability/fmeas/${FMEA}`,
    );
    expect(within(fmea).getByRole("link", { name: "Voir tout (2)" })).toHaveAttribute(
      "href",
      "/reliability/fmeas",
    );
  });
});
