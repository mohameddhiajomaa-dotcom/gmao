import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const NEW = "Maintenance-2026!";

function capture(path: string, response: Response = new HttpResponse(null, { status: 204 })) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return response.clone();
    }),
  );
  return calls;
}

describe("mot de passe", () => {
  beforeEach(() => {
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));
  });

  it("demande un lien depuis la page de connexion", async () => {
    const calls = capture("auth/password/reset/");
    const { user } = renderWithRouter("/login");

    await user.click(await screen.findByRole("link", { name: "Mot de passe oublié ?" }));
    await user.type(await screen.findByLabelText("Adresse e-mail"), "amine@demo.gmao");
    await user.click(screen.getByRole("button", { name: "Envoyer le lien" }));

    expect(
      await screen.findByText(
        "Si un compte existe pour cette adresse, un e-mail vient de lui être envoyé.",
      ),
    ).toBeInTheDocument();
    expect(calls).toEqual([{ email: "amine@demo.gmao" }]);
  });

  it("enregistre le nouveau mot de passe depuis le lien", async () => {
    const calls = capture("auth/password/reset/confirm/");
    const { user, router } = renderWithRouter("/password-reset/confirm?uid=MQ&token=abc-123");

    await user.type(await screen.findByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), NEW);
    await user.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(calls).toEqual([{ uid: "MQ", token: "abc-123", new_password: NEW }]);
  });

  it("refuse deux saisies différentes", async () => {
    const { user } = renderWithRouter("/password-reset/confirm?uid=MQ&token=abc-123");

    await user.type(await screen.findByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), "Autre-chose-2026!");
    await user.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));

    expect(
      await screen.findByText("Les deux mots de passe ne correspondent pas."),
    ).toBeInTheDocument();
  });

  it("explique qu'un lien expiré n'est plus valable", async () => {
    const detail = "Ce lien n'est plus valide. Demandez-en un nouveau.";
    capture(
      "auth/password/reset/confirm/",
      HttpResponse.json(
        { type: "business_rule", code: "invalid_token", detail, errors: {} },
        { status: 400 },
      ),
    );
    const { user } = renderWithRouter("/password-reset/confirm?uid=MQ&token=perime");

    await user.type(await screen.findByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), NEW);
    await user.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));

    expect(await screen.findByText(detail)).toBeInTheDocument();
  });

  it("change son mot de passe depuis le menu utilisateur", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
    const calls = capture("auth/password/change/");
    const { user } = renderWithRouter("/");

    await user.click(await screen.findByRole("button", { name: "Nadia Ben Salah" }));
    await user.click(await screen.findByRole("menuitem", { name: "Changer mon mot de passe" }));
    await user.type(await screen.findByLabelText("Mot de passe actuel"), "Demo-2026!");
    await user.type(screen.getByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), NEW);
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(calls).toEqual([{ current_password: "Demo-2026!", new_password: NEW }]),
    );
  });
});
