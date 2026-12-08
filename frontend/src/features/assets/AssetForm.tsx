import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import type { TFunction } from "i18next";
import { useState, type ReactNode } from "react";
import {
  Controller,
  useForm,
  useWatch,
  type Resolver,
  type UseFormRegister,
} from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useAssetClass, useAssetClasses } from "@/features/asset-classes/api";
import { useCompanyOptions } from "@/features/companies/api";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { lifeUnitEnumValues } from "@/lib/api/schema";
import { assetsKeys, useUpdateAsset, type Asset, type AssetUpdate } from "./api";
import {
  attributeErrors,
  effectiveAttributes,
  toAttributeFormValues,
  toAttributePayload,
  type AttributeFormValues,
} from "./attribute-values";
import { AttributeFields } from "./AttributeFields";
import { CharacteristicsFields } from "./CharacteristicsFields";
import { useSiteCostCenters } from "@/features/reference/cost-centers/api";

const TEXT_FIELDS = ["code", "name", "manufacturer_ref", "model", "serial_number"] as const;
const DECIMAL_FIELDS = [
  "supply_voltage_v",
  "installed_power_kw",
  "compressed_air_bar",
  "weight_kg",
  "nominal_rate_per_hour",
  "downtime_cost_per_hour",
  "acquisition_cost",
  "replacement_value",
  "expected_life_value",
] as const;
const INTEGER_FIELDS = [
  "manufacture_year",
  "length_mm",
  "width_mm",
  "height_mm",
  "shifts_per_day",
  "annual_operating_hours",
] as const;
const DATE_FIELDS = [
  "purchase_date",
  "commissioning_date",
  "installed_on",
  "warranty_end",
] as const;
const SELECT_FIELDS = [
  "asset_class",
  "manufacturer",
  "integrator",
  "expected_life_unit",
  "cost_center",
] as const;

type StringField =
  | (typeof TEXT_FIELDS)[number]
  | (typeof DECIMAL_FIELDS)[number]
  | (typeof INTEGER_FIELDS)[number]
  | (typeof DATE_FIELDS)[number]
  | (typeof SELECT_FIELDS)[number];

type FormValues = Record<StringField, string> & {
  water_required: boolean;
  spare_item: ItemOption | null;
  attributes: Record<string, unknown>;
};

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  const decimal = z
    .string()
    .trim()
    .regex(/^(\d+([.,]\d+)?)?$/, t("assets.decimalExpected"));
  const integer = z.string().trim().regex(/^\d*$/, t("validation.integer"));
  const free = z.string();
  return z.object({
    ...Object.fromEntries(TEXT_FIELDS.map((name) => [name, free])),
    ...Object.fromEntries(DECIMAL_FIELDS.map((name) => [name, decimal])),
    ...Object.fromEntries(INTEGER_FIELDS.map((name) => [name, integer])),
    ...Object.fromEntries(DATE_FIELDS.map((name) => [name, free])),
    ...Object.fromEntries(SELECT_FIELDS.map((name) => [name, free])),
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
    water_required: z.boolean(),
    spare_item: z.custom<ItemOption | null>(),
    attributes: z.record(z.string(), z.unknown()),
  });
}

function toFormValues(asset: Asset, attributes: AttributeFormValues): FormValues {
  const text = (value: unknown) => (value === null || value === undefined ? "" : String(value));
  const strings = Object.fromEntries(
    [...TEXT_FIELDS, ...DECIMAL_FIELDS, ...INTEGER_FIELDS, ...DATE_FIELDS, ...SELECT_FIELDS].map(
      (name) => [name, text(asset[name as keyof Asset])],
    ),
  ) as Record<StringField, string>;
  const spare = asset.spare_item
    ? { id: asset.spare_item, code: asset.spare_item_code ?? "", name: asset.spare_item_name ?? "" }
    : null;
  return {
    ...strings,
    water_required: asset.water_required ?? false,
    spare_item: spare,
    attributes,
  };
}

