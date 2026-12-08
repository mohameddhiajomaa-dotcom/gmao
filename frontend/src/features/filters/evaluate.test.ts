import { describe, expect, it } from "vitest";
import { evaluate, passes } from "./evaluate";
import { withInRule, type ConditionTree, type FieldType } from "./types";

const TYPES: Record<string, FieldType> = {
  team: "ref",
  priority: "choice",
  hours: "number",
  due: "datetime",
  pm_due: "date",
  late: "bool",
  zone: "tree",
  title: "text",
};
const types = (key: string) => TYPES[key];
const NOW = new Date(2026, 10, 18, 10);
const row = (values: Record<string, unknown>) => (field: string) => values[field];

describe("évaluateur du filtre sur mesure (bloc 6.3)", () => {
  it("in / not_in gardent les valeurs vides du bon côté", () => {
    const notA: ConditionTree = {
      op: "and",
      rules: [{ field: "team", operator: "not_in", value: ["A"] }],
    };
    expect(evaluate(notA, row({ team: null }), types)).toBe(true);
    expect(evaluate(notA, row({ team: "A" }), types)).toBe(false);
    expect(evaluate(notA, row({ team: ["B", "A"] }), types)).toBe(false);
  });

  it("ET et OU", () => {
    const tree: ConditionTree = {
      op: "and",
      rules: [
        { field: "hours", operator: "gte", value: 2 },
        {
          op: "or",
          rules: [
            { field: "priority", operator: "in", value: ["1"] },
            { field: "late", operator: "is_true" },
          ],
        },
      ],
    };
    expect(evaluate(tree, row({ hours: 3, priority: "3", late: true }), types)).toBe(true);
    expect(evaluate(tree, row({ hours: 3, priority: "3", late: false }), types)).toBe(false);
    expect(evaluate(tree, row({ hours: 1, priority: "1", late: true }), types)).toBe(false);
  });

  it("un champ qui ne concerne pas l'entité est neutre", () => {
    const tree: ConditionTree = {
      op: "and",
      rules: [
        { field: "team", operator: "in", value: ["A"] },
        { field: "priority", operator: "in", value: ["1"] },
      ],
    };
    expect(evaluate(tree, row({ priority: "1" }), types)).toBe(true);
    expect(evaluate(tree, row({}), types)).toBeNull();
    expect(passes(tree, row({}), types)).toBe(true);
    expect(evaluate({ op: "or", rules: [] }, row({}), types)).toBeNull();
  });

  it("intervalles, jours à venir, arbre et texte", () => {
    const between: ConditionTree = {
      op: "and",
      rules: [{ field: "pm_due", operator: "between", value: ["2026-11-23", "2026-11-29"] }],
    };
    expect(evaluate(between, row({ pm_due: "2026-11-29" }), types)).toBe(true);
    expect(evaluate(between, row({ pm_due: "2026-11-30" }), types)).toBe(false);
    const soon: ConditionTree = {
      op: "and",
      rules: [{ field: "due", operator: "next_days", value: 7 }],
    };
    expect(evaluate(soon, row({ due: "2026-11-20T08:00:00Z" }), types, NOW)).toBe(true);
    expect(evaluate(soon, row({ due: "2026-12-20T08:00:00Z" }), types, NOW)).toBe(false);
    const past: ConditionTree = { op: "and", rules: [{ field: "due", operator: "past" }] };
    expect(evaluate(past, row({ due: "2026-11-01T08:00:00Z" }), types, NOW)).toBe(true);
    const zone: ConditionTree = {
      op: "and",
      rules: [{ field: "zone", operator: "in_tree", value: ["Z1"] }],
    };
    expect(evaluate(zone, row({ zone: ["Z0", "Z1", "Z2"] }), types)).toBe(true);
    expect(evaluate(zone, row({ zone: ["Z0", "Z3"] }), types)).toBe(false);
    const text: ConditionTree = {
      op: "and",
      rules: [{ field: "title", operator: "contains", value: "VÉRIN" }],
    };
    expect(evaluate(text, row({ title: "Fuite vérin" }), types)).toBe(true);
  });

  it("withInRule remplace la règle d'un champ au premier niveau", () => {
    let tree: ConditionTree = { op: "and", rules: [] };
    tree = withInRule(tree, "team", ["A"]);
    tree = withInRule(tree, "team", ["A", "B"]);
    expect(tree).toEqual({
      op: "and",
      rules: [{ field: "team", operator: "in", value: ["A", "B"] }],
    });
    expect(withInRule(tree, "team", [])).toEqual({ op: "and", rules: [] });
  });
});
