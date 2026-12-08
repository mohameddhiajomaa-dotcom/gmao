/** Caractéristiques de la machine, dans l'ordre de la fiche (section « Caractéristiques »). */
export const CHARACTERISTIC_FIELDS = [
  "supply_voltage_v",
  "installed_power_kw",
  "compressed_air_bar",
  "water_required",
  "length_mm",
  "width_mm",
  "height_mm",
  "weight_kg",
  "nominal_rate_per_hour",
  "shifts_per_day",
  "annual_operating_hours",
] as const;

/** Montants de gestion repris d'un modèle de machine (TEMPLATE_DEFAULT_FIELDS côté API). */
export const MANAGEMENT_DEFAULT_FIELDS = ["downtime_cost_per_hour", "replacement_value"] as const;

/** Champs des valeurs par défaut d'un modèle (`machine_defaults`). */
export const TEMPLATE_DEFAULT_FIELDS = [...CHARACTERISTIC_FIELDS, ...MANAGEMENT_DEFAULT_FIELDS];
