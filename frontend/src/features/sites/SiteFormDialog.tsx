import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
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
import { Field } from "@/components/form/Field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { applyFieldErrors } from "@/lib/api/errors";
import { siteTypeEnumValues } from "@/lib/api/schema";
import { countryOptions, governorateOptions, TUNISIA } from "@/lib/geo";
import { useSaveSite, type Site } from "./api";
import { makeSiteSchema, toFormValues, toSiteInput, type SiteFormValues } from "./schema";

type Props = { open: boolean; onOpenChange: (open: boolean) => void; site?: Site };

export function SiteFormDialog({ open, onOpenChange, site }: Props) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const countries = useMemo(() => countryOptions(language), [language]);
  const governorates = useMemo(() => governorateOptions(language), [language]);
  const schema = useMemo(() => makeSiteSchema(t), [t]);
  const defaults = useMemo(() => toFormValues(site), [site]);
  const form = useForm<SiteFormValues>({ resolver: zodResolver(schema), values: defaults });
  const save = useSaveSite();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;
  const country = useWatch({ control, name: "country" });

  async function onSubmit(values: SiteFormValues) {
    setFormError(null);
    try {
      await save.mutateAsync({ id: site?.id, values: toSiteInput(values) });
      toast.success(t("sites.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{site ? t("sites.editTitle") : t("sites.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid grid-cols-2 gap-4">
            <Field id="site-code" label={t("sites.code")} error={errors.code?.message}>
              <Input id="site-code" {...register("code")} />
            </Field>
            <Field id="site-country" label={t("sites.country")} error={errors.country?.message}>
              <NativeSelect id="site-country" className="w-full" {...register("country")}>
                {countries.map((option) => (
                  <NativeSelectOption key={option.value} value={option.value}>
                    {option.label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <Field id="site-name" label={t("sites.name")} error={errors.name?.message}>
            <Input id="site-name" {...register("name")} />
          </Field>
          <Field id="site-type" label={t("sites.siteType")} error={errors.site_type?.message}>
            <NativeSelect id="site-type" className="w-full" {...register("site_type")}>
              {siteTypeEnumValues.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`sites.siteTypes.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="site-address" label={t("sites.address")} error={errors.address?.message}>
            <Input id="site-address" {...register("address")} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            {country === TUNISIA && (
              <Field
                id="site-governorate"
                label={t("sites.governorate")}
                error={errors.governorate?.message}
              >
                <NativeSelect id="site-governorate" className="w-full" {...register("governorate")}>
                  <NativeSelectOption value="">{t("sites.noGovernorate")}</NativeSelectOption>
                  {governorates.map((option) => (
                    <NativeSelectOption key={option.value} value={option.value}>
                      {option.label}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            )}
            <Field id="site-timezone" label={t("sites.timezone")} error={errors.timezone?.message}>
              <Input id="site-timezone" {...register("timezone")} />
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <Field id="site-latitude" label={t("sites.latitude")} error={errors.latitude?.message}>
              <Input id="site-latitude" inputMode="decimal" {...register("latitude")} />
            </Field>
            <Field
              id="site-longitude"
              label={t("sites.longitude")}
              error={errors.longitude?.message}
            >
              <Input id="site-longitude" inputMode="decimal" {...register("longitude")} />
            </Field>
          </div>
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="is_active"
              render={({ field }) => (
                <Checkbox
                  id="site-active"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
              )}
            />
            <Label htmlFor="site-active">{t("sites.active")}</Label>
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
