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
import {
  attributeErrors,
  effectiveAttributes,
  toAttributeFormValues,
  toAttributePayload,
  type AttributeFormValues,
} from "@/features/assets/attribute-values";
import { AttributeFields } from "@/features/assets/AttributeFields";
import { useCompanyOptions } from "@/features/companies/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { lifeUnitEnumValues } from "@/lib/api/schema";
import { useSaveNode, type TemplateNode, type TemplateNodeInput } from "./api";

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z
    .object({
      node_type: z.enum(["SUB_ASSEMBLY", "COMPONENT"]),
      code_suffix: z
        .string()
        .trim()
        .regex(/^[-A-Za-z0-9_.]{1,30}$/, t("templates.suffixFormat")),
      name: z
        .string()
        .trim()
        .min(1, required)
        .max(200, t("validation.maxLength", { max: 200 })),
      asset_class: z.string(),
      manufacturer: z.string(),
      manufacturer_ref: z.string(),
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

type Props = {
  templateId: string;
  /** Nœud à modifier ; sinon création sous `parent` (vide = racine). */
  node?: TemplateNode;
  parent?: TemplateNode | null;
  nextSequence: number;
  onOpenChange: (open: boolean) => void;
};

export function TemplateNodeDialog({
  templateId,
  node,
  parent,
  nextSequence,
  onOpenChange,
}: Props) {
  const { t } = useTranslation();
  const underComponent = (node ? undefined : parent)?.node_type === "COMPONENT";
  const natures = underComponent
    ? (["COMPONENT"] as const)
    : (["SUB_ASSEMBLY", "COMPONENT"] as const);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      node_type: node?.node_type ?? "COMPONENT",
      code_suffix: node?.code_suffix ?? (parent ? `${parent.code_suffix}-` : "-"),
      name: node?.name ?? "",
      asset_class: node?.asset_class ?? "",
      manufacturer: node?.manufacturer ?? "",
      manufacturer_ref: node?.manufacturer_ref ?? "",
      expected_life_value: node?.expected_life_value
        ? String(Number(node.expected_life_value))
        : "",
      expected_life_unit: node?.expected_life_unit ?? "",
      spare_item: node?.spare_item
        ? {
            id: node.spare_item,
            code: node.spare_item_code ?? "",
            name: node.spare_item_name ?? "",
          }
        : null,
      attributes: node ? toAttributeFormValues([], node.attributes) : {},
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
  const save = useSaveNode(templateId);
  const [formError, setFormError] = useState<string | null>(null);
  const attributes = typeId && type?.id === typeId ? effectiveAttributes(type) : [];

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
    const body: TemplateNodeInput = {
      code_suffix: values.code_suffix,
      name: values.name,
      node_type: values.node_type,
      asset_class: values.asset_class || null,
      manufacturer: values.manufacturer || null,
      manufacturer_ref: values.manufacturer_ref,
      expected_life_value: life ? life.replace(",", ".") : null,
      expected_life_unit: (life
        ? values.expected_life_unit
        : "") as TemplateNode["expected_life_unit"],
      spare_item: values.node_type === "COMPONENT" ? (values.spare_item?.id ?? null) : null,
      attributes: toAttributePayload(attributes, values.attributes as AttributeFormValues),
      ...(node ? {} : { parent: parent?.id ?? null, sequence: nextSequence }),
    };
    try {
      await save.mutateAsync({ id: node?.id, body });
      toast.success(t("templates.nodeSaved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {node
              ? t("templates.editNodeTitle")
              : t("templates.addNodeTitle", { parent: parent?.code_suffix ?? t("templates.root") })}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="node-nature" label={t("assets.nodeType")}>
              <NativeSelect id="node-nature" className="w-full" {...register("node_type")}>
                {natures.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`assets.nodeTypes.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="node-type"
              label={t("assets.componentType")}
              error={errors.asset_class?.message}
            >
              <NativeSelect
                id="node-type"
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
            <Field
              id="node-suffix"
              label={t("templates.codeSuffix")}
              hint={t("templates.suffixHint")}
              error={errors.code_suffix?.message}
            >
              <Input id="node-suffix" {...register("code_suffix")} />
            </Field>
            <Field id="node-name" label={t("assets.name")} error={errors.name?.message}>
              <Input id="node-name" {...register("name")} />
            </Field>
            <Field id="node-manufacturer" label={t("assets.fields.componentManufacturer")}>
              <NativeSelect id="node-manufacturer" className="w-full" {...register("manufacturer")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {companies.map((company) => (
                  <NativeSelectOption key={company.id} value={company.id}>
                    {company.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="node-ref" label={t("assets.fields.manufacturer_ref")}>
              <Input id="node-ref" {...register("manufacturer_ref")} />
            </Field>
            <Field
              id="node-life"
              label={t("assets.fields.expected_life_value")}
              error={errors.expected_life_value?.message}
            >
              <Input id="node-life" inputMode="decimal" {...register("expected_life_value")} />
            </Field>
            <Field id="node-life-unit" label={t("assets.fields.expected_life_unit")}>
              <NativeSelect
                id="node-life-unit"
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
                  id="node-spare-item"
                  label={t("assets.fields.spare_item")}
                  value={field.value ?? null}
                  onChange={field.onChange}
                />
              )}
            />
          )}
          <AttributeFields
            attributes={attributes}
            control={control}
            errors={errors.attributes as Partial<Record<string, { message?: string }>>}
            idPrefix="node-attribute"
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
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
