import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

describe("Carte des sites (lot 25.3)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/sites/map/", () =>
        HttpResponse.json([
          {
            id: "0193a1b2-0000-7000-8000-000000000f61",
            code: "SFX",
            name: "Usine de Sfax",
            latitude: "34.740600",
            longitude: "10.760300",
            machines: 12,
            machines_down: 1,
            open_work_orders: 7,
            availability: 0.962,
          },
          {
            id: "0193a1b2-0000-7000-8000-000000000f62",
            code: "SOU",
            name: "Atelier de Sousse",
            latitude: null,
            longitude: null,
            machines: 4,
            machines_down: 0,
            open_work_orders: 2,
            availability: null,
          },
        ]),
      ),
    );
  });

  it("place les sites géolocalisés et signale ceux sans coordonnées", async () => {
    renderWithRouter("/sites-map");
    const list = await screen.findByRole("list", { name: "Sites" });
    const sfx = within(list).getByRole("listitem", { name: "SFX" });
    expect(sfx).toHaveTextContent("1 machine(s) en panne sur 12");
    expect(sfx).toHaveTextContent("Disponibilité (30 j) : 96,2 %");
    expect(within(list).getByRole("listitem", { name: "SOU" })).toHaveTextContent(
      "Sans coordonnées GPS",
    );
    expect(document.querySelector(".leaflet-container")).not.toBeNull();
    expect(document.querySelectorAll("path.leaflet-interactive")).toHaveLength(1);
  });
});
