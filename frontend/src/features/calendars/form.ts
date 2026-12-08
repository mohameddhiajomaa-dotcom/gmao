import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { isApiError } from "@/lib/api/errors";

type Errors = Record<string, string | undefined>;

/** Erreurs de champ de l'API (premier message de chaque champ) et message global. */
export function readErrors(error: unknown): { fields: Errors; message: string | null } {
  if (!isApiError(error)) return { fields: {}, message: null };
  const fields: Errors = {};
  for (const [name, messages] of Object.entries(error.errors ?? {})) {
    if (Array.isArray(messages) && messages.length > 0) fields[name] = String(messages[0]);
  }
  return { fields, message: error.type === "validation_error" ? null : error.detail };
}

export function useSubmit(onDone: () => void) {
  const { t } = useTranslation();
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  async function run(action: () => Promise<unknown>) {
    setErrors({});
    setFormError(null);
    try {
      await action();
      toast.success(t("calendars.saved"));
      onDone();
    } catch (error) {
      const { fields, message } = readErrors(error);
      setErrors(fields);
      setFormError(message ?? (Object.keys(fields).length ? null : t("common.unexpectedError")));
    }
  }
  return { errors, formError, run };
}
