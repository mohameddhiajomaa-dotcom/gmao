import type { TFunction } from "i18next";
import type { AssetClass, AssetClassAttribute } from "@/features/asset-classes/api";

/** Valeur d'un attribut dans un formulaire : texte saisi, ou case cochée (oui / non). */
export type AttributeFormValue = string | boolean;
export type AttributeFormValues = Record<string, AttributeFormValue>;

/** Attributs hérités des familles parentes, puis ceux de la famille. */
export function effectiveAttributes(assetClass: AssetClass | undefined): AssetClassAttribute[] {
  if (!assetClass) return [];
  return [...assetClass.inherited_attributes, ...assetClass.attributes];
}

export function toAttributeFormValues(
  attributes: AssetClassAttribute[],
  values: Record<string, unknown> | undefined,
): AttributeFormValues {
  return Object.fromEntries(
    attributes.map((attribute) => {
      const value = values?.[attribute.code];
      if (attribute.data_type === "BOOL") return [attribute.code, value === true];
      return [attribute.code, value === undefined || value === null ? "" : String(value)];
    }),
  );
}

/** Valeurs envoyées à l'API : nombres convertis, champs vides retirés. */
export function toAttributePayload(
  attributes: AssetClassAttribute[],
  values: AttributeFormValues | undefined,
): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  for (const attribute of attributes) {
    const value = values?.[attribute.code];
    if (attribute.data_type === "BOOL") {
      payload[attribute.code] = value === true;
    } else if (typeof value === "string" && value.trim() !== "") {
      payload[attribute.code] =
        attribute.data_type === "NUMBER" ? Number(value.replace(",", ".")) : value.trim();
    }
  }
  return payload;
}

/** Erreurs de saisie des attributs (obligatoire, nombre), par code. */
export function attributeErrors(
  attributes: AssetClassAttribute[],
  values: AttributeFormValues | undefined,
  t: TFunction,
): [string, string][] {
  const errors: [string, string][] = [];
  for (const attribute of attributes) {
    const value = values?.[attribute.code];
    const empty = typeof value !== "string" || value.trim() === "";
    if (attribute.data_type === "BOOL") continue;
    if (empty && attribute.required) {
      errors.push([attribute.code, t("validation.required")]);
    } else if (
      !empty &&
      attribute.data_type === "NUMBER" &&
      Number.isNaN(Number((value as string).replace(",", ".")))
    ) {
      errors.push([attribute.code, t("assets.numberExpected")]);
    }
  }
  return errors;
}
