import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

describe("page de connexion", () => {
  it("affiche les erreurs de validation en français", async () => {
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));
    const { user } = renderWithRouter("/login");

    await user.click(await screen.findByRole("button", { name: "Se connecter" }));

    expect(await screen.findAllByText("Ce champ est obligatoire.")).toHaveLength(2);
  });

  it("signale des identifiants invalides", async () => {
    server.use(
      http.post("*/api/v1/auth/login/", () =>
        HttpResponse.json({ type: "authentication_error", detail: "x" }, { status: 401 }),
      ),
    );
    const { user } = renderWithRouter("/login");

    await user.type(await screen.findByLabelText("Adresse e-mail"), "admin@demo.gmao");
    await user.type(screen.getByLabelText("Mot de passe"), "mauvais");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByText("Identifiants invalides.")).toBeInTheDocument();
  });

  it("connecte l'utilisateur et ouvre l'accueil", async () => {
    server.use(
      http.post("*/api/v1/auth/login/", () =>
        HttpResponse.json({ access: "token", user: meFixture }),
      ),
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
    );
    const { user } = renderWithRouter("/login");

    await user.type(await screen.findByLabelText("Adresse e-mail"), "admin@demo.gmao");
    await user.type(screen.getByLabelText("Mot de passe"), "Demo-2026!");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByRole("heading", { name: "Bonjour Nadia" })).toBeInTheDocument();
    expect(tokenStore.get()).toBe("token");
  });

  it("renvoie vers la connexion quand il n'y a pas de session", async () => {
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));

    const { router } = renderWithRouter("/");

    expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });
});
