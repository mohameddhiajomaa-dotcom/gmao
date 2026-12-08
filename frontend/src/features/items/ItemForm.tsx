import {
  Controller,
  useWatch,
  type Control,
  type FieldErrors,
  type FieldValues,
  type Path,
  type UseFormRegister,
} from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import {
  itemCriticalityEnumValues,
  stockPolicyEnumValues,
  trackingEnumValues,
} from "@/lib/api/schema";
import { ITEM_FLAGS } from "./api";
import type { ClassificationValues } from "./item-form-values";

type Unit = { id: string; code: string };

type Props<T extends FieldValues> = {
  register: UseFormRegister<T>;
  control: Control<T>;
  errors: FieldErrors<T>;
  units: Unit[];
  disabled?: boolean;
};

export function ClassificationFields<T extends FieldValues>({
  register,
  control,
  errors,
  units,
  disabled = false,
}: Props<T>) {
  const { t } = useTranslation();
  const name = (field: keyof ClassificationValues) => field as Path<T>;
  const error = (field: keyof ClassificationValues) =>
    (errors as FieldErrors<ClassificationValues>)[field]?.message;
  const purchaseUnit = useWatch({ control, name: name("purchase_unit") }) as string;
  const stockUnit = useWatch({ control, name: name("stock_unit") }) as string;
  const factor = useWatch({ control, name: name("purchase_factor") }) as string;
  const hasExpiry = useWatch({ control, name: name("has_expiry") }) as boolean;
  const code = (id: string) => units.find((unit) => unit.id === id)?.code ?? "";

  const checkbox = (field: keyof ClassificationValues, label: string) => (
    <div key={field} className="flex items-center gap-2">
      <Controller
        control={control}
        name={name(field)}
        render={({ field: input }) => (
          <Checkbox
            id={`item-${field}`}
            disabled={disabled}
            checked={input.value === true}
            onCheckedChange={(checked) => input.onChange(checked === true)}
          />
        )}
      />
      <Label htmlFor={`item-${field}`}>{label}</Label>
    </div>
  );

  return (
    <div className="grid gap-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Field id="item-stock-unit" label={t("items.stockUnit")} error={error("stock_unit")}>
          <NativeSelect
            id="item-stock-unit"
            className="w-full"
            disabled={disabled}
            {...register(name("stock_unit"))}
          >
            <NativeSelectOption value="">—</NativeSelectOption>
            {units.map((unit) => (
              <NativeSelectOption key={unit.id} value={unit.id}>
                {unit.code}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field
          id="item-purchase-unit"
          label={t("items.purchaseUnit")}
          error={error("purchase_unit")}
        >
          <NativeSelect
            id="item-purchase-unit"
            className="w-full"
            disabled={disabled}
            {...register(name("purchase_unit"))}
          >
            <NativeSelectOption value="">{t("items.sameAsStockUnit")}</NativeSelectOption>
            {units.map((unit) => (
              <NativeSelectOption key={unit.id} value={unit.id}>
                {unit.code}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        {purchaseUnit && (
          <Field
            id="item-purchase-factor"
            label={t("items.purchaseFactor")}
            hint={t("items.factorHint", {
              purchase: code(purchaseUnit),
              factor: factor || "?",
              stock: code(stockUnit) || "?",
            })}
            error={error("purchase_factor")}
          >
            <Input
              id="item-purchase-factor"
              inputMode="decimal"
              disabled={disabled}
              {...register(name("purchase_factor"))}
            />
          </Field>
        )}
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field id="item-criticality" label={t("items.criticality")} error={error("criticality")}>
          <NativeSelect
            id="item-criticality"
            className="w-full"
            disabled={disabled}
            {...register(name("criticality"))}
          >
            {itemCriticalityEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`items.criticalities.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="item-stock-policy" label={t("items.stockPolicy")} error={error("stock_policy")}>
          <NativeSelect
            id="item-stock-policy"
            className="w-full"
            disabled={disabled}
            {...register(name("stock_policy"))}
          >
            {stockPolicyEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`items.stockPolicies.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="item-tracking" label={t("items.tracking")} error={error("tracking")}>
          <NativeSelect
            id="item-tracking"
            className="w-full"
            disabled={disabled}
            {...register(name("tracking"))}
          >
            {trackingEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`items.trackings.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <fieldset className="grid gap-2">
        <legend className="mb-1 text-sm font-medium">{t("items.type")}</legend>
        <div className="flex flex-wrap gap-4">
          {ITEM_FLAGS.map((flag) => checkbox(flag, t(`items.flags.${flag}`)))}
        </div>
      </fieldset>
      <div className="grid items-end gap-4 sm:grid-cols-3">
        <div className="pb-2">{checkbox("has_expiry", t("items.hasExpiry"))}</div>
        {hasExpiry && (
          <Field
            id="item-shelf-life"
            label={t("items.shelfLifeDays")}
            error={error("shelf_life_days")}
          >
            <Input
              id="item-shelf-life"
              inputMode="numeric"
              disabled={disabled}
              {...register(name("shelf_life_days"))}
            />
          </Field>
        )}
        <Field
          id="item-reference-cost"
          label={t("items.referenceCost")}
          hint={t("items.referenceCostHint")}
          error={error("reference_cost")}
        >
          <Input
            id="item-reference-cost"
            inputMode="decimal"
            disabled={disabled}
            {...register(name("reference_cost"))}
          />
        </Field>
      </div>
      <Field
        id="item-storage"
        label={t("items.storageConditions")}
        error={error("storage_conditions")}
      >
        <Textarea
          id="item-storage"
          rows={2}
          disabled={disabled}
          {...register(name("storage_conditions"))}
        />
      </Field>
    </div>
  );
}
