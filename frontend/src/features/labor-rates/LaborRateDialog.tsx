import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useForm, type Resolver } from "react-hook-form";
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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useTrades } from "@/features/people-settings/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { employeeCategoryEnumValues } from "@/lib/api/schema";
import { toDecimal } from "@/lib/format";
import { useCreateLaborRate, useUpdateLaborRate, type LaborRate } from "./api";
import { rateFieldsSchema } from "./rate-form";
import { RateFields } from "./RateFields";

function schema(t: TFunction, editing: boolean) {
  const required = t("validation.required");
  return rateFieldsSchema(t).extend({
    trade: editing ? z.string() : z.string().min(1, required),
    category: editing ? z.string() : z.string().min(1, required),
  });
}

type Values = z.infer<ReturnType<typeof schema>>;

/** Nouveau coût standard, ou modification du coût, de la source et de la référence. */
export function LaborRateDialog({
  rate,
  onOpenChange,
}: {
  rate?: LaborRate;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: trades = [] } = useTrades();
  const create = useCreateLaborRate();
  const update = useUpdateLaborRate();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema(t, Boolean(rate))) as Resolver<Values>,
    defaultValues: {
      trade: rate?.trade ?? "",
      category: rate?.category ?? "",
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

  async function onSubmit(values: Values) {
    setFormError(null);
    const common = {
      hourly_cost: toDecimal(values.hourly_cost),
      source: values.source,
      external_ref: values.external_ref,
    };
    try {
      if (rate) {
        await update.mutateAsync({ id: rate.id, body: common });
      } else {
        await create.mutateAsync({
          ...common,
          trade: values.trade,
          category: values.category as LaborRate["category"],
          valid_from: values.valid_from,
        });
      }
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
            {rate
              ? t("laborRates.editTitle", {
                  name: `${rate.trade_name} · ${t(`employees.categories.${rate.category}`)}`,
                })
              : t("laborRates.newTitle")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          {!rate && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="rate-trade" label={t("laborRates.trade")} error={errors.trade?.message}>
                <NativeSelect id="rate-trade" className="w-full" {...register("trade")}>
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {trades.map((trade) => (
                    <NativeSelectOption key={trade.id} value={trade.id}>
                      {trade.name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
              <Field
                id="rate-category"
                label={t("laborRates.category")}
                error={errors.category?.message}
              >
                <NativeSelect id="rate-category" className="w-full" {...register("category")}>
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {employeeCategoryEnumValues.map((value) => (
                    <NativeSelectOption key={value} value={value}>
                      {t(`employees.categories.${value}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            </div>
          )}
          <RateFields
            idPrefix="rate"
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
