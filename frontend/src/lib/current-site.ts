import { useSyncExternalStore } from "react";

const KEY = "gmao.currentSite";
const listeners = new Set<() => void>();

function read(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

let current = read();

/** Change le site courant (exporté aussi pour les tests). */
export function setCurrentSite(id: string | null): void {
  current = id;
  try {
    if (id) localStorage.setItem(KEY, id);
    else localStorage.removeItem(KEY);
  } catch {
    // stockage indisponible (navigation privée) : on garde la valeur en mémoire
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Site choisi dans la barre du haut ; null = tous les sites. */
export function useCurrentSite() {
  const siteId = useSyncExternalStore(subscribe, () => current);
  return [siteId, setCurrentSite] as const;
}
