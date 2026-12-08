import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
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
import { useAssetClass, useAssetClasses } from "@/features/asset-classes/api";
import { useCompanyOptions } from "@/features/companies/api";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { applyFieldErrors } from "@/lib/api/errors";
import { lifeUnitEnumValues } from "@/lib/api/schema";
import { useCreateAsset, type Asset, type NodeType } from "./api";
import {
  attributeErrors,
  effectiveAttributes,
  toAttributePayload,
  type AttributeFormValues,
} from "./attribute-values";
import { AttributeFields } from "./AttributeFields";

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z
    .object({
      node_type: z.enum(["SUB_ASSEMBLY", "COMPONENT"]),
      asset_class: z.string(),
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
      manufacturer: z.string(),
      manufacturer_ref: z.string(),
      installed_on: z.string(),
      expected_life_value: z
        .string()
        .trim()
        .regex(/^(\d+([.,]\d)?)?$/, t("assetClasses.lifeFormat")),
      expected_life_unit: z.string(),
      spare_item: z.custom<ItemOption | null>(),
      attributes: z.record(z.string(), z.unknown()),
    })
    .superRefine((values, context) => {
      if (values.node_type === "COMPONENT" && !values.asset_class) {
        context.addIssue({
          code: "custom",
          path: ["asset_class"],
          message: t("assets.componentTypeRequired"),
        });
      }
    });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

type Parent = Pick<Asset, "id" | "code" | "site" | "node_type">;

/** Ajout d'un sous-ensemble ou d'un composant sous un nœud de la machine. */
export function ComponentFormDialog({
  parent,
  onOpenChange,
}: {
  parent: Parent;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const natures: NodeType[] =
    parent.node_type === "COMPONENT" ? ["COMPONENT"] : ["SUB_ASSEMBLY", "COMPONENT"];
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      node_type: "COMPONENT",
      asset_class: "",
      code: `${parent.code}-`,
      name: "",
      manufacturer: "",
      manufacturer_ref: "",
      installed_on: "",
      expected_life_value: "",
      expected_life_unit: "",
      spare_item: null,
      attributes: {},
    },
  });
  const {
    register,
    control,
    setValue,
    formState: { errors, isSubmitting },
  } = form;
  const typeId = useWatch({ control, name: "asset_class" });
  const nature = useWatch({ control, name: "node_type" });
  const { data: types = [] } = useAssetClasses("COMPONENT_TYPE");
  const { data: type } = useAssetClass(typeId || undefined);
  const { data: companies = [] } = useCompanyOptions();
  const create = useCreateAsset();
  const [formError, setFormError] = useState<string | null>(null);
  const attributes = typeId && type?.id === typeId ? effectiveAttributes(type) : [];

  // Choisir un type reprend sa durée de vie par défaut (modifiable).
  function applyTypeDefaults(id: string) {
    const chosen = types.find((candidate) => candidate.id === id);
    if (chosen?.default_life_value) {
      setValue("expected_life_value", String(Number(chosen.default_life_value)));
      setValue("expected_life_unit", chosen.default_life_unit ?? "");
    }
  }

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const invalid = attributeErrors(attributes, values.attributes as AttributeFormValues, t);
    if (invalid.length > 0) {
      for (const [code, message] of invalid) {
        form.setError(`attributes.${code}`, { type: "manual", message });
      }
      return;
    }
    const life = values.expected_life_value.trim();
    try {
      await create.mutateAsync({
        site: parent.site,
        node_type: values.node_type,
        parent: parent.id,
        asset_class: values.asset_class || null,
        code: values.code,
        name: values.name,
        manufacturer: values.manufacturer || null,
        manufacturer_ref: values.manufacturer_ref,
        installed_on: values.installed_on || null,
        expected_life_value: life ? life.replace(",", ".") : null,
        expected_life_unit: (life ? values.expected_life_unit : "") as Asset["expected_life_unit"],
        spare_item: values.node_type === "COMPONENT" ? (values.spare_item?.id ?? null) : null,
        attributes: toAttributePayload(attributes, values.attributes as AttributeFormValues),
      });
      toast.success(t("assets.componentCreated"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("assets.addComponentTitle", { code: parent.code })}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="component-nature" label={t("assets.nodeType")}>
              <NativeSelect id="component-nature" className="w-full" {...register("node_type")}>
                {natures.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`assets.nodeTypes.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="component-type"
              label={t("assets.componentType")}
              error={errors.asset_class?.message}
            >
              <NativeSelect
                id="component-type"
                className="w-full"
                {...register("asset_class", {
                  onChange: (event) => applyTypeDefaults(event.target.value),
                })}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {types.map((option) => (
                  <NativeSelectOption key={option.id} value={option.id}>
                    {option.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="component-code" label={t("assets.code")} error={errors.code?.message}>
              <Input id="component-code" {...register("code")} />
            </Field>
            <Field id="component-name" label={t("assets.name")} error={errors.name?.message}>
              <Input id="component-name" {...register("name")} />
            </Field>
            <Field id="component-manufacturer" label={t("assets.fields.componentManufacturer")}>
              <NativeSelect
                id="component-manufacturer"
                className="w-full"
                {...register("manufacturer")}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {companies.map((company) => (
                  <NativeSelectOption key={company.id} value={company.id}>
                    {company.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="component-ref" label={t("assets.fields.manufacturer_ref")}>
              <Input id="component-ref" {...register("manufacturer_ref")} />
            </Field>
            <Field id="component-installed" label={t("assets.fields.installed_on")}>
              <Input id="component-installed" type="date" {...register("installed_on")} />
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field
                id="component-life"
                label={t("assets.fields.expected_life_value")}
                error={errors.expected_life_value?.message}
              >
                <Input
                  id="component-life"
                  inputMode="decimal"
                  {...register("expected_life_value")}
                />
              </Field>
              <Field id="component-life-unit" label={t("assets.fields.expected_life_unit")}>
                <NativeSelect
                  id="component-life-unit"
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
            </div>
            {nature === "COMPONENT" && (
              <Controller
                control={control}
                name="spare_item"
                render={({ field }) => (
                  <ItemPicker
                    id="component-spare-item"
                    label={t("assets.fields.spare_item")}
                    value={field.value ?? null}
                    onChange={field.onChange}
                  />
                )}
              />
            )}
          </div>
          <AttributeFields
            attributes={attributes}
            control={control}
            errors={errors.attributes as Partial<Record<string, { message?: string }>>}
            idPrefix="component-attribute"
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
              {t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
