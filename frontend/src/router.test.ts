import { QueryClient } from "@tanstack/react-query";
import { createMemoryHistory, createRouter } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import { routeTree } from "@/router";

// Préfixes relayés vers Django par Vite (vite.config.ts, comparaison par début de chaîne)
// et par Nginx (infra/docker/nginx.conf). Une page du frontend sous l'un d'eux serait
// servie par Django au rechargement ou en accès direct.
const BACKEND_PREFIXES = ["/api/", "/admin/", "/static/"];

describe("routeur", () => {
  it("n'utilise aucun chemin relayé vers le backend", () => {
    const router = createRouter({
      routeTree,
      context: { queryClient: new QueryClient() },
      history: createMemoryHistory(),
    });

    const captured = Object.keys(router.routesByPath).filter((path) =>
      BACKEND_PREFIXES.some((prefix) => `${path}/`.startsWith(prefix)),
    );

    expect(captured).toEqual([]);
  });
});
