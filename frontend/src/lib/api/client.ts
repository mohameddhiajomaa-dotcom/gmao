import createClient, { type Middleware } from "openapi-fetch";
import { tokenStore } from "@/lib/auth/token-store";
import type { paths } from "./schema";

const AUTH_PATHS = new Set([
  "/api/v1/auth/login/",
  "/api/v1/auth/refresh/",
  "/api/v1/auth/logout/",
]);

let refreshInFlight: Promise<boolean> | null = null;

/** Obtient un nouveau jeton d'accès à partir du cookie de refresh ; un seul appel à la fois. */
export function refreshAccessToken(): Promise<boolean> {
  refreshInFlight ??= fetch(new URL("/api/v1/auth/refresh/", window.location.origin), {
    method: "POST",
    credentials: "include",
  })
    .then(async (response) => {
      if (!response.ok) {
        tokenStore.set(null);
        return false;
      }
      const body = (await response.json()) as { access: string };
      tokenStore.set(body.access);
      return true;
    })
    .catch(() => {
      tokenStore.set(null);
      return false;
    })
    .finally(() => {
      refreshInFlight = null;
    });
  return refreshInFlight;
}

const replayCopies = new WeakMap<Request, Request>();

export const authMiddleware: Middleware = {
  onRequest({ request }) {
    const token = tokenStore.get();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    replayCopies.set(request, request.clone());
    return request;
  },
  async onResponse({ request, response }) {
    const path = new URL(request.url).pathname;
    if (response.status !== 401 || AUTH_PATHS.has(path)) return response;
    const refreshed = await refreshAccessToken();
    const copy = replayCopies.get(request);
    if (!refreshed || !copy) return response;
    copy.headers.set("Authorization", `Bearer ${tokenStore.get()}`);
    return fetch(copy);
  },
};

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: "include",
  // Résolu à chaque appel (openapi-fetch fige sinon globalThis.fetch à la création),
  // ce qui permet à MSW de l'intercepter dans les tests.
  fetch: (request) => globalThis.fetch(request),
});
api.use(authMiddleware);
