import type { TFunction } from "i18next";
import { z } from "zod";
import { rateSourceEnumValues } from "@/lib/api/schema";
import type { RateSource } from "./api";

/** Coût, date d'effet, source et référence : communs au coût standard et au taux individuel. */
export function rateFieldsSchema(t: TFunction) {
  const required = t("validation.required");
  return z.object({
    hourly_cost: z
      .string()
      .trim()
      .min(1, required)
      .regex(/^\d+([.,]\d{1,3})?$/, t("laborRates.costFormat"))
      .refine((value) => Number(value.replace(",", ".")) > 0, t("laborRates.costPositive")),
    valid_from: z.string().min(1, required),
    source: z.enum(rateSourceEnumValues as [RateSource, ...RateSource[]]),
    external_ref: z
      .string()
      .trim()
      .max(50, t("validation.maxLength", { max: 50 })),
  });
}

export type RateFieldValues = z.infer<ReturnType<typeof rateFieldsSchema>>;
