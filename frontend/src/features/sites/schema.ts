import type { TFunction } from "i18next";
import { z } from "zod";
import { countryEnumValues, governorateEnumValues, siteTypeEnumValues } from "@/lib/api/schema";
import { TUNISIA } from "@/lib/geo";
import type { Site, SiteInput } from "./api";

const inRange = (min: number, max: number) => (value: string) => {
  if (value.trim() === "") return true;
  const number = Number(value);
  return !Number.isNaN(number) && number >= min && number <= max;
};

export function makeSiteSchema(t: TFunction) {
  return z.object({
    code: z
      .string()
      .trim()
      .min(1, t("validation.required"))
      .max(30, t("validation.maxLength", { max: 30 }))
      .regex(/^[A-Za-z0-9][A-Za-z0-9_-]*$/, t("validation.siteCode")),
    name: z
      .string()
      .trim()
      .min(1, t("validation.required"))
      .max(200, t("validation.maxLength", { max: 200 })),
    address: z.string(),
    site_type: z.enum(siteTypeEnumValues),
    country: z.enum(countryEnumValues, t("validation.required")),
    governorate: z.union([z.enum(governorateEnumValues), z.literal("")]),
    timezone: z.string().trim().min(1, t("validation.required")),
    latitude: z.string().refine(inRange(-90, 90), { message: t("validation.latitude") }),
    longitude: z.string().refine(inRange(-180, 180), { message: t("validation.longitude") }),
    is_active: z.boolean(),
  });
}

export type SiteFormValues = z.infer<ReturnType<typeof makeSiteSchema>>;

export function toFormValues(site?: Site): SiteFormValues {
  return {
    code: site?.code ?? "",
    name: site?.name ?? "",
    address: site?.address ?? "",
    site_type: site?.site_type ?? "PLANT",
    country: site?.country ?? TUNISIA,
    governorate: site?.governorate ?? "",
    timezone: site?.timezone ?? "Africa/Tunis",
    latitude: site?.latitude ?? "",
    longitude: site?.longitude ?? "",
    is_active: site?.is_active ?? true,
  };
}

export function toSiteInput(values: SiteFormValues): SiteInput {
  return {
    ...values,
    code: values.code.toUpperCase(),
    // Le gouvernorat ne s'applique qu'en Tunisie (règle aussi vérifiée par l'API).
    governorate: values.country === TUNISIA ? values.governorate : "",
    latitude: values.latitude.trim() === "" ? null : values.latitude.trim(),
    longitude: values.longitude.trim() === "" ? null : values.longitude.trim(),
  };
}
