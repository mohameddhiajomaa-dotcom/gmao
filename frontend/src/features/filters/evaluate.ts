import { isGroup, type ConditionTree, type FieldType, type Node, type Rule } from "./types";

/** Lit la valeur d'un champ pour l'entité évaluée ; `undefined` = le champ ne la concerne pas
 * (règle neutre). Valeurs attendues : identifiant ou liste d'identifiants (`ref`, `choice`),
 * chaîne des ancêtres (`tree`), texte, nombre, date `AAAA-MM-JJ`, date-heure ISO, booléen. */
export type Reader = (field: string) => unknown;

function localDay(value: Date): string {
  const pad = (number: number) => String(number).padStart(2, "0");
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
}

function addDays(day: string, count: number): string {
  const [year, month, date] = day.split("-").map(Number);
  return localDay(new Date(year, month - 1, date + count));
}

function asList(value: unknown): string[] {
  if (value === null || value === undefined || value === "") return [];
  return Array.isArray(value) ? value.map(String) : [String(value)];
}

function isEmpty(value: unknown): boolean {
  return asList(value).length === 0;
}

function dayOf(value: unknown, type: FieldType): string | null {
  if (value === null || value === undefined || value === "") return null;
  const text = String(value);
  return type === "datetime" ? localDay(new Date(text)) : text.slice(0, 10);
}

function matchDate(rule: Rule, value: unknown, type: FieldType, now: Date): boolean {
  if (rule.operator === "empty") return isEmpty(value);
  if (rule.operator === "not_empty") return !isEmpty(value);
  const day = dayOf(value, type);
  if (day === null) return false;
  const today = localDay(now);
  const moment = type === "datetime" ? new Date(String(value)).getTime() : null;
  switch (rule.operator) {
    case "on":
      return day === String(rule.value);
    case "before":
      return day < String(rule.value);
    case "after":
      return day > String(rule.value);
    case "between": {
      const [first, last] = (rule.value as string[]) ?? [];
      return day >= first && day <= last;
    }
    case "past":
      return moment !== null ? moment < now.getTime() : day < today;
    case "next_days": {
      const count = Number(rule.value ?? 0);
      if (moment !== null)
        return moment >= now.getTime() && moment <= now.getTime() + count * 86_400_000;
      return day >= today && day <= addDays(today, count);
    }
    case "last_days": {
      const count = Number(rule.value ?? 0);
      if (moment !== null)
        return moment <= now.getTime() && moment >= now.getTime() - count * 86_400_000;
      return day <= today && day >= addDays(today, -count);
    }
    default:
      return false;
  }
}

function matchRule(rule: Rule, value: unknown, type: FieldType, now: Date): boolean {
  const wanted = asList(rule.value);
  switch (type) {
    case "ref":
    case "choice": {
      const values = asList(value);
      if (rule.operator === "empty") return values.length === 0;
      if (rule.operator === "not_empty") return values.length > 0;
      const hit = values.some((item) => wanted.includes(item));
      return rule.operator === "in" ? hit : !hit;
    }
    case "tree": {
      const hit = asList(value).some((item) => wanted.includes(item));
      return rule.operator === "in_tree" ? hit : !hit;
    }
    case "text": {
      const text = String(value ?? "").toLowerCase();
      const needle = String(rule.value ?? "").toLowerCase();
      if (rule.operator === "empty") return text === "";
      if (rule.operator === "not_empty") return text !== "";
      if (rule.operator === "contains") return text.includes(needle);
      if (rule.operator === "not_contains") return !text.includes(needle);
      if (rule.operator === "eq") return text === needle;
      return text.startsWith(needle);
    }
    case "number": {
      if (rule.operator === "empty") return value === null || value === undefined;
      if (rule.operator === "not_empty") return value !== null && value !== undefined;
      if (value === null || value === undefined) return false;
      const number = Number(value);
      if (rule.operator === "between") {
        const [first, last] = asList(rule.value).map(Number);
        return number >= first && number <= last;
      }
      const target = Number(rule.value);
      return {
        eq: number === target,
        ne: number !== target,
        lt: number < target,
        lte: number <= target,
        gt: number > target,
        gte: number >= target,
      }[rule.operator as "eq"];
    }
    case "date":
    case "datetime":
      return matchDate(rule, value, type, now);
    case "bool":
      return rule.operator === "is_true" ? value === true : value !== true;
  }
}

function walk(
  node: Node,
  read: Reader,
  types: (key: string) => FieldType | undefined,
  now: Date,
): boolean | null {
  if (!isGroup(node)) {
    const value = read(node.field);
    const type = types(node.field);
    if (value === undefined || type === undefined) return null;
    return matchRule(node, value, type, now);
  }
  const results: boolean[] = node.rules
    .map((child) => walk(child, read, types, now))
    .filter((result): result is boolean => result !== null);
  if (results.length === 0) return null;
  return node.op === "and" ? results.every(Boolean) : results.some(Boolean);
}

/** Évalue l'arbre pour une entité : `true` / `false`, ou `null` si aucune règle ne la concerne
 * (un ET ou un OU ignore les règles neutres). */
export function evaluate(
  tree: ConditionTree,
  read: Reader,
  types: (key: string) => FieldType | undefined,
  now: Date = new Date(),
): boolean | null {
  return walk(tree, read, types, now);
}

/** Vrai si l'entité passe le filtre (une évaluation neutre laisse passer). */
export function passes(
  tree: ConditionTree,
  read: Reader,
  types: (key: string) => FieldType | undefined,
  now?: Date,
): boolean {
  return evaluate(tree, read, types, now) !== false;
}
