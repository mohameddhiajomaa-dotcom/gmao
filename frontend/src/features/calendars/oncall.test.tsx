import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const RANIA = "0193a1b2-0000-7000-8000-000000000e21";
const AHMED = "0193a1b2-0000-7000-8000-000000000e22";

const shift = {
  id: "oc1",
  site: SITE_SFX,
  site_code: "SFX",
  employee: RANIA,
  employee_name: "Rania Ferchichi",
  team: null,
  team_name: null,
  starts_at: "2026-11-16T08:00:00+01:00",
  ends_at: "2026-11-23T08:00:00+01:00",
  contact_phone: "",
  phone: "+216 74 411 177",
  is_current: true,
};

describe("astreintes", () => {
  let generated: unknown[];

  beforeEach(() => {
    generated = [];
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/on-call-shifts/current/", () =>
        HttpResponse.json([
          { site: SITE_SFX, site_code: "SFX", site_name: "Usine de Sfax", shift },
        ]),
      ),
      http.get("*/api/v1/on-call-shifts/", () => HttpResponse.json(page([shift]))),
      http.get("*/api/v1/employees/", () =>
        HttpResponse.json(
          page([
            { id: RANIA, full_name: "Rania Ferchichi", employee_number: "M0011", site: SITE_SFX },
            { id: AHMED, full_name: "Ahmed Kammoun", employee_number: "M0012", site: SITE_SFX },
          ]),
        ),
      ),
      http.post("*/api/v1/on-call-shifts/generate/", async ({ request }) => {
        generated.push(await request.json());
        return HttpResponse.json([shift], { status: 201 });
      }),
    );
  });

  it("met en avant la personne d'astreinte et son téléphone", async () => {
    renderWithRouter("/on-call");
    const now = await screen.findByRole("region", { name: "D'astreinte maintenant" });
    expect(await within(now).findByText("Rania Ferchichi")).toBeInTheDocument();
    expect(within(now).getByRole("link", { name: "+216 74 411 177" })).toHaveAttribute(
      "href",
      "tel:+21674411177",
    );
    const menu = screen.getByRole("navigation", { name: "Navigation" });
    expect(within(menu).getByRole("link", { name: "Astreintes" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("génère un planning dans l'ordre choisi", async () => {
    const { user } = renderWithRouter("/on-call");
    await user.click(await screen.findByRole("button", { name: "Générer un planning" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("checkbox", { name: /Ahmed Kammoun/ }));
    await user.click(within(dialog).getByRole("checkbox", { name: /Rania Ferchichi/ }));
    await user.type(within(dialog).getByLabelText("Premier jour"), "2026-12-07");
    await user.clear(within(dialog).getByLabelText("Nombre de tours"));
    await user.type(within(dialog).getByLabelText("Nombre de tours"), "4");
    await user.click(within(dialog).getByRole("button", { name: "Générer" }));
    await waitFor(() => expect(generated).toHaveLength(1));
    expect(generated[0]).toEqual({
      site: SITE_SFX,
      employees: [AHMED, RANIA],
      start: "2026-12-07",
      days: 7,
      turns: 4,
    });
  });

  it("le technicien consulte sans générer", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/on-call");
    await screen.findByRole("region", { name: "D'astreinte maintenant" });
    expect(screen.queryByRole("button", { name: "Générer un planning" })).toBeNull();
  });
});
