import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { machine, MACHINE_ID } from "@/features/assets/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const tabs = (name: string) => screen.findByRole("navigation", { name });
const crumbs = () => screen.getByRole("navigation", { name: "Fil d'Ariane" });

describe("barre de module (refonte 1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    localStorage.removeItem("gmao.nav.open");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/health/matrix/", () => HttpResponse.json({ cells: [], machines: [] })),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/*", () => HttpResponse.json(page([]))),
    );
  });

  it("makes machines and health sister tabs", async () => {
    renderWithRouter("/health");
    const bar = await tabs("Machines");
    expect(within(bar).getByRole("link", { name: "Machines" })).toHaveAttribute("href", "/assets");
    expect(within(bar).getByRole("link", { name: "Santé des machines" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    for (const name of ["Surveillance", "Modèles de machine", "Paramètres à approuver"]) {
      expect(within(bar).getByRole("link", { name })).toBeInTheDocument();
    }
    expect(crumbs()).toHaveTextContent("Machines›Santé des machines");
  });

  it("groups locations, floor plans and the sites map", async () => {
    renderWithRouter("/sites-map");
    const bar = await tabs("Sites et emplacements");
    expect(within(bar).getByRole("link", { name: "Emplacements" })).toHaveAttribute(
      "href",
      "/locations",
    );
    expect(within(bar).getByRole("link", { name: "Plan d'usine" })).toHaveAttribute(
      "href",
      "/floor-plans",
    );
    expect(within(bar).getByRole("link", { name: "Carte des sites" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("keeps the list tab active on a record", async () => {
    renderWithRouter(`/assets/${MACHINE_ID}`);
    const bar = await tabs("Machines");
    expect(within(bar).getByRole("link", { name: "Machines" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("has no module bar on the home page", async () => {
    renderWithRouter("/");
    await screen.findByRole("navigation", { name: "Navigation" });
    expect(screen.queryByRole("navigation", { name: "Fil d'Ariane" })).toBeNull();
  });

  it("replaces the stock sub-menu with one module bar", async () => {
    renderWithRouter("/stock/movements");
    const bar = await tabs("Stock et pièces");
    expect(within(bar).getByRole("link", { name: "Mouvements" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(bar).getByRole("link", { name: "Pièces" })).toHaveAttribute("href", "/items");
    expect(screen.queryByRole("navigation", { name: "Stock" })).toBeNull();
  });

  it("shows the current group in administration", async () => {
    renderWithRouter("/administration/units");
    const bar = await tabs("Administration");
    expect(within(bar).getByRole("link", { name: "Unités" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(bar).getByRole("link", { name: "Listes de valeurs" })).toBeInTheDocument();
    expect(within(bar).queryByRole("link", { name: "Utilisateurs" })).toBeNull();
    expect(crumbs()).toHaveTextContent("Administration›Référentiels›Unités");
  });
});
