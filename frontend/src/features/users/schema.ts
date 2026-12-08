import type { TFunction } from "i18next";
import { z } from "zod";
import type { User, UserInput } from "./api";

export const LANGUAGES = ["fr", "en"] as const;

export function makeUserSchema(t: TFunction) {
  return z.object({
    email: z.string().trim().min(1, t("validation.required")).email(t("validation.email")),
    first_name: z
      .string()
      .trim()
      .max(150, t("validation.maxLength", { max: 150 })),
    last_name: z
      .string()
      .trim()
      .max(150, t("validation.maxLength", { max: 150 })),
    language: z.enum(LANGUAGES),
    default_site: z.string(),
  });
}

export type UserFormValues = z.infer<ReturnType<typeof makeUserSchema>>;

export function toFormValues(user?: User): UserFormValues {
  return {
    email: user?.email ?? "",
    first_name: user?.first_name ?? "",
    last_name: user?.last_name ?? "",
    language: user?.language ?? "fr",
    default_site: user?.default_site ?? "",
  };
}

export function toUserInput(values: UserFormValues): UserInput {
  return { ...values, default_site: values.default_site || null };
}
