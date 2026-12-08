/** Filtre sur mesure (bloc 6.3, E62) : même arbre que le serveur (`apps/common/conditions.py`). */

export type Rule = { field: string; operator: string; value?: unknown };
export type Group = { op: "and" | "or"; rules: Node[] };
export type Node = Rule | Group;
export type ConditionTree = Group;

export const EMPTY_TREE: ConditionTree = { op: "and", rules: [] };
export const MAX_DEPTH = 3;
export const MAX_RULES = 40;

export type FieldType =
  "ref" | "choice" | "tree" | "text" | "number" | "date" | "datetime" | "bool";

export type Option = { id: string; label: string };

export type FieldDef = {
  key: string;
  label: string;
  group: string;
  type: FieldType;
  operators: string[];
  choices?: { value: string; label: string }[] | null;
  hasOptions?: boolean;
};

export type Suggestion = { field: string; field_label: string; value: string; label: string };

/** D'où viennent les champs et leurs valeurs : l'API pour les listes, les données chargées
 * pour le Planning. */
export type FieldSource = {
  fields: FieldDef[];
  loadOptions: (field: string, search: string) => Promise<Option[]>;
  resolveLabels?: (field: string, ids: string[]) => Promise<Option[]>;
  suggest?: (text: string) => Promise<Suggestion[]>;
};

export const NO_VALUE = new Set(["empty", "not_empty", "past", "is_true", "is_false"]);

export function isGroup(node: Node): node is Group {
  return "rules" in node;
}

export function countRules(node: Node): number {
  return isGroup(node) ? node.rules.reduce((sum, child) => sum + countRules(child), 0) : 1;
}

export function hasRules(tree: ConditionTree | null | undefined): boolean {
  return Boolean(tree && countRules(tree) > 0);
}

/** Toutes les clés de champ citées dans l'arbre. */
export function fieldsOf(node: Node, into = new Set<string>()): Set<string> {
  if (isGroup(node)) node.rules.forEach((child) => fieldsOf(child, into));
  else into.add(node.field);
  return into;
}

export function hasFieldOf(tree: ConditionTree, keys: Set<string>): boolean {
  return [...fieldsOf(tree)].some((key) => keys.has(key));
}

/** Ajoute (ou remplace) une règle « champ est dans … » au premier niveau d'un arbre ET. */
export function withInRule(
  tree: ConditionTree,
  field: string,
  values: string[],
  operator: "in" | "in_tree" = "in",
): ConditionTree {
  const others = tree.rules.filter(
    (node) => isGroup(node) || node.field !== field || node.operator !== operator,
  );
  const base: ConditionTree =
    tree.op === "and" ? { op: "and", rules: others } : { op: "and", rules: [tree] };
  if (values.length === 0) return base;
  return { ...base, rules: [...base.rules, { field, operator, value: values }] };
}

/** Valeurs d'une règle « champ est dans … » du premier niveau, pour les pastilles. */
export function inValues(
  tree: ConditionTree,
  field: string,
  operator: "in" | "in_tree" = "in",
): string[] {
  if (tree.op !== "and") return [];
  const rule = tree.rules.find(
    (node) => !isGroup(node) && node.field === field && node.operator === operator,
  ) as Rule | undefined;
  return Array.isArray(rule?.value) ? (rule.value as string[]) : [];
}

export function sameTree(a: ConditionTree, b: ConditionTree): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}
