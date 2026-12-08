import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { applyFieldErrors } from "@/lib/api/errors";
import { useSaveLookup, type LookupDomain, type LookupInput, type LookupValue } from "./api";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  domain: LookupDomain;
  value?: LookupValue;
};

export function LookupFormDialog({ open, onOpenChange, domain, value }: Props) {
  const { t } = useTranslation();
  const schema = useMemo(
    () =>
      z.object({
        code: z
          .string()
          .trim()
          .regex(/^[A-Za-z0-9_]{1,30}$/, t("validation.lookupCode")),
        label_fr: z.string().trim().min(1, t("validation.required")).max(100),
        label_en: z.string().trim().max(100),
        system_category: z.string(),
        rank: z.string().regex(/^\d{0,4}$/, t("validation.integer")),
        color: z.string().regex(/^(#[0-9a-fA-F]{6})?$/, t("validation.color")),
        is_active: z.boolean(),
      }),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const defaults = useMemo<Values>(
    () => ({
      code: value?.code ?? "",
      label_fr: value?.label_fr ?? "",
      label_en: value?.label_en ?? "",
      system_category: value?.system_category ?? "",
      rank: String(value?.rank ?? 0),
      color: value?.color ?? "",
      is_active: value?.is_active ?? true,
    }),
    [value],
  );
  const form = useForm<Values>({ resolver: zodResolver(schema), values: defaults });
  const save = useSaveLookup();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    const body: LookupInput = {
      ...values,
      domain: domain.code as LookupInput["domain"],
      code: values.code.toUpperCase(),
      rank: Number(values.rank || 0),
    };
    try {
      await save.mutateAsync({ id: value?.id, values: body });
      toast.success(t("lookups.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {value ? t("lookups.editTitle") : t("lookups.createTitle")} — {domain.label}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid grid-cols-2 gap-4">
            <Field id="lookup-code" label={t("lookups.code")} error={errors.code?.message}>
              <Input id="lookup-code" {...register("code")} />
            </Field>
            <Field id="lookup-rank" label={t("lookups.rank")} error={errors.rank?.message}>
              <Input id="lookup-rank" inputMode="numeric" {...register("rank")} />
            </Field>
          </div>
          <Field id="lookup-label-fr" label={t("lookups.labelFr")} error={errors.label_fr?.message}>
            <Input id="lookup-label-fr" {...register("label_fr")} />
          </Field>
          <Field id="lookup-label-en" label={t("lookups.labelEn")} error={errors.label_en?.message}>
            <Input id="lookup-label-en" {...register("label_en")} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field
              id="lookup-category"
              label={t("lookups.category")}
              error={errors.system_category?.message}
            >
              <NativeSelect
                id="lookup-category"
                className="w-full"
                disabled={Boolean(value)}
                {...register("system_category")}
              >
                <NativeSelectOption value="">{t("lookups.noCategory")}</NativeSelectOption>
                {domain.categories.map((category) => (
                  <NativeSelectOption key={category.code} value={category.code}>
                    {category.label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="lookup-color" label={t("lookups.color")} error={errors.color?.message}>
              <Input id="lookup-color" placeholder="#RRGGBB" {...register("color")} />
            </Field>
          </div>
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="is_active"
              render={({ field }) => (
                <Checkbox
                  id="lookup-active"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
              )}
            />
            <Label htmlFor="lookup-active">{t("lookups.active")}</Label>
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
