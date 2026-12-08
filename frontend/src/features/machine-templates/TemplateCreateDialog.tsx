import { zodResolver } from "@hookform/resolvers/zod";
import { useNavigate } from "@tanstack/react-router";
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
import { useAssetClasses } from "@/features/asset-classes/api";
import { useCompanyOptions } from "@/features/companies/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { useCreateTemplate } from "./api";

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z.object({
    code: z
      .string()
      .trim()
      .min(1, required)
      .max(40, t("validation.maxLength", { max: 40 })),
    name: z
      .string()
      .trim()
      .min(1, required)
      .max(200, t("validation.maxLength", { max: 200 })),
    asset_class: z.string().min(1, required),
    manufacturer: z.string(),
    model: z.string(),
  });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

/** Nouveau modèle (brouillon, version 1) : l'éditeur s'ouvre ensuite pour son arbre. */
export function TemplateCreateDialog({ onOpenChange }: { onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const create = useCreateTemplate();
  const { data: families = [] } = useAssetClasses("MACHINE_FAMILY");
  const { data: builders = [] } = useCompanyOptions("MACHINE_BUILDER");
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: { code: "", name: "", asset_class: "", manufacturer: "", model: "" },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      const created = await create.mutateAsync({
        code: values.code,
        name: values.name,
        asset_class: values.asset_class,
        manufacturer: values.manufacturer || null,
        model: values.model,
      });
      toast.success(t("templates.created"));
      onOpenChange(false);
      await navigate({ to: "/machine-templates/$templateId", params: { templateId: created.id } });
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("templates.new")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid grid-cols-[1fr_2fr] gap-4">
            <Field id="template-code" label={t("templates.code")} error={errors.code?.message}>
              <Input id="template-code" {...register("code")} />
            </Field>
            <Field id="template-name" label={t("templates.name")} error={errors.name?.message}>
              <Input id="template-name" {...register("name")} />
            </Field>
          </div>
          <Field
            id="template-family"
            label={t("templates.family")}
            error={errors.asset_class?.message}
          >
            <NativeSelect id="template-family" className="w-full" {...register("asset_class")}>
              <NativeSelectOption value="">—</NativeSelectOption>
              {families.map((family) => (
                <NativeSelectOption key={family.id} value={family.id}>
                  {family.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field id="template-manufacturer" label={t("templates.manufacturer")}>
              <NativeSelect
                id="template-manufacturer"
                className="w-full"
                {...register("manufacturer")}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {builders.map((company) => (
                  <NativeSelectOption key={company.id} value={company.id}>
                    {company.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="template-model" label={t("templates.model")}>
              <Input id="template-model" {...register("model")} />
            </Field>
          </div>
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
