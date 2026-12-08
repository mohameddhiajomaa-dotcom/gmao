import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ZONE = "0193a1b2-0000-7000-8000-000000000e01";
const M1 = "0193a1b2-0000-7000-8000-000000000e02";
const M2 = "0193a1b2-0000-7000-8000-000000000e03";

const route = {
  id: "0193a1b2-0000-7000-8000-000000000e04",
  site: SITE_SFX,
  site_code: "SFX",
  code: "RT-E1",
  name: "Ronde ligne E1",
  description: "",
  location: ZONE,
  location_code: "A-E1",
  location_name: "Ligne E1",
  stops: [{ sequence: 1, asset: M1, asset_code: "PR-400", asset_name: "Presse", instructions: "" }],
  plan_count: 1,
};

describe("routes d'inspection", () => {
  let posted: unknown[];

  beforeEach(() => {
    posted = [];
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/inspection-routes/", () => HttpResponse.json(page([route]))),
      http.get("*/api/v1/locations/", () =>
        HttpResponse.json(page([{ id: ZONE, code: "A-E1", name: "Ligne E1" }])),
      ),
      http.get("*/api/v1/assets/", () =>
        HttpResponse.json(
          page([
            { id: M1, code: "PR-400", name: "Presse 400 t" },
            { id: M2, code: "PR-250", name: "Presse 250 t" },
          ]),
        ),
      ),
      http.post("*/api/v1/inspection-routes/", async ({ request }) => {
        const body = (await request.json()) as object;
        posted.push(body);
        return HttpResponse.json({ ...route, ...body, id: "new" }, { status: 201 });
      }),
    );
  });

  it("liste les routes et en crée une avec deux arrêts", async () => {
    const { user } = renderWithRouter("/preventive/routes");
    const table = await screen.findByRole("table", { name: "Routes d'inspection" });
    expect(within(table).getByRole("row", { name: /RT-E1/ })).toHaveTextContent("PR-400");
    await user.click(screen.getByRole("button", { name: "Nouvelle route" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "RT-E2");
    await user.type(within(dialog).getByLabelText("Nom"), "Ronde presses");
    await user.selectOptions(await within(dialog).findByLabelText("Zone"), ZONE);
    await user.click(within(dialog).getByRole("button", { name: "Ajouter un arrêt" }));
    await user.click(within(dialog).getByRole("button", { name: "Ajouter un arrêt" }));
    await user.selectOptions(within(dialog).getByLabelText("Machine de l'arrêt 1"), M2);
    await user.type(within(dialog).getByLabelText("Consigne de l'arrêt 1"), "Fuites");
    await user.selectOptions(within(dialog).getByLabelText("Machine de l'arrêt 2"), M1);
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({
      site: SITE_SFX,
      code: "RT-E2",
      name: "Ronde presses",
      description: "",
      location: ZONE,
      stops: [
        { asset: M2, instructions: "Fuites" },
        { asset: M1, instructions: "" },
      ],
    });
  });

  it("le technicien consulte sans créer", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/preventive/routes");
    await screen.findByRole("table", { name: "Routes d'inspection" });
    expect(screen.queryByRole("button", { name: "Nouvelle route" })).toBeNull();
  });
});
