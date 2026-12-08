import { useCallback, useState } from "react";
import { EMPTY_TREE, isGroup, type ConditionTree } from "./types";

const PARAM = "f";

/** Arbre → base64url (UTF-8), pour l'adresse de la page. */
export function encodeTree(tree: ConditionTree): string {
  const bytes = new TextEncoder().encode(JSON.stringify(tree));
  let binary = "";
  bytes.forEach((byte) => (binary += String.fromCharCode(byte)));
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function decodeTree(raw: string | null): ConditionTree | null {
  if (!raw) return null;
  try {
    const padded = raw.replace(/-/g, "+").replace(/_/g, "/");
    const binary = atob(padded + "=".repeat((4 - (padded.length % 4)) % 4));
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
    const value = JSON.parse(new TextDecoder().decode(bytes)) as unknown;
    if (value && typeof value === "object" && isGroup(value as ConditionTree))
      return value as ConditionTree;
  } catch {
    // Adresse abîmée : on repart d'un filtre vide.
  }
  return null;
}

function readUrl(): ConditionTree | null {
  try {
    return decodeTree(new URLSearchParams(window.location.search).get(PARAM));
  } catch {
    return null;
  }
}

function writeUrl(tree: ConditionTree) {
  try {
    const url = new URL(window.location.href);
    if (tree.rules.length) url.searchParams.set(PARAM, encodeTree(tree));
    else url.searchParams.delete(PARAM);
    window.history.replaceState(window.history.state, "", url.toString());
  } catch {
    // Adresse non modifiable (aperçu) : le filtre vaut pour la page seulement.
  }
}

/** Filtre courant gardé dans l'adresse (`?f=`) : lien partageable, rechargement conservé.
 * `fromUrl` dit si l'adresse en portait un au montage (la vue par défaut ne s'applique pas). */
export function useUrlFilter(fallback?: ConditionTree): {
  tree: ConditionTree;
  setTree: (tree: ConditionTree) => void;
  fromUrl: boolean;
} {
  const [initial] = useState(readUrl);
  // `fallback` : filtre de départ quand l'adresse n'en porte pas (lien de l'accueil, bloc 5.1).
  const [tree, setState] = useState<ConditionTree>(() => initial ?? fallback ?? EMPTY_TREE);
  const setTree = useCallback((next: ConditionTree) => {
    setState(next);
    writeUrl(next);
  }, []);
  return { tree, setTree, fromUrl: initial !== null };
}
