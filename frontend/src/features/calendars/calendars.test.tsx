import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { calendar, preview, shiftTypes } from "./fixtures";

describe("équipes et régimes", () => {
  let posts: unknown[];

  beforeEach(() => {
    posts = [];
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/shift-types/", () => HttpResponse.json(page(shiftTypes))),
      http.get("*/api/v1/work-calendars/", () => HttpResponse.json(page([calendar]))),
      http.get("*/api/v1/work-calendars/:id/preview/", () => HttpResponse.json(preview)),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/work-calendars/", async ({ request }) => {
        const body = await request.json();
        posts.push(body);
        return HttpResponse.json({ ...calendar, ...(body as object), id: "new" }, { status: 201 });
      }),
    );
  });

  it("montre le poste de chaque équipe chaque jour", async () => {
    renderWithRouter("/teams/schedules");
    const grid = await screen.findByRole("table", { name: "Nuits ELA" });
    const row = within(grid).getByRole("row", { name: /Équipe électricité/ });
    const cells = within(row).getAllByRole("cell");
    expect(cells.map((cell) => cell.textContent)).toEqual(["Équipe électricité", "N", "N", "–"]);
    const menu = screen.getByRole("navigation", { name: "Navigation" });
    expect(within(menu).getByRole("link", { name: "Équipes et régimes" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("crée un calendrier avec un poste par jour du cycle", async () => {
    const { user } = renderWithRouter("/teams/schedules");
    await user.click(await screen.findByRole("button", { name: "Nouveau calendrier" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nom"), "Journée");
    await user.selectOptions(within(dialog).getByLabelText("Régime"), "DAY");
    await user.clear(within(dialog).getByLabelText("Durée du cycle (jours)"));
    await user.type(within(dialog).getByLabelText("Durée du cycle (jours)"), "2");
    await user.selectOptions(within(dialog).getByLabelText("Jour 1"), "J");
    await user.selectOptions(within(dialog).getByLabelText("Jour 2"), "OFF");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({
      site: SITE_SFX,
      name: "Journée",
      regime: "DAY",
      cycle_days: 2,
      pattern: ["J", "OFF"],
    });
  });

  it("le technicien lit sans pouvoir modifier", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/teams/schedules");
    await screen.findByRole("table", { name: "Nuits ELA" });
    expect(screen.queryByRole("button", { name: "Nouveau calendrier" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Nouveau poste" })).toBeNull();
  });
});
