import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, siteAdminFixture, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { RoleOption, User } from "./api";

const ROLE_TECH = "0193a1b2-0000-7000-8000-0000000000c1";
const amine: User = {
  id: "0193a1b2-0000-7000-8000-0000000000d1",
  email: "amine@demo.gmao",
  first_name: "Amine",
  last_name: "Mansour",
  full_name: "Amine Mansour",
  language: "fr",
  default_site: SITE_SFX,
  is_active: true,
  last_login: null,
  date_joined: "2026-11-07T08:00:00Z",
  memberships: [
    {
      id: "0193a1b2-0000-7000-8000-0000000000e1",
      site: { id: SITE_SFX, code: "SFX", name: "Usine de Sfax" },
      role: { id: ROLE_TECH, code: "technician", name: "Technicien" },
    },
  ],
};
const technicianRole: RoleOption = {
  id: ROLE_TECH,
  code: "technician",
  name: "Technicien",
  is_system: true,
  permissions: ["core.view_site"],
  members_count: 1,
};

describe("administration des utilisateurs", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/users/", () => HttpResponse.json(page([amine]))),
      http.get("*/api/v1/roles/", () => HttpResponse.json(page([technicianRole]))),
    );
  });

  it("liste les utilisateurs avec leurs rôles par site", async () => {
    renderWithRouter("/administration/users");
    expect(await screen.findByRole("cell", { name: "Amine Mansour" })).toBeInTheDocument();
    expect(screen.getByText("Technicien (SFX)")).toBeInTheDocument();
  });

  it("invite un nouvel utilisateur", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/users/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(amine, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/administration/users");

    await user.click(await screen.findByRole("button", { name: "Nouvel utilisateur" }));
    await user.type(screen.getByLabelText("Adresse e-mail"), "sami@demo.gmao");
    await user.type(screen.getByLabelText("Prénom"), "Sami");
    await user.type(screen.getByLabelText("Nom"), "Feki");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(sent).toMatchObject({
        email: "sami@demo.gmao",
        first_name: "Sami",
        last_name: "Feki",
      }),
    );
    expect(
      await screen.findByText("Utilisateur créé. Une invitation lui a été envoyée."),
    ).toBeInTheDocument();
  });

  it("désactive un utilisateur après confirmation", async () => {
    let called = false;
    server.use(
      http.post("*/api/v1/users/:id/deactivate/", () => {
        called = true;
        return HttpResponse.json({ ...amine, is_active: false });
      }),
    );
    const { user } = renderWithRouter("/administration/users");

    await user.click(await screen.findByRole("button", { name: "Désactiver" }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Désactiver" }),
    );

    await waitFor(() => expect(called).toBe(true));
  });

  it("attribue un rôle sur un site", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/site-memberships/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(
          { id: "0193a1b2-0000-7000-8000-0000000000e2", ...(sent as object) },
          { status: 201 },
        );
      }),
    );
    const { user } = renderWithRouter("/administration/users");

    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.selectOptions(screen.getByLabelText("Site de l'accès"), SITE_SFX);
    await user.selectOptions(screen.getByLabelText("Rôle de l'accès"), ROLE_TECH);
    await user.click(screen.getByRole("button", { name: "Ajouter l'accès" }));

    await waitFor(() => expect(sent).toEqual({ user: amine.id, site: SITE_SFX, role: ROLE_TECH }));
  });

  it("masque la création à un administrateur limité à un site", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(siteAdminFixture)));
    renderWithRouter("/administration/users");
    expect(await screen.findByRole("cell", { name: "Amine Mansour" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouvel utilisateur" })).not.toBeInTheDocument();
  });
});