function toPayload(asset: Asset, values: FormValues): AssetUpdate {
  const orNull = (value: string) => (value.trim() === "" ? null : value.trim());
  const body: Record<string, unknown> = {
    version: asset.version,
    water_required: values.water_required,
    expected_life_unit: values.expected_life_unit,
  };
  for (const name of TEXT_FIELDS) body[name] = values[name].trim();
  for (const name of DECIMAL_FIELDS) body[name] = orNull(values[name].replace(",", "."));
  for (const name of INTEGER_FIELDS) {
    const value = orNull(values[name]);
    body[name] = value === null ? null : Number(value);
  }
  for (const name of DATE_FIELDS) body[name] = orNull(values[name]);
  for (const name of ["asset_class", "manufacturer", "integrator"] as const) {
    body[name] = orNull(values[name]);
  }
  if (asset.node_type === "COMPONENT") body.spare_item = values.spare_item?.id ?? null;
  if (asset.node_type === "MACHINE") body.cost_center = orNull(values.cost_center);
  return body as AssetUpdate;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="grid gap-4 rounded-md border p-4">
      <legend className="px-1 text-sm font-semibold">{title}</legend>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{children}</div>
    </fieldset>
  );
}

/** Onglet Général : identification, caractéristiques, gestion, attributs de la famille. */
export function AssetForm({ asset, canEdit }: { asset: Asset; canEdit: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const isMachine = asset.node_type === "MACHINE";
  const { data: initialFamily } = useAssetClass(asset.asset_class);
  const initialAttributes = effectiveAttributes(initialFamily);
  // Les attributs se chargent avec la famille : le formulaire attend leur définition.
  if (asset.asset_class && !initialFamily) {
    return <p className="text-muted-foreground">{t("common.loading")}</p>;
  }
  return (
    <AssetFormBody
      asset={asset}
      canEdit={canEdit}
      isMachine={isMachine}
      defaults={toFormValues(asset, toAttributeFormValues(initialAttributes, asset.attributes))}
      onStale={() => queryClient.invalidateQueries({ queryKey: assetsKeys.detail(asset.id) })}
    />
  );
}

function AssetFormBody({
  asset,
  canEdit,
  isMachine,
  defaults,
  onStale,
}: {
  asset: Asset;
  canEdit: boolean;
  isMachine: boolean;
  defaults: FormValues;
  onStale: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const update = useUpdateAsset(asset.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    // Schéma construit par listes de champs : son type inféré est plus large que FormValues.
    resolver: zodResolver(makeSchema(t)) as unknown as Resolver<FormValues>,
    defaultValues: defaults,
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;
  const familyId = useWatch({ control, name: "asset_class" });
  const { data: family } = useAssetClass(familyId || undefined);
  const { data: families = [] } = useAssetClasses(isMachine ? "MACHINE_FAMILY" : "COMPONENT_TYPE");
  const { data: companies = [] } = useCompanyOptions();
  const { data: centers = [] } = useSiteCostCenters(isMachine ? asset.site : null);
  const attributes = familyId && family?.id === familyId ? effectiveAttributes(family) : [];

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const invalid = attributeErrors(attributes, values.attributes as AttributeFormValues, t);
    if (invalid.length > 0) {
      for (const [code, message] of invalid) {
        form.setError(`attributes.${code}`, { type: "manual", message });
      }
      return;
    }
    try {
      await update.mutateAsync({
        ...toPayload(asset, values),
        attributes: toAttributePayload(attributes, values.attributes as AttributeFormValues),
      });
      toast.success(t("assets.saved"));
    } catch (error) {
      if (isApiError(error) && error.code === "stale_version") {
        toast.error(t("assets.staleVersion"));
        await onStale();
        return;
      }
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  const input = (name: StringField, type = "text") => (
    <TextField
      key={name}
      name={name}
      type={type}
      register={register}
      error={errors[name]?.message}
    />
  );

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
      <fieldset disabled={!canEdit} className="grid gap-4">
        <Section title={t("assets.sections.identification")}>
          {input("code")}
          {input("name")}
          <Field
            id="asset-asset_class"
            label={isMachine ? t("assets.family") : t("assets.componentType")}
            error={errors.asset_class?.message}
          >
            <NativeSelect id="asset-asset_class" className="w-full" {...register("asset_class")}>
              <NativeSelectOption value="">—</NativeSelectOption>
              {families.map((option) => (
                <NativeSelectOption key={option.id} value={option.id}>
                  {option.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field
            id="asset-manufacturer"
            label={isMachine ? t("assets.manufacturer") : t("assets.fields.componentManufacturer")}
            error={errors.manufacturer?.message}
          >
            <NativeSelect id="asset-manufacturer" className="w-full" {...register("manufacturer")}>
              <NativeSelectOption value="">—</NativeSelectOption>
              {companies.map((company) => (
                <NativeSelectOption key={company.id} value={company.id}>
                  {company.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          {!isMachine && input("manufacturer_ref")}
          {input("model")}
          {input("manufacture_year")}
          {input("serial_number")}
          {isMachine && (
            <Field
              id="asset-integrator"
              label={t("assets.fields.integrator")}
              error={errors.integrator?.message}
            >
              <NativeSelect id="asset-integrator" className="w-full" {...register("integrator")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {companies.map((company) => (
                  <NativeSelectOption key={company.id} value={company.id}>
                    {company.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
        </Section>
        {isMachine && (
          <Section title={t("assets.sections.characteristics")}>
            <CharacteristicsFields
              control={control}
              prefix=""
              idPrefix="asset"
              errors={errors as Partial<Record<string, { message?: string }>>}
            />
          </Section>
        )}
        <Section title={t("assets.sections.management")}>
          {isMachine && (
            <Field
              id="asset-cost_center"
              label={t("assets.fields.cost_center")}
              error={errors.cost_center?.message}
            >
              <NativeSelect id="asset-cost_center" className="w-full" {...register("cost_center")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {asset.cost_center && !centers.some((row) => row.id === asset.cost_center) && (
                  <NativeSelectOption value={asset.cost_center}>
                    {`${asset.cost_center_code} · ${asset.cost_center_name}`}
                  </NativeSelectOption>
                )}
                {centers.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {`${row.code} · ${row.name}`}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
          {input("downtime_cost_per_hour")}
          {input("purchase_date", "date")}
          {input("commissioning_date", "date")}
          {input("acquisition_cost")}
          {input("replacement_value")}
          {input("warranty_end", "date")}
        </Section>
        {!isMachine && (
          <Section title={t("assets.sections.component")}>
            {asset.node_type === "COMPONENT" && (
              <Controller
                control={control}
                name="spare_item"
                render={({ field }) => (
                  <ItemPicker
                    id="asset-spare_item"
                    label={t("assets.fields.spare_item")}
                    value={field.value}
                    onChange={field.onChange}
                    disabled={!canEdit}
                  />
                )}
              />
            )}
            {input("installed_on", "date")}
            {input("expected_life_value")}
            <Field
              id="asset-expected_life_unit"
              label={t("assets.fields.expected_life_unit")}
              error={errors.expected_life_unit?.message}
            >
              <NativeSelect
                id="asset-expected_life_unit"
                className="w-full"
                {...register("expected_life_unit")}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {lifeUnitEnumValues.map((unit) => (
                  <NativeSelectOption key={unit} value={unit}>
                    {t(`assetClasses.lifeUnits.${unit}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </Section>
        )}
        {attributes.length > 0 && (
          <fieldset className="grid gap-4 rounded-md border p-4">
            <legend className="px-1 text-sm font-semibold">
              {t("assets.sections.attributes")}
            </legend>
            <AttributeFields
              attributes={attributes}
              control={control}
              errors={errors.attributes as Partial<Record<string, { message?: string }>>}
              disabled={!canEdit}
              idPrefix="asset-attribute"
            />
          </fieldset>
        )}
      </fieldset>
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

function TextField({
  name,
  type,
  register,
  error,
}: {
  name: StringField;
  type: string;
  register: UseFormRegister<FormValues>;
  error?: string;
}) {
  const { t } = useTranslation();
  const id = `asset-${name}`;
  return (
    <Field id={id} label={t(`assets.fields.${name}`)} error={error}>
      <Input id={id} type={type} {...register(name)} />
    </Field>
  );
}
