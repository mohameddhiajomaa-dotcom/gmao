import type { AssetClass } from "@/features/asset-classes/api";
import { SITE_SFX } from "@/test/fixtures";
import type { Asset } from "./api";

export const MACHINE_ID = "0193a1b2-0000-7000-8000-000000000501";
export const PRESS_ID = "0193a1b2-0000-7000-8000-000000000502";
export const LINE_ID = "0193a1b2-0000-7000-8000-000000000503";
export const COMPONENT_ID = "0193a1b2-0000-7000-8000-000000000504";

/** Famille « Presse » avec un attribut obligatoire. */
export const pressFamily: AssetClass = {
  id: PRESS_ID,
  kind: "MACHINE_FAMILY",
  parent: null,
  code: "PRS",
  name: "Presse",
  description: "",
  default_life_value: null,
  default_life_unit: "",
  attributes: [
    {
      id: "0193a1b2-0000-7000-8000-000000000511",
      code: "force_t",
      label: "Force (t)",
      data_type: "NUMBER",
      unit: null,
      choices: [],
      required: true,
      rank: 1,
    },
  ],
  inherited_attributes: [],
};

/** Machine de démonstration (presse PR-400), surchargeable champ par champ. */
export function machine(overrides: Partial<Asset> = {}): Asset {
  return {
    id: MACHINE_ID,
    site: SITE_SFX,
    site_code: "SFX",
    node_type: "MACHINE",
    parent: null,
    location: LINE_ID,
    asset_class: PRESS_ID,
    asset_class_name: "Presse",
    code: "PR-400",
    name: "Presse 400 t",
    manufacturer: null,
    manufacturer_name: null,
    manufacturer_ref: "",
    model: "",
    manufacture_year: 2018,
    serial_number: "",
    integrator: null,
    integrator_name: null,
    supply_voltage_v: null,
    installed_power_kw: null,
    compressed_air_bar: null,
    water_required: false,
    length_mm: null,
    width_mm: null,
    height_mm: null,
    weight_kg: null,
    nominal_rate_per_hour: null,
    shifts_per_day: null,
    annual_operating_hours: null,
    status: "IN_SERVICE",
    status_reason: "",
    status_changed_at: null,
    criticality: "A",
    criticality_score: "3.10",
    downtime_cost_per_hour: "850.000",
    acquisition_cost: null,
    replacement_value: null,
    purchase_date: null,
    commissioning_date: null,
    installed_on: null,
    warranty_end: null,
    expected_life_value: null,
    expected_life_unit: "",
    usage_since_install: "0.0",
    life_alert_pct: null,
    spare_item: null,
    spare_item_code: null,
    spare_item_name: null,
    cost_center: null,
    cost_center_code: null,
    cost_center_name: null,
    attributes: { force_t: 400 },
    template: null,
    template_code: null,
    template_version: null,
    version: 3,
    machine: null,
    ancestors: [],
    location_path: [
      { id: "l1", code: "BAT-A", name: "Bâtiment A", location_type: "BUILDING" },
      { id: "l2", code: "A-N0", name: "Rez-de-chaussée", location_type: "FLOOR" },
      { id: "l3", code: "A-EMB", name: "Atelier emboutissage", location_type: "ZONE" },
      { id: LINE_ID, code: "A-E1", name: "Ligne E1", location_type: "LINE" },
    ],
    has_children: true,
    created_at: "2026-11-08T08:00:00Z",
    updated_at: "2026-11-08T08:00:00Z",
    ...overrides,
  };
}
