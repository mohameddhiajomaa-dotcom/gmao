import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/features/purchasing/messages";
import { api } from "@/lib/api/client";
import { downloadFile } from "@/lib/api/files";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import type { Employee } from "./api";

/** Données personnelles (lot 24.3, SPEC 9.12) : export JSON et anonymisation (RH, admin). */
export function PrivacySection({ employee }: { employee: Employee }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const canExport = hasPerm(me, "people.export_employee_data", employee.site);
  const canAnonymize = hasPerm(me, "people.anonymize_employee", employee.site);
  const [open, setOpen] = useState(false);
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState<string | null>(null);
  const anonymize = useMutation({
    mutationFn: async () => {
      const { data, error: failure } = await api.POST("/api/v1/employees/{id}/anonymize/", {
        params: { path: { id: employee.id } },
        body: { confirmation },
      });
      if (failure || !data) throw failure ?? new Error("Anonymisation refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });
  if (!canExport && !canAnonymize) return null;
  if (employee.anonymized_at) {
    return (
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("privacy.title")}</h2>
        <p className="text-sm text-muted-foreground">{t("privacy.done")}</p>
      </section>
    );
  }
  const inactive = employee.status === "INACTIVE";
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("privacy.title")}</h2>
      <p className="text-sm text-muted-foreground">{t("privacy.help")}</p>
      <div className="flex flex-wrap gap-2">
        {canExport && (
          <Button
            variant="outline"
            onClick={() =>
              void downloadFile(
                `/api/v1/employees/${employee.id}/export/`,
                `donnees-${employee.employee_number}.json`,
              ).catch(() => toast.error(t("common.unexpectedError")))
            }
          >
            {t("privacy.export")}
          </Button>
        )}
        {canAnonymize && (
          <Button variant="destructive" disabled={!inactive} onClick={() => setOpen(true)}>
            {t("privacy.anonymize")}
          </Button>
        )}
      </div>
      {canAnonymize && !inactive && (
        <p className="text-xs text-muted-foreground">{t("privacy.deactivateFirst")}</p>
      )}
      {open && (
        <Dialog open onOpenChange={(value) => !value && setOpen(false)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t("privacy.confirmTitle", { name: employee.full_name })}</DialogTitle>
            </DialogHeader>
            <p className="text-sm">{t("privacy.confirmText")}</p>
            <Field
              id="anonymize-confirmation"
              label={t("privacy.retype", { number: employee.employee_number })}
            >
              <Input
                id="anonymize-confirmation"
                value={confirmation}
                onChange={(event) => setConfirmation(event.target.value)}
              />
            </Field>
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <DialogFooter>
              <Button variant="outline" onClick={() => setOpen(false)}>
                {t("common.cancel")}
              </Button>
              <Button
                variant="destructive"
                disabled={confirmation.trim() !== employee.employee_number}
                onClick={() => {
                  setError(null);
                  anonymize
                    .mutateAsync()
                    .then(() => {
                      toast.success(t("privacy.anonymized"));
                      setOpen(false);
                    })
                    .catch((failure: unknown) =>
                      setError(errorMessage(failure, t("common.unexpectedError"))),
                    );
                }}
              >
                {t("privacy.anonymizeConfirm")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </section>
  );
}
