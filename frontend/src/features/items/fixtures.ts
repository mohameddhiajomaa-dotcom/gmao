import type { ItemCategory } from "@/features/item-categories/api";
import type { Item } from "./api";

export const MEC = "0193a1b2-0000-7000-8000-000000000601";
export const ROU = "0193a1b2-0000-7000-8000-000000000602";
export const PCE = "0193a1b2-0000-7000-8000-000000000611";
export const BOX = "0193a1b2-0000-7000-8000-000000000612";
export const SKF_ID = "0193a1b2-0000-7000-8000-000000000621";
export const FAG_ID = "0193a1b2-0000-7000-8000-000000000622";

export const units = [
  { id: PCE, code: "pce", label: "Pièce", quantity_kind: "COUNT", is_active: true },
  { id: BOX, code: "boîte", label: "Boîte", quantity_kind: "COUNT", is_active: true },
];

export const mechanical: ItemCategory = {
  id: MEC,
  parent: null,
  code: "MEC",
  full_code: "MEC",
  name: "Mécanique",
  technical_family: "MECHANICAL",
  designation_template: "",
  attributes: [],
  inherited_attributes: [],
  items_count: 0,
};

export const bearings: ItemCategory = {
  id: ROU,
  parent: MEC,
  code: "ROU",
  full_code: "MEC-ROU",
  name: "Roulements",
  technical_family: "MECHANICAL",
  designation_template: "Roulement à billes {ref} {d}x{D}x{B}",
  attributes: ["ref", "d", "D", "B"].map((code, index) => ({
    id: `0193a1b2-0000-7000-8000-00000000063${index}`,
    code,
    label: code === "ref" ? "Référence" : `${code} (mm)`,
    data_type: code === "ref" ? ("TEXT" as const) : ("NUMBER" as const),
    unit: null,
    choices: [],
    required: false,
    rank: index + 1,
    in_designation: false,
  })),
  inherited_attributes: [],
  items_count: 0,
};

export function item(overrides: Partial<Item> = {}): Item {
  return {
    id: SKF_ID,
    code: "MEC-ROU-00001",
    name: "Roulement à billes 6205-2RS 25x52x15",
    category: ROU,
    category_full_code: "MEC-ROU",
    category_name: "Roulements",
    family_name: "Mécanique",
    technical_family: "MECHANICAL",
    stock_unit: PCE,
    stock_unit_code: "pce",
    purchase_unit: null,
    purchase_unit_code: null,
    purchase_factor: "1.000",
    attributes: { ref: "6205-2RS", d: 25, D: 52, B: 15 },
    criticality: "VITAL",
    is_strategic: true,
    is_consumable: false,
    is_repairable: true,
    stock_policy: "STOCKED",
    tracking: "NONE",
    has_expiry: false,
    shelf_life_days: null,
    storage_conditions: "",
    reference_cost: "18.500",
    references: [],
    review_status: "OK",
    review_reason: "",
    supply_policy: "",
    count_frequency_days: null,
    supply_policy_confirmed_at: null,
    effective_policy: "REORDER_POINT",
    effective_count_days: 180,
    created_at: "2026-11-08T08:00:00Z",
    updated_at: "2026-11-08T08:00:00Z",
    ...overrides,
  };
}
