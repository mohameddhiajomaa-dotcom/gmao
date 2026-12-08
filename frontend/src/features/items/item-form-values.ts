import type { TFunction } from "i18next";
import { z } from "zod";
import {
  itemCriticalityEnumValues,
  stockPolicyEnumValues,
  trackingEnumValues,
} from "@/lib/api/schema";
import type { Item, ItemCriticality, StockPolicy, Tracking } from "./api";

const DECIMAL = /^\d+([.,]\d{1,3})?$/;

/** Unités, classification, gestion et traçabilité : création et onglet Général. */
export function classificationFields(t: TFunction) {
  return {
    stock_unit: z.string().min(1, t("validation.required")),
    purchase_unit: z.string(),
    purchase_factor: z.string().trim(),
    criticality: z.enum(itemCriticalityEnumValues as [ItemCriticality, ...ItemCriticality[]]),
    is_strategic: z.boolean(),
    is_consumable: z.boolean(),
    is_repairable: z.boolean(),
    stock_policy: z.enum(stockPolicyEnumValues as [StockPolicy, ...StockPolicy[]]),
    tracking: z.enum(trackingEnumValues as [Tracking, ...Tracking[]]),
    has_expiry: z.boolean(),
    shelf_life_days: z.string().trim().regex(/^\d*$/, t("validation.integer")),
    storage_conditions: z.string(),
    reference_cost: z
      .string()
      .trim()
      .refine((value) => value === "" || DECIMAL.test(value), t("items.amountFormat")),
  };
}

/** Contrôle croisé : avec une unité d'achat, un facteur positif. */
export function checkClassification(t: TFunction) {
  return (values: { purchase_unit: string; purchase_factor: string }, context: z.RefinementCtx) => {
    const factor = Number(values.purchase_factor.replace(",", "."));
    if (values.purchase_unit && (!DECIMAL.test(values.purchase_factor) || factor <= 0)) {
      context.addIssue({
        code: "custom",
        path: ["purchase_factor"],
        message: t("items.factorFormat"),
      });
    }
  };
}

export function classificationSchema(t: TFunction) {
  return z.object(classificationFields(t)).superRefine(checkClassification(t));
}

export type ClassificationValues = z.infer<ReturnType<typeof classificationSchema>>;

export function classificationDefaults(item?: Item): ClassificationValues {
  return {
    stock_unit: item?.stock_unit ?? "",
    purchase_unit: item?.purchase_unit ?? "",
    purchase_factor: item ? String(Number(item.purchase_factor ?? 1)) : "1",
    criticality: item?.criticality ?? "STANDARD",
    is_strategic: item?.is_strategic ?? false,
    is_consumable: item?.is_consumable ?? false,
    is_repairable: item?.is_repairable ?? false,
    stock_policy: item?.stock_policy ?? "STOCKED",
    tracking: item?.tracking ?? "NONE",
    has_expiry: item?.has_expiry ?? false,
    shelf_life_days: item?.shelf_life_days == null ? "" : String(item.shelf_life_days),
    storage_conditions: item?.storage_conditions ?? "",
    reference_cost: item?.reference_cost == null ? "" : String(Number(item.reference_cost)),
  };
}

export function toClassificationBody(values: ClassificationValues) {
  return {
    stock_unit: values.stock_unit,
    purchase_unit: values.purchase_unit || null,
    purchase_factor: values.purchase_unit ? values.purchase_factor.replace(",", ".") : "1",
    criticality: values.criticality,
    is_strategic: values.is_strategic,
    is_consumable: values.is_consumable,
    is_repairable: values.is_repairable,
    stock_policy: values.stock_policy,
    tracking: values.tracking,
    has_expiry: values.has_expiry,
    shelf_life_days:
      values.has_expiry && values.shelf_life_days ? Number(values.shelf_life_days) : null,
    storage_conditions: values.storage_conditions,
    reference_cost: values.reference_cost ? values.reference_cost.replace(",", ".") : null,
  };
}
