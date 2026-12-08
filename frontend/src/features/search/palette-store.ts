import { useSyncExternalStore } from "react";

let open = false;
const listeners = new Set<() => void>();

/** Ouvre ou ferme la palette Ctrl+K (bouton de la barre du haut, raccourci clavier). */
export function setPaletteOpen(value: boolean): void {
  open = value;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function usePaletteOpen() {
  return useSyncExternalStore(subscribe, () => open);
}
