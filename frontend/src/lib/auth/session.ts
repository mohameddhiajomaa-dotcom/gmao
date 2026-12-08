import { queryOptions, useQuery, type QueryClient } from "@tanstack/react-query";
import { api, refreshAccessToken } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { tokenStore } from "./token-store";

export type Me = components["schemas"]["Me"];

export const meQuery = queryOptions({
  queryKey: ["me"] as const,
  queryFn: async (): Promise<Me> => {
    const { data, error } = await api.GET("/api/v1/me/");
    if (error || !data) throw error ?? new Error("Profil indisponible");
    return data;
  },
  staleTime: 5 * 60_000,
});

export function useMe() {
  return useQuery(meQuery);
}

/** Session valide (en rafraîchissant le jeton si besoin) ou null. */
export async function ensureSession(queryClient: QueryClient): Promise<Me | null> {
  if (!tokenStore.get() && !(await refreshAccessToken())) return null;
  try {
    return await queryClient.ensureQueryData(meQuery);
  } catch {
    return null;
  }
}

export type LoginResult =
  { ok: true; me: Me } | { ok: false; reason: "invalid" | "throttled" | "error" };

export async function login(
  queryClient: QueryClient,
  email: string,
  password: string,
): Promise<LoginResult> {
  const { data, response } = await api.POST("/api/v1/auth/login/", { body: { email, password } });
  if (data) {
    tokenStore.set(data.access);
    queryClient.setQueryData(meQuery.queryKey, data.user);
    return { ok: true, me: data.user };
  }
  if (response.status === 429) return { ok: false, reason: "throttled" };
  if (response.status === 400 || response.status === 401) return { ok: false, reason: "invalid" };
  return { ok: false, reason: "error" };
}

export async function logout(queryClient: QueryClient): Promise<void> {
  await api.POST("/api/v1/auth/logout/");
  tokenStore.set(null);
  queryClient.clear();
}
