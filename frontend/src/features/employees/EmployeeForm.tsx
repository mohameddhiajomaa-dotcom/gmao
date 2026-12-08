import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, type Resolver } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { applyFieldErrors } from "@/lib/api/errors";
import { useUpdateEmployee, type Employee } from "./api";
import { CostSummary } from "./CostSummary";
import {
  employeeDefaults,
  employeeSchema,
  toEmployeeBody,
  type EmployeeFormValues,
} from "./employee-form-values";
import { EmployeeFields } from "./EmployeeFields";

/** Onglet Général : lecture seule sans `people.change_employee` sur le site. */
export function EmployeeForm({ employee, canEdit }: { employee: Employee; canEdit: boolean }) {
  const { t } = useTranslation();
  const update = useUpdateEmployee(employee.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<EmployeeFormValues>({
    resolver: zodResolver(employeeSchema(t)) as Resolver<EmployeeFormValues>,
    defaultValues: employeeDefaults(employee),
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: EmployeeFormValues) {
    setFormError(null);
    try {
      await update.mutateAsync(toEmployeeBody(values, { editing: true }));
      toast.success(t("employees.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid max-w-5xl gap-4">
      <CostSummary employee={employee} />
      <EmployeeFields
        register={register}
        control={control}
        errors={errors}
        employeeId={employee.id}
        disabled={!canEdit}
      />
      {formError && (
        <p role="alert" className="text-sm text-destructive">
          {formError}
        </p>
      )}
      {canEdit && (
        <div>
          <Button type="submit" disabled={isSubmitting}>
            {t("common.save")}
          </Button>
        </div>
      )}
    </form>
  );
}
