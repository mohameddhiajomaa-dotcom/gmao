import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

describe("coquille de l'application", () => {
  it("affiche le nom de l'application et l'utilisateur connecté", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));

    renderWithRouter("/");

    expect(await screen.findByText("Nadia Ben Salah")).toBeInTheDocument();
    expect(screen.getAllByText("GMAO Project").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Accueil" })).toBeInTheDocument();
  });

  it("la marque de l'application mène à l'accueil (refonte 1)", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));

    renderWithRouter("/assets");

    expect(await screen.findByRole("link", { name: "GMAO Project" })).toHaveAttribute("href", "/");
  });

  it("déconnecte l'utilisateur depuis le menu", async () => {
    tokenStore.set("token");
    let loggedOut = false;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.post("*/api/v1/auth/logout/", () => {
        loggedOut = true;
        return new HttpResponse(null, { status: 204 });
      }),
      http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })),
    );
    const { user, router } = renderWithRouter("/");

    await user.click(await screen.findByRole("button", { name: "Nadia Ben Salah" }));
    await user.click(await screen.findByRole("menuitem", { name: "Se déconnecter" }));

    expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
    expect(loggedOut).toBe(true);
    expect(tokenStore.get()).toBeNull();
    expect(router.state.location.pathname).toBe("/login");
  });
});
