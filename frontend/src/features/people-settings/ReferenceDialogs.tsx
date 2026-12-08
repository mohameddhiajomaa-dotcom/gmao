import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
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
import { useEmployeeOptions } from "@/features/employees/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { employeeCategoryEnumValues } from "@/lib/api/schema";
import { useMe } from "@/lib/auth/session";
import {
  useDepartments,
  useSaveDepartment,
  useSaveJobTitle,
  useSaveTrade,
  type Department,
  type EmployeeCategory,
  type JobTitle,
  type Trade,
} from "./api";

function codeName(t: TFunction) {
  const required = t("validation.required");
  return {
    code: z
      .string()
      .trim()
      .min(1, required)
      .max(20, t("validation.maxLength", { max: 20 })),
    name: z
      .string()
      .trim()
      .min(1, required)
      .max(150, t("validation.maxLength", { max: 150 })),
  };
}

function DialogShell({
  title,
  onOpenChange,
  children,
}: {
  title: string;
  onOpenChange: (open: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}

function Footer({ onCancel, busy }: { onCancel: () => void; busy: boolean }) {
  const { t } = useTranslation();
  return (
    <DialogFooter>
      <Button type="button" variant="outline" onClick={onCancel}>
        {t("common.cancel")}
      </Button>
      <Button type="submit" disabled={busy}>
        {t("common.save")}
      </Button>
    </DialogFooter>
  );
}

const departmentSchema = (t: TFunction) =>
  z.object({ ...codeName(t), parent: z.string(), site: z.string(), head: z.string() });
type DepartmentValues = z.infer<ReturnType<typeof departmentSchema>>;

/** Service : code, nom, service parent, site (vide : commun), responsable. */
export function DepartmentDialog({
  department,
  onOpenChange,
}: {
  department?: Department;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const { data: departments = [] } = useDepartments();
  const { data: people = [] } = useEmployeeOptions();
  const save = useSaveDepartment();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<DepartmentValues>({
    resolver: zodResolver(departmentSchema(t)),
    defaultValues: {
      code: department?.code ?? "",
      name: department?.name ?? "",
      parent: department?.parent ?? "",
      site: department?.site ?? "",
      head: department?.head ?? "",
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: DepartmentValues) {
    setFormError(null);
    try {
      await save.mutateAsync({
        id: department?.id,
        body: {
          code: values.code,
          name: values.name,
          parent: values.parent || null,
          site: values.site || null,
          head: values.head || null,
        },
      });
      toast.success(t("peopleSettings.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <DialogShell
      title={department ? t("peopleSettings.editDepartment") : t("peopleSettings.newDepartment")}
      onOpenChange={onOpenChange}
    >
      <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
        <div className="grid grid-cols-[1fr_2fr] gap-4">
          <Field id="department-code" label={t("peopleSettings.code")} error={errors.code?.message}>
            <Input id="department-code" {...register("code")} />
          </Field>
          <Field id="department-name" label={t("peopleSettings.name")} error={errors.name?.message}>
            <Input id="department-name" {...register("name")} />
          </Field>
        </div>
        <Field
          id="department-parent"
          label={t("peopleSettings.parent")}
          error={errors.parent?.message}
        >
          <NativeSelect id="department-parent" className="w-full" {...register("parent")}>
            <NativeSelectOption value="">—</NativeSelectOption>
            {departments
              .filter((option) => option.id !== department?.id)
              .map((option) => (
                <NativeSelectOption key={option.id} value={option.id}>
                  {`${option.code} · ${option.name}`}
                </NativeSelectOption>
              ))}
          </NativeSelect>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="department-site" label={t("peopleSettings.site")} error={errors.site?.message}>
            <NativeSelect id="department-site" className="w-full" {...register("site")}>
              <NativeSelectOption value="">{t("peopleSettings.allSites")}</NativeSelectOption>
              {(me?.sites ?? []).map((site) => (
                <NativeSelectOption key={site.id} value={site.id}>
                  {site.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="department-head" label={t("peopleSettings.head")} error={errors.head?.message}>
            <NativeSelect id="department-head" className="w-full" {...register("head")}>
              <NativeSelectOption value="">—</NativeSelectOption>
              {people.map((person) => (
                <NativeSelectOption key={person.id} value={person.id}>
                  {person.full_name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        </div>
        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Footer onCancel={() => onOpenChange(false)} busy={isSubmitting} />
      </form>
    </DialogShell>
  );
}

const jobTitleSchema = (t: TFunction) =>
  z.object({
    ...codeName(t),
    default_category: z.enum(
      employeeCategoryEnumValues as [EmployeeCategory, ...EmployeeCategory[]],
    ),
  });
type JobTitleValues = z.infer<ReturnType<typeof jobTitleSchema>>;

export function JobTitleDialog({
  jobTitle,
  onOpenChange,
}: {
  jobTitle?: JobTitle;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveJobTitle();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<JobTitleValues>({
    resolver: zodResolver(jobTitleSchema(t)),
    defaultValues: {
      code: jobTitle?.code ?? "",
      name: jobTitle?.name ?? "",
      default_category: jobTitle?.default_category ?? "TECHNICIAN",
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: JobTitleValues) {
    setFormError(null);
    try {
      await save.mutateAsync({ id: jobTitle?.id, body: values });
      toast.success(t("peopleSettings.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <DialogShell
      title={jobTitle ? t("peopleSettings.editJobTitle") : t("peopleSettings.newJobTitle")}
      onOpenChange={onOpenChange}
    >
      <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
        <div className="grid grid-cols-[1fr_2fr] gap-4">
          <Field id="job-title-code" label={t("peopleSettings.code")} error={errors.code?.message}>
            <Input id="job-title-code" {...register("code")} />
          </Field>
          <Field id="job-title-name" label={t("peopleSettings.name")} error={errors.name?.message}>
            <Input id="job-title-name" {...register("name")} />
          </Field>
        </div>
        <Field id="job-title-category" label={t("peopleSettings.defaultCategory")}>
          <NativeSelect
            id="job-title-category"
            className="w-full"
            {...register("default_category")}
          >
            {employeeCategoryEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`employees.categories.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Footer onCancel={() => onOpenChange(false)} busy={isSubmitting} />
      </form>
    </DialogShell>
  );
}

const tradeSchema = (t: TFunction) => z.object(codeName(t));
type TradeValues = z.infer<ReturnType<typeof tradeSchema>>;

export function TradeDialog({
  trade,
  onOpenChange,
}: {
  trade?: Trade;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveTrade();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<TradeValues>({
    resolver: zodResolver(tradeSchema(t)),
    defaultValues: { code: trade?.code ?? "", name: trade?.name ?? "" },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: TradeValues) {
    setFormError(null);
    try {
      await save.mutateAsync({ id: trade?.id, body: values });
      toast.success(t("peopleSettings.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <DialogShell
      title={trade ? t("peopleSettings.editTrade") : t("peopleSettings.newTrade")}
      onOpenChange={onOpenChange}
    >
      <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
        <div className="grid grid-cols-[1fr_2fr] gap-4">
          <Field id="trade-code" label={t("peopleSettings.code")} error={errors.code?.message}>
            <Input id="trade-code" {...register("code")} />
          </Field>
          <Field id="trade-name" label={t("peopleSettings.name")} error={errors.name?.message}>
            <Input id="trade-name" {...register("name")} />
          </Field>
        </div>
        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Footer onCancel={() => onOpenChange(false)} busy={isSubmitting} />
      </form>
    </DialogShell>
  );
}
