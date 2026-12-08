import { useCallback } from "react";
import { useServerSource, type ServerResource } from "./server-source";
import { EMPTY_TREE, hasRules, type ConditionTree } from "./types";
import { useUrlFilter } from "./url";

/** Filtre sur mesure d'une liste servie par l'API (bloc 6.3) : arbre gardé dans l'adresse,
 * paramètre `where` prêt à envoyer, source des champs, relecture depuis une vue enregistrée. */
export function useListFilter(
  resource: ServerResource,
  site?: string | null,
  fallback?: ConditionTree,
) {
  const { tree, setTree } = useUrlFilter(fallback);
  const source = useServerSource(resource, site);
  const where = hasRules(tree) ? JSON.stringify(tree) : undefined;
  const fromView = useCallback(
    (filters: Record<string, unknown>) => {
      const value = filters.where as ConditionTree | undefined;
      setTree(value && typeof value === "object" && "rules" in value ? value : EMPTY_TREE);
    },
    [setTree],
  );
  return { tree, setTree, where, source, fromView };
}

export function whereOf(tree: ConditionTree): string | undefined {
  return hasRules(tree) ? JSON.stringify(tree) : undefined;
}
