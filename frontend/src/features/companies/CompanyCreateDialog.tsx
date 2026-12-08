import { zodResolver } from "@hookform/resolvers/zod";
import { useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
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
import { companyTypeEnumValues, countryEnumValues } from "@/lib/api/schema";
import { applyFieldErrors } from "@/lib/api/errors";
import { countryOptions, TUNISIA } from "@/lib/geo";
import { useCreateCompany } from "./api";
import { TypeCheckboxes } from "./TypeCheckboxes";

type Props = { open: boolean; onOpenChange: (open: boolean) => void };

export function CompanyCreateDialog({ open, onOpenChange }: Props) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const create = useCreateCompany();
  const language = i18n.resolvedLanguage ?? "fr";
  const countries = useMemo(() => countryOptions(language), [language]);
  const schema = useMemo(
    () =>
      z.object({
        name: z.string().trim().min(1, t("validation.required")).max(200),
        types: z.array(z.enum(companyTypeEnumValues)).min(1, t("companies.typesRequired")),
        country: z.enum(countryEnumValues),
        code: z.string().trim().max(30),
      }),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", types: [], country: TUNISIA, code: "" },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    try {
      const { code, ...rest } = values;
      const company = await create.mutateAsync(code ? { ...rest, code: code.toUpperCase() } : rest);
      toast.success(t("companies.created", { code: company.code }));
      onOpenChange(false);
      form.reset();
      await navigate({ to: "/companies/$companyId", params: { companyId: company.id } });
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("companies.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field id="company-name" label={t("companies.name")} error={errors.name?.message}>
            <Input id="company-name" {...register("name")} />
          </Field>
          <div className="grid gap-2">
            <span className="text-sm font-medium">{t("companies.typesLabel")}</span>
            <Controller
              control={control}
              name="types"
              render={({ field }) => (
                <TypeCheckboxes
                  idPrefix="create-type"
                  value={field.value}
                  onChange={field.onChange}
                />
              )}
            />
            {errors.types && <p className="text-sm text-destructive">{errors.types.message}</p>}
          </div>
          <div className="grid grid-cols-2 gap-4">
            <Field
              id="company-country"
              label={t("companies.country")}
              error={errors.country?.message}
            >
              <NativeSelect id="company-country" className="w-full" {...register("country")}>
                {countries.map((option) => (
                  <NativeSelectOption key={option.value} value={option.value}>
                    {option.label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="company-code"
              label={t("companies.code")}
              hint={t("companies.codeHint")}
              error={errors.code?.message}
            >
              <Input id="company-code" {...register("code")} />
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
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
