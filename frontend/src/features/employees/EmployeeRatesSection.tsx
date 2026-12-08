import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, type Resolver } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { rateFieldsSchema, type RateFieldValues } from "@/features/labor-rates/rate-form";
import { RateFields } from "@/features/labor-rates/RateFields";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatCost, formatDay, toDecimal } from "@/lib/format";
import type { Employee } from "./api";
import {
  useDeleteEmployeeRate,
  useEmployeeRates,
  useSaveEmployeeRate,
  type EmployeeRate,
} from "./sensitive-api";

/** Taux individuels datés (administrateur) ; ils ne valorisent pas les OT (D25). */
export function EmployeeRatesSection({ employee }: { employee: Employee }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const { data: rates = [], isPending } = useEmployeeRates(employee.id);
  const remove = useDeleteEmployeeRate(employee.id);
  const [editing, setEditing] = useState<EmployeeRate | "new" | null>(null);
  const [deleting, setDeleting] = useState<EmployeeRate | null>(null);
  const can = (action: string) => hasPerm(me, `people.${action}_employeerate`, employee.site);

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("laborRates.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">{t("sensitive.rates")}</h2>
          <p className="text-sm text-muted-foreground">{t("sensitive.ratesNote")}</p>
        </div>
        {can("add") && (
          <Button variant="outline" onClick={() => setEditing("new")}>
            {t("sensitive.addRate")}
          </Button>
        )}
      </div>
      {isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : rates.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("sensitive.noRate")}</p>
      ) : (
        <table className="w-full max-w-3xl text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("laborRates.period")}</th>
              <th className="py-1 font-medium">{t("laborRates.cost")}</th>
              <th className="py-1 font-medium">{t("laborRates.source")}</th>
              <th className="py-1 font-medium">{t("laborRates.externalRef")}</th>
              <th className="py-1" />
            </tr>
          </thead>
          <tbody>
            {rates.map((rate) => (
              <tr key={rate.id} className="border-t">
                <td className="py-2">
                  {rate.valid_to
                    ? t("laborRates.fromTo", {
                        from: formatDay(rate.valid_from, language),
                        to: formatDay(rate.valid_to, language),
                      })
                    : t("laborRates.fromOpen", { from: formatDay(rate.valid_from, language) })}{" "}
                  {rate.is_current && <Badge variant="secondary">{t("laborRates.current")}</Badge>}
                </td>
                <td className="py-2 font-mono">{formatCost(rate.hourly_cost, language)}</td>
                <td className="py-2">{t(`laborRates.sources.${rate.source ?? "MANUAL"}`)}</td>
                <td className="py-2">{rate.external_ref}</td>
                <td className="py-2 text-right">
                  {can("change") && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t("laborRates.editPeriod", {
                        date: formatDay(rate.valid_from, language),
                      })}
                      onClick={() => setEditing(rate)}
                    >
                      {t("common.edit")}
                    </Button>
                  )}
                  {can("delete") && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t("laborRates.deletePeriod", {
                        date: formatDay(rate.valid_from, language),
                      })}
                      onClick={() => setDeleting(rate)}
                    >
                      {t("common.delete")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editing && (
        <EmployeeRateDialog
          employee={employee}
          rate={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("laborRates.deleteTitle", {
          date: deleting ? formatDay(deleting.valid_from, language) : "",
        })}
        description={t("laborRates.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </section>
  );
}

function EmployeeRateDialog({
  employee,
  rate,
  onOpenChange,
}: {
  employee: Employee;
  rate?: EmployeeRate;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveEmployeeRate(employee.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<RateFieldValues>({
    resolver: zodResolver(rateFieldsSchema(t)) as Resolver<RateFieldValues>,
    defaultValues: {
      hourly_cost: rate ? rate.hourly_cost.replace(".", ",") : "",
      valid_from: rate?.valid_from ?? "",
      source: rate?.source ?? "MANUAL",
      external_ref: rate?.external_ref ?? "",
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: RateFieldValues) {
    setFormError(null);
    const body = {
      hourly_cost: toDecimal(values.hourly_cost),
      source: values.source,
      external_ref: values.external_ref,
    };
    try {
      await save.mutateAsync({
        rateId: rate?.id,
        body: rate ? body : { ...body, valid_from: values.valid_from },
      });
      toast.success(t("laborRates.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>
            {t(rate ? "sensitive.editRateTitle" : "sensitive.newRateTitle", {
              name: employee.full_name,
            })}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <RateFields
            idPrefix="employee-rate"
            register={register}
            errors={errors}
            dateLocked={Boolean(rate)}
          />
          {formError && (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {rate ? t("common.save") : t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
