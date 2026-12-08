import type { QueryClient } from "@tanstack/react-query";
import { tokenStore } from "@/lib/auth/token-store";
import { logout, meQuery, type Me } from "@/lib/auth/session";
import { deleteTerrainDb, openTerrainDb } from "./db";
import { unsent } from "./outbox";

const LAST_USER = "gmao-terrain:last-user";

export type TerrainUser = { id: string; full_name: string };

/** Dernier utilisateur connecté sur ce téléphone (identifiant et nom seulement). */
export const lastUser = {
  get(): TerrainUser | null {
    try {
      const raw = localStorage.getItem(LAST_USER);
      return raw ? (JSON.parse(raw) as TerrainUser) : null;
    } catch {
      return null;
    }
  },
  set(user: TerrainUser): void {
    localStorage.setItem(LAST_USER, JSON.stringify({ id: user.id, full_name: user.full_name }));
  },
  clear(): void {
    localStorage.removeItem(LAST_USER);
  },
};

export type TerrainSession =
  { state: "online"; me: Me } | { state: "offline"; user: TerrainUser } | { state: "anonymous" };

/** Erreur de réseau (serveur injoignable) : `fetch` rejette avec un `TypeError`. */
export function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError;
}

/** Autre utilisateur sur ce téléphone : sa base est effacée si elle n'a plus rien à envoyer. */
async function forgetIfEmpty(userId: string): Promise<void> {
  if ((await unsent(openTerrainDb(userId))) === 0) await deleteTerrainDb(userId);
}

/**
 * Session de l'application terrain (lot 26.2, E81). Une panne de réseau ne déconnecte pas : le
 * dernier utilisateur du téléphone continue avec ses données locales. Seul un refus du serveur
 * (session expirée, déconnexion) demande de se reconnecter.
 */
export async function checkSession(queryClient: QueryClient): Promise<TerrainSession> {
  try {
    if (!tokenStore.get()) {
      const response = await fetch(new URL("/api/v1/auth/refresh/", window.location.origin), {
        method: "POST",
        credentials: "include",
      });
      if (!response.ok) {
        tokenStore.set(null);
        return { state: "anonymous" };
      }
      tokenStore.set(((await response.json()) as { access: string }).access);
    }
    const me = await queryClient.ensureQueryData(meQuery);
    const previous = lastUser.get();
    if (previous && previous.id !== me.id) await forgetIfEmpty(previous.id);
    lastUser.set({ id: me.id, full_name: me.full_name });
    return { state: "online", me };
  } catch (error) {
    const user = lastUser.get();
    if (isNetworkError(error) && user) return { state: "offline", user };
    return { state: "anonymous" };
  }
}

/**
 * Déconnexion depuis le terrain : s'il reste des saisies non envoyées, `confirm(n)` doit
 * l'accepter (elles seront perdues) ; puis la base locale est effacée. Renvoie `false` si
 * l'utilisateur renonce.
 */
export async function signOutTerrain(
  queryClient: QueryClient,
  confirm: (pending: number) => Promise<boolean>,
): Promise<boolean> {
  const user = lastUser.get();
  if (user) {
    const waiting = await unsent(openTerrainDb(user.id));
    if (waiting > 0 && !(await confirm(waiting))) return false;
    await deleteTerrainDb(user.id);
  }
  lastUser.clear();
  try {
    await logout(queryClient);
  } catch {
    // Hors-ligne : le serveur oubliera la session à son expiration ; on l'oublie ici tout de suite.
    tokenStore.set(null);
    queryClient.clear();
  }
  return true;
}
