import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const menu = () => screen.findByRole("navigation", { name: "Navigation" });

describe("barre latérale en modules (refonte 1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    localStorage.removeItem("gmao.nav.open");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json({ ...page([]), count: 5 })),
      http.get("*/api/v1/health/matrix/", () => HttpResponse.json({ cells: [], machines: [] })),
      http.get("*/api/v1/*", () => HttpResponse.json(page([]))),
    );
  });

  it("opens the module of the current page", async () => {
    renderWithRouter("/health");
    const nav = await menu();
    expect(within(nav).getByRole("button", { name: /^Machines/ })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(within(nav).getByRole("link", { name: "Machines" })).toHaveAttribute("href", "/assets");
    expect(within(nav).getByRole("link", { name: "Santé des machines" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("button", { name: /^Sites et emplacements/ })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    expect(within(nav).queryByRole("link", { name: "Plan d'usine" })).toBeNull();
  });

  it("toggles a module", async () => {
    const { user } = renderWithRouter("/health");
    const nav = await menu();
    const sites = within(nav).getByRole("button", { name: /^Sites et emplacements/ });
    await user.click(sites);
    expect(within(nav).getByRole("link", { name: "Emplacements" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Plan d'usine" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Carte des sites" })).toBeInTheDocument();
    await user.click(sites);
    expect(within(nav).queryByRole("link", { name: "Plan d'usine" })).toBeNull();
  });

  it("single-page modules are direct links", async () => {
    renderWithRouter("/health");
    const nav = await menu();
    expect(within(nav).getByRole("link", { name: "Accueil" })).toHaveAttribute("href", "/");
    expect(within(nav).getByRole("link", { name: "Mon espace" })).toHaveAttribute("href", "/me");
  });

  it("shows the triage badge on a closed module", async () => {
    renderWithRouter("/health");
    const nav = await menu();
    const interventions = within(nav).getByRole("button", { name: /^Interventions/ });
    expect(interventions).toHaveAttribute("aria-expanded", "false");
    expect(await within(interventions).findByText("5")).toBeInTheDocument();
  });

  it("titles the administration groups", async () => {
    renderWithRouter("/administration/units");
    const nav = await menu();
    for (const title of [
      "Organisation et accès",
      "Référentiels",
      "Machines et pièces",
      "Travaux et personnel",
    ]) {
      expect(within(nav).getByText(title)).toBeInTheDocument();
    }
    expect(within(nav).getByRole("link", { name: "Unités" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("hides administration from a technician", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/assets");
    const nav = await menu();
    // Une seule page visible du module Machines (pas la surveillance) : lien direct.
    expect(within(nav).getByRole("link", { name: "Machines" })).toHaveAttribute("href", "/assets");
    expect(within(nav).getByRole("button", { name: /^Sites et emplacements/ })).toBeInTheDocument();
    expect(within(nav).queryByRole("button", { name: /^Administration/ })).toBeNull();
    expect(within(nav).queryByRole("button", { name: /^Achats/ })).toBeNull();
  });
});
