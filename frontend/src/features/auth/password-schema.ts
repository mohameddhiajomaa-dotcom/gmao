import type { TFunction } from "i18next";
import { z } from "zod";

/** Nouveau mot de passe saisi deux fois ; les règles de robustesse sont vérifiées par l'API. */
export function makeNewPasswordSchema(t: TFunction) {
  return z
    .object({
      new_password: z.string().min(1, t("validation.required")),
      confirmation: z.string().min(1, t("validation.required")),
    })
    .refine((values) => values.new_password === values.confirmation, {
      message: t("password.mismatch"),
      path: ["confirmation"],
    });
}
