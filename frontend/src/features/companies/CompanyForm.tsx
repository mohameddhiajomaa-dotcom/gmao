import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { companyTypeEnumValues, countryEnumValues, incotermEnumValues } from "@/lib/api/schema";
import { applyFieldErrors } from "@/lib/api/errors";
import { countryOptions } from "@/lib/geo";
import { useUpdateCompany, type Company, type CompanyInput } from "./api";
import { TypeCheckboxes } from "./TypeCheckboxes";

const DECIMAL = /^(\d{1,11}([.,]\d{1,3})?)?$/;
const DAYS = /^\d{1,4}$/;

type Props = { company: Company; readOnly: boolean };

/** Onglet « Général » de la fiche d'un tiers. */
export function CompanyForm({ company, readOnly }: Props) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const countries = useMemo(() => countryOptions(language), [language]);
  const update = useUpdateCompany(company.id);
  const schema = useMemo(() => {
    const days = z.string().regex(DAYS, t("validation.integer"));
    const amount = z.string().regex(DECIMAL, t("validation.amount"));
    return z.object({
      code: z.string().trim().min(1, t("validation.required")).max(30),
      name: z.string().trim().min(1, t("validation.required")).max(200),
      types: z.array(z.enum(companyTypeEnumValues)).min(1, t("companies.typesRequired")),
      tax_id: z.string().trim().max(50),
      country: z.enum(countryEnumValues),
      address: z.string(),
      phone: z.string().trim().max(30),
      email: z.union([z.literal(""), z.string().trim().email(t("validation.email"))]),
      website: z.string().trim().max(200),
      payment_terms: z.string().trim().max(100),
      currency: z
        .string()
        .trim()
        .regex(/^[A-Za-z]{3}$/, t("validation.currency")),
      incoterm: z.union([z.literal(""), z.enum(incotermEnumValues)]),
      min_order_amount: amount,
      shipping_fee: amount,
      manufacturing_days: days,
      transport_days: days,
      customs_days: days,
    });
  }, [t]);
  type Values = z.infer<typeof schema>;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      code: company.code,
      name: company.name,
      types: company.types,
      tax_id: company.tax_id ?? "",
      country: company.country ?? "TN",
      address: company.address ?? "",
      phone: company.phone ?? "",
      email: company.email ?? "",
      website: company.website ?? "",
      payment_terms: company.payment_terms ?? "",
      currency: company.currency ?? "TND",
      incoterm: company.incoterm ?? "",
      min_order_amount: company.min_order_amount ?? "",
      shipping_fee: company.shipping_fee ?? "",
      manufacturing_days: String(company.manufacturing_days ?? 0),
      transport_days: String(company.transport_days ?? 0),
      customs_days: String(company.customs_days ?? 0),
    },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    // Montants transmis en texte décimal (Decimal côté API), jamais convertis en nombre.
    const decimal = (value: string) => (value ? value.replace(",", ".") : null);
    const body: Partial<CompanyInput> = {
      ...values,
      code: values.code.toUpperCase(),
      currency: values.currency.toUpperCase(),
      min_order_amount: decimal(values.min_order_amount),
      shipping_fee: decimal(values.shipping_fee),
      manufacturing_days: Number(values.manufacturing_days),
      transport_days: Number(values.transport_days),
      customs_days: Number(values.customs_days),
    };
    try {
      await update.mutateAsync(body);
      toast.success(t("companies.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  const text = (name: keyof Values, label: string, props: object = {}) => (
    <Field id={`company-${name}`} label={label} error={errors[name]?.message as string}>
      <Input id={`company-${name}`} {...props} {...register(name)} />
    </Field>
  );

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-6">
      <fieldset disabled={readOnly} className="grid gap-4">
        <div className="grid grid-cols-3 gap-4">
          {text("code", t("companies.code"))}
          <div className="col-span-2">{text("name", t("companies.name"))}</div>
        </div>
        <div className="grid gap-2">
          <span className="text-sm font-medium">{t("companies.typesLabel")}</span>
          <Controller
            control={control}
            name="types"
            render={({ field }) => (
              <TypeCheckboxes
                idPrefix="edit-type"
                value={field.value}
                onChange={field.onChange}
                disabled={readOnly}
              />
            )}
          />
          {errors.types && <p className="text-sm text-destructive">{errors.types.message}</p>}
        </div>
        <div className="grid grid-cols-2 gap-4">
          {text("tax_id", t("companies.taxId"))}
          <Field id="company-country" label={t("companies.country")}>
            <NativeSelect id="company-country" className="w-full" {...register("country")}>
              {countries.map((option) => (
                <NativeSelectOption key={option.value} value={option.value}>
                  {option.label}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        </div>
        <Field id="company-address" label={t("companies.address")}>
          <Textarea id="company-address" rows={2} {...register("address")} />
        </Field>
        <div className="grid grid-cols-3 gap-4">
          {text("phone", t("companies.phone"))}
          {text("email", t("companies.email"), { type: "email" })}
          {text("website", t("companies.website"))}
        </div>
      </fieldset>
      <fieldset disabled={readOnly} className="grid gap-4">
        <legend className="mb-2 text-sm font-semibold">{t("companies.commercialTerms")}</legend>
        <div className="grid grid-cols-3 gap-4">
          {text("payment_terms", t("companies.paymentTerms"))}
          {text("currency", t("companies.currency"), { maxLength: 3 })}
          <Field id="company-incoterm" label={t("companies.incoterm")}>
            <NativeSelect id="company-incoterm" className="w-full" {...register("incoterm")}>
              <NativeSelectOption value="">—</NativeSelectOption>
              {incotermEnumValues.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {value}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-4">
          {text("min_order_amount", t("companies.minOrderAmount"), { inputMode: "decimal" })}
          {text("shipping_fee", t("companies.shippingFee"), { inputMode: "decimal" })}
        </div>
        <div className="grid grid-cols-4 items-end gap-4">
          {text("manufacturing_days", t("companies.manufacturingDays"), { inputMode: "numeric" })}
          {text("transport_days", t("companies.transportDays"), { inputMode: "numeric" })}
          {text("customs_days", t("companies.customsDays"), { inputMode: "numeric" })}
          <p className="pb-2 text-sm">
            {t("companies.totalLeadTime")} :{" "}
            <strong>{t("companies.days", { count: company.total_lead_time_days })}</strong>
          </p>
        </div>
      </fieldset>
      {formError && (
        <p role="alert" className="text-sm text-destructive">
          {formError}
        </p>
      )}
      {!readOnly && (
        <div>
          <Button type="submit" disabled={isSubmitting}>
            {t("common.save")}
          </Button>
        </div>
      )}
    </form>
  );
}
