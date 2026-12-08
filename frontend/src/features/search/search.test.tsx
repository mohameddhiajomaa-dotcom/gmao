import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { setPaletteOpen } from "./palette-store";

const result = (label: string, link: string) => ({
  type: "sites",
  type_label: "Sites",
  id: label,
  code: "",
  label,
  sublabel: "Usine",
  link,
});

describe("recherche globale", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/search/", () => HttpResponse.json([])),
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/users/", () => HttpResponse.json(page([]))),
    );
  });

  afterEach(() => setPaletteOpen(false));

  async function openPalette() {
    const rendered = renderWithRouter("/");
    await screen.findByRole("heading", { name: "Bonjour Nadia" });
    await rendered.user.keyboard("{Control>}k{/Control}");
    const dialog = await screen.findByRole("dialog");
    return {
      ...rendered,
      dialog,
      input: within(dialog).getByLabelText("Rechercher dans GMAO Project"),
    };
  }

  it("s'ouvre avec Ctrl+K", async () => {
    const { input } = await openPalette();
    expect(input).toHaveFocus();
  });

  it("affiche les résultats et ouvre le choisi", async () => {
    server.use(
      http.get("*/api/v1/search/", () =>
        HttpResponse.json([result("Usine de Sfax", "/administration/sites")]),
      ),
    );
    const { user, router, input } = await openPalette();

    await user.type(input, "sfax");
    await user.click(await screen.findByRole("option", { name: /Usine de Sfax/ }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/administration/sites"));
  });

  it("ouvre un résultat dont le lien porte des paramètres (emplacement)", async () => {
    const id = "0193a1b2-0000-7000-8000-000000000301";
    server.use(
      http.get("*/api/v1/search/", () =>
        HttpResponse.json([result("Bâtiment A", `/locations?location=${id}`)]),
      ),
      http.get("*/api/v1/locations/:id/", () => HttpResponse.json({}, { status: 404 })),
    );
    const { user, router, input } = await openPalette();

    await user.type(input, "batiment");
    await user.click(await screen.findByRole("option", { name: /Bâtiment A/ }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/locations"));
    expect(router.state.location.search).toEqual({ location: id });
  });

  it("propose les pages autorisées", async () => {
    const { user, input } = await openPalette();
    await user.type(input, "util");
    expect(await screen.findByRole("option", { name: /Utilisateurs/ })).toBeInTheDocument();
  });

  it("navigue au clavier", async () => {
    server.use(
      http.get("*/api/v1/search/", () =>
        HttpResponse.json([
          result("Usine de Sfax", "/administration/sites"),
          result("Usine de Sousse", "/administration/users"),
        ]),
      ),
    );
    const { user, router, input } = await openPalette();

    await user.type(input, "usine");
    await screen.findByRole("option", { name: /Usine de Sousse/ });
    await user.keyboard("{ArrowDown}{Enter}");

    await waitFor(() => expect(router.state.location.pathname).toBe("/administration/users"));
  });
});
