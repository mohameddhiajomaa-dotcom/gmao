import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX, siteAdminFixture, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Site } from "./api";

const sfx: Site = {
  id: SITE_SFX,
  code: "SFX",
  name: "Usine de Sfax",
  address: "",
  country: "TN",
  governorate: "TN-61",
  site_type: "PLANT",
  latitude: "34.740600",
  longitude: "10.760300",
  timezone: "Africa/Tunis",
  is_active: true,
  created_at: "2026-11-07T08:00:00Z",
  updated_at: "2026-11-07T08:00:00Z",
};

describe("administration des sites", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
  });

  it("liste les sites renvoyés par l'API", async () => {
    server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))));

    renderWithRouter("/administration/sites");

    expect(await screen.findByText("Usine de Sfax")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nouveau site" })).toBeInTheDocument();
  });

  it("temporise la recherche (audit, défaut 4)", async () => {
    const searches: string[] = [];
    server.use(
      http.get("*/api/v1/sites/", ({ request }) => {
        const value = new URL(request.url).searchParams.get("search");
        if (value) searches.push(value);
        return HttpResponse.json(page([sfx]));
      }),
    );
    const { user } = renderWithRouter("/administration/sites");
    await screen.findByText("SFX");
    await user.type(screen.getByRole("searchbox"), "sfx");
    await waitFor(() => expect(searches).toEqual(["sfx"]));
  });

  it("valide le formulaire avant l'envoi", async () => {
    server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))));
    const { user } = renderWithRouter("/administration/sites");

    await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findAllByText("Ce champ est obligatoire.")).toHaveLength(2);
  });

  it("affiche sous le champ l'erreur renvoyée par l'API", async () => {
    server.use(
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))),
      http.post("*/api/v1/sites/", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            code: "invalid",
            detail: "Les données envoyées sont invalides.",
            errors: { code: ["Un site avec ce code existe déjà."] },
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/sites");

    await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
    await user.type(screen.getByLabelText("Code"), "SFX");
    await user.type(screen.getByLabelText("Nom"), "Doublon");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText("Un site avec ce code existe déjà.")).toBeInTheDocument();
  });

  it("affiche le pays et le gouvernorat en toutes lettres", async () => {
    server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))));

    renderWithRouter("/administration/sites");

    expect(await screen.findByRole("cell", { name: "Tunisie" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Sfax" })).toBeInTheDocument();
    expect(screen.queryByRole("cell", { name: "TN" })).not.toBeInTheDocument();
  });

  it("ne propose le gouvernorat que pour un site en Tunisie", async () => {
    server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))));
    const { user } = renderWithRouter("/administration/sites");

    await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
    expect(screen.getByLabelText("Pays")).toHaveValue("TN");
    expect(screen.getByLabelText("Gouvernorat")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Pays"), "FR");

    expect(screen.queryByLabelText("Gouvernorat")).not.toBeInTheDocument();
  });

  it("envoie le gouvernorat choisi", async () => {
    let sent: unknown;
    server.use(
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/sites/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(sfx, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/administration/sites");

    await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
    await user.type(screen.getByLabelText("Code"), "MAH");
    await user.type(screen.getByLabelText("Nom"), "Usine de Mahdia");
    await user.selectOptions(screen.getByLabelText("Gouvernorat"), "TN-53");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(sent).toMatchObject({ country: "TN", governorate: "TN-53" }));
  });

  it("supprime un site après confirmation", async () => {
    let deleted = false;
    server.use(
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))),
      http.delete("*/api/v1/sites/:id/", () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderWithRouter("/administration/sites");

    await user.click(await screen.findByRole("button", { name: "Supprimer" }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Supprimer" }),
    );

    await waitFor(() => expect(deleted).toBe(true));
  });

  it("masque « Nouveau site » à un administrateur limité à un site", async () => {
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(siteAdminFixture)),
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))),
    );
    renderWithRouter("/administration/sites");
    expect(await screen.findByText("Usine de Sfax")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouveau site" })).not.toBeInTheDocument();
  });

  it("affiche le type de site", async () => {
    server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))));
    renderWithRouter("/administration/sites");
    expect(await screen.findByRole("cell", { name: "Usine" })).toBeInTheDocument();
  });

  it("envoie le type de site choisi", async () => {
    let sent: unknown;
    server.use(
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/sites/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(sfx, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/administration/sites");

    await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
    await user.type(screen.getByLabelText("Code"), "DEP");
    await user.type(screen.getByLabelText("Nom"), "Dépôt de Sfax");
    await user.selectOptions(screen.getByLabelText("Type de site"), "WAREHOUSE");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(sent).toMatchObject({ site_type: "WAREHOUSE" }));
  });

  it("renvoie vers l'accueil un utilisateur sans droit d'administration", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));

    const { router } = renderWithRouter("/administration/sites");

    expect(await screen.findByRole("heading", { name: "Bonjour Amine" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/");
  });
});
