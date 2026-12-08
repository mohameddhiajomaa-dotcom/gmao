import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { PermissionCatalog, Role } from "./api";

const ROLE_TECH = "0193a1b2-0000-7000-8000-0000000000c1";
const ROLE_CUSTOM = "0193a1b2-0000-7000-8000-0000000000c2";
const ROLE_COPY = "0193a1b2-0000-7000-8000-0000000000c3";
const actions = ["view", "add", "change", "delete"] as const;
const catalog: PermissionCatalog = [
  {
    app_label: "core",
    app_name: "Socle",
    models: [
      {
        model: "site",
        name: "sites",
        permissions: actions.map((action) => ({
          code: `core.${action}_site`,
          action,
          name: `Can ${action} site`,
        })),
      },
    ],
  },
];
const technician: Role = {
  id: ROLE_TECH,
  code: "technician",
  name: "Technicien",
  is_system: true,
  permissions: ["core.view_site"],
  members_count: 3,
};
const controller: Role = {
  id: ROLE_CUSTOM,
  code: "controleur",
  name: "Contrôleur",
  is_system: false,
  permissions: ["core.view_site"],
  members_count: 0,
};
const byId: Record<string, Role> = { [ROLE_TECH]: technician, [ROLE_CUSTOM]: controller };

describe("rôles", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/roles/", () => HttpResponse.json(page([controller, technician]))),
      http.get("*/api/v1/roles/:id/", ({ params }) => HttpResponse.json(byId[params.id as string])),
      http.get("*/api/v1/permissions/", () => HttpResponse.json(catalog)),
    );
  });

  it("distingue les rôles système", async () => {
    renderWithRouter("/administration/roles");
    const row = (await screen.findByRole("cell", { name: "Technicien" })).closest("tr")!;
    expect(within(row).getByText("Système")).toBeInTheDocument();
  });

  it("présente la matrice d'un rôle système en lecture seule", async () => {
    renderWithRouter(`/administration/roles/${ROLE_TECH}`);
    const view = await screen.findByRole("checkbox", { name: "Consulter — sites" });
    expect(view).toBeChecked();
    expect(view).toBeDisabled();
  });

  it("enregistre les permissions cochées d'un rôle personnalisé", async () => {
    let sent: { permissions: string[] } | undefined;
    server.use(
      http.patch("*/api/v1/roles/:id/", async ({ request }) => {
        sent = (await request.json()) as { permissions: string[] };
        return HttpResponse.json({ ...controller, ...sent });
      }),
    );
    const { user } = renderWithRouter(`/administration/roles/${ROLE_CUSTOM}`);

    await user.click(await screen.findByRole("checkbox", { name: "Créer — sites" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(sent?.permissions.sort()).toEqual(["core.add_site", "core.view_site"]),
    );
  });

  it("duplique un rôle système puis ouvre la copie", async () => {
    let sent: unknown;
    const copy: Role = {
      ...technician,
      id: ROLE_COPY,
      code: "technicien_plus",
      name: "Technicien +",
      is_system: false,
    };
    byId[ROLE_COPY] = copy;
    server.use(
      http.post("*/api/v1/roles/:id/duplicate/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(copy, { status: 201 });
      }),
    );
    const { user, router } = renderWithRouter(`/administration/roles/${ROLE_TECH}`);

    await user.click(await screen.findByRole("button", { name: "Dupliquer" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "technicien_plus");
    await user.type(within(dialog).getByLabelText("Nom"), "Technicien +");
    await user.click(within(dialog).getByRole("button", { name: "Dupliquer" }));

    await waitFor(() =>
      expect(router.state.location.pathname).toBe(`/administration/roles/${ROLE_COPY}`),
    );
    expect(sent).toEqual({ code: "technicien_plus", name: "Technicien +" });
  });
});
