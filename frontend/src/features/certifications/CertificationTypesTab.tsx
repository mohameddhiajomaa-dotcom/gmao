import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import { usePermission } from "@/lib/auth/permissions";
import { useCertificationTypes, useControlMode, useDefaultTypes, useSetControlMode } from "./api";

/** Paramètres du personnel › Habilitations : types et mode de contrôle de la règle 13. */
export function CertificationTypesTab() {
  const { t } = useTranslation();
  const { data: types = [] } = useCertificationTypes();
  const { data: control } = useControlMode();
  const defaults = useDefaultTypes();
  const setMode = useSetControlMode();
  const canEdit = usePermission("people.change_certificationtype");

  async function run(action: () => Promise<unknown>) {
    try {
      await action();
      toast.success(t("certifications.saved"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm">{t("certifications.controlMode")}</span>
        <NativeSelect
          aria-label={t("certifications.controlMode")}
          value={control?.mode ?? "BLOCK"}
          disabled={!canEdit}
          onChange={(event) =>
            void run(() => setMode.mutateAsync(event.target.value as "BLOCK" | "WARN"))
          }
        >
          <NativeSelectOption value="BLOCK">{t("certifications.modes.BLOCK")}</NativeSelectOption>
          <NativeSelectOption value="WARN">{t("certifications.modes.WARN")}</NativeSelectOption>
        </NativeSelect>
        {canEdit && (
          <Button variant="outline" onClick={() => void run(() => defaults.mutateAsync())}>
            {t("certifications.createDefaults")}
          </Button>
        )}
      </div>
      <table aria-label={t("certifications.types")} className="w-full max-w-4xl text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="p-2 font-normal">{t("certifications.code")}</th>
            <th className="p-2 font-normal">{t("certifications.name")}</th>
            <th className="p-2 font-normal">{t("certifications.reference")}</th>
            <th className="p-2 font-normal">{t("certifications.validity")}</th>
          </tr>
        </thead>
        <tbody>
          {types.map((row) => (
            <tr key={row.id} className="border-b last:border-0">
              <td className="p-2 font-mono">{row.code}</td>
              <td className="p-2">{row.name}</td>
              <td className="p-2">{row.standard_ref || "—"}</td>
              <td className="p-2">
                {row.validity_months
                  ? t("certifications.months", { count: row.validity_months })
                  : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
