import { zodResolver } from "@hookform/resolvers/zod";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useForm, type Resolver } from "react-hook-form";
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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { applyFieldErrors } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useCreateEmployee } from "./api";
import {
  employeeDefaults,
  employeeSchema,
  toEmployeeBody,
  type EmployeeFormValues,
} from "./employee-form-values";
import { EmployeeFields } from "./EmployeeFields";

/** Nouvelle fiche du personnel → ouverture de la fiche. */
export function EmployeeCreateDialog({ onOpenChange }: { onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const [currentSite] = useCurrentSite();
  const sites = (me?.sites ?? []).filter((site) => hasPerm(me, "people.add_employee", site.id));
  const defaultSite =
    currentSite && sites.some((site) => site.id === currentSite)
      ? currentSite
      : sites.length === 1
        ? sites[0].id
        : "";
  const create = useCreateEmployee();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<EmployeeFormValues>({
    resolver: zodResolver(employeeSchema(t)) as Resolver<EmployeeFormValues>,
    defaultValues: employeeDefaults(undefined, defaultSite),
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: EmployeeFormValues) {
    setFormError(null);
    try {
      const created = await create.mutateAsync({
        site: values.site,
        employee_number: values.employee_number,
        ...toEmployeeBody(values),
      });
      toast.success(t("employees.created"));
      onOpenChange(false);
      await navigate({ to: "/employees/$employeeId", params: { employeeId: created.id } });
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{t("employees.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="employee-site" label={t("employees.site")} error={errors.site?.message}>
              <NativeSelect id="employee-site" className="w-full" {...register("site")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {sites.map((site) => (
                  <NativeSelectOption key={site.id} value={site.id}>
                    {site.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="employee-number"
              label={t("employees.number")}
              error={errors.employee_number?.message}
            >
              <Input id="employee-number" {...register("employee_number")} />
            </Field>
          </div>
          <EmployeeFields register={register} control={control} errors={errors} />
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
              {t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
