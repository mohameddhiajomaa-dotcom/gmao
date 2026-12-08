import type { ConditionTree, Rule } from "@/features/filters/types";

const FLAG_FIELDS: Record<string, string> = {
  is_strategic: "is_strategic",
  is_consumable: "is_consumable",
  is_repairable: "is_repairable",
};

/** Vues des articles enregistrées avant le bloc 5 : critères à plat convertis en règles. */
export function legacyItemTree(filters: Record<string, unknown>): ConditionTree | null {
  const rules: Rule[] = [];
  const add = (field: string, value: unknown) => {
    if (typeof value === "string" && value) rules.push({ field, operator: "in", value: [value] });
  };
  add("category", filters.category);
  add("criticality", filters.criticality);
  add("stock_policy", filters.stockPolicy);
  const flag = typeof filters.flag === "string" ? FLAG_FIELDS[filters.flag] : undefined;
  if (flag) rules.push({ field: flag, operator: "is_true" });
  if (filters.toReview === true) add("review_status", "TO_REVIEW");
  return rules.length ? { op: "and", rules } : null;
}
