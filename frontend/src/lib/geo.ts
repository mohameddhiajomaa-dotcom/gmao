import { countryEnumValues, governorateEnumValues, type components } from "@/lib/api/schema";

export type CountryCode = components["schemas"]["CountryEnum"];
export type GovernorateCode = components["schemas"]["GovernorateEnum"];
export type Option<T extends string> = { value: T; label: string };

export const TUNISIA = "TN" satisfies CountryCode;

// Noms propres, identiques en français et en anglais (comme côté serveur).
const GOVERNORATE_NAMES: Record<GovernorateCode, string> = {
  "TN-11": "Tunis",
  "TN-12": "Ariana",
  "TN-13": "Ben Arous",
  "TN-14": "La Manouba",
  "TN-21": "Nabeul",
  "TN-22": "Zaghouan",
  "TN-23": "Bizerte",
  "TN-31": "Béja",
  "TN-32": "Jendouba",
  "TN-33": "Le Kef",
  "TN-34": "Siliana",
  "TN-41": "Kairouan",
  "TN-42": "Kasserine",
  "TN-43": "Sidi Bouzid",
  "TN-51": "Sousse",
  "TN-52": "Monastir",
  "TN-53": "Mahdia",
  "TN-61": "Sfax",
  "TN-71": "Gafsa",
  "TN-72": "Tozeur",
  "TN-73": "Kébili",
  "TN-81": "Gabès",
  "TN-82": "Médenine",
  "TN-83": "Tataouine",
};

/** Nom du pays dans la langue demandée (« TN » → « Tunisie »), ou le code si inconnu. */
export function countryName(code: string, language: string): string {
  try {
    return new Intl.DisplayNames([language], { type: "region" }).of(code) ?? code;
  } catch {
    return code;
  }
}

export function governorateName(code: string): string {
  return GOVERNORATE_NAMES[code as GovernorateCode] ?? code;
}

function sortByLabel<T extends string>(options: Option<T>[], language: string): Option<T>[] {
  const collator = new Intl.Collator(language);
  return options.sort((a, b) => collator.compare(a.label, b.label));
}

/** Pays acceptés par l'API (liste générée depuis le schéma OpenAPI). */
export function countryOptions(language: string): Option<CountryCode>[] {
  const options = countryEnumValues.map((code) => ({
    value: code,
    label: countryName(code, language),
  }));
  return sortByLabel(options, language);
}

export function governorateOptions(language: string): Option<GovernorateCode>[] {
  const options = governorateEnumValues.map((code) => ({
    value: code,
    label: GOVERNORATE_NAMES[code],
  }));
  return sortByLabel(options, language);
}
