import type { ConditionTree, Rule } from "@/features/filters/types";

/** Vues enregistrées avant le bloc 5 : critères à plat convertis en règles de l'arbre. */
export function legacyWorkOrderTree(filters: Record<string, unknown>): ConditionTree | null {
  const rules: Rule[] = [];
  const add = (field: string, value: unknown) => {
    if (value !== undefined && value !== null && value !== "")
      rules.push({ field, operator: "in", value: [String(value)] });
  };
  add("status", filters.status);
  add("wo_type", filters.woType);
  add("priority", filters.priority);
  add("team", filters.team);
  if (filters.overdue) rules.push({ field: "overdue", operator: "is_true", value: null });
  return rules.length ? { op: "and", rules } : null;
}
