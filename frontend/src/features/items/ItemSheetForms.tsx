import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useForm, type Resolver } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAllUnits } from "@/features/asset-classes/api";
import {
  attributeErrors,
  toAttributeFormValues,
  toAttributePayload,
  type AttributeFormValues,
} from "@/features/assets/attribute-values";
import { AttributeFields } from "@/features/assets/AttributeFields";
import { useItemCategory } from "@/features/item-categories/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { useUpdateItem, type Item } from "./api";
import {
  checkClassification,
  classificationDefaults,
  classificationFields,
  toClassificationBody,
} from "./item-form-values";
import { ClassificationFields } from "./ItemForm";

function makeGeneralSchema(t: TFunction) {
  return z
    .object({
      ...classificationFields(t),
      name: z
        .string()
        .trim()
        .max(250, t("validation.maxLength", { max: 250 })),
    })
    .superRefine(checkClassification(t));
}

type GeneralValues = z.infer<ReturnType<typeof makeGeneralSchema>>;

/** Onglet Général : désignation, unités, classification, gestion, traçabilité, stockage. */
export function ItemGeneralForm({ item, canEdit }: { item: Item; canEdit: boolean }) {
  const { t } = useTranslation();
  const { data: units = [] } = useAllUnits();
  const update = useUpdateItem(item.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<GeneralValues>({
    resolver: zodResolver(makeGeneralSchema(t)) as Resolver<GeneralValues>,
    defaultValues: { ...classificationDefaults(item), name: item.name ?? "" },
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: GeneralValues) {
    setFormError(null);
    try {
      // Désignation vidée : l'API la reconstruit depuis le gabarit.
      await update.mutateAsync({ ...toClassificationBody(values), name: values.name.trim() });
      toast.success(t("items.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid max-w-4xl gap-4">
      <Field
        id="item-sheet-name"
        label={t("items.name")}
        hint={canEdit ? t("items.nameEmptyHint") : undefined}
        error={errors.name?.message}
      >
        <Input id="item-sheet-name" disabled={!canEdit} {...register("name")} />
      </Field>
      <ClassificationFields
        register={register}
        control={control}
        errors={errors}
        units={units}
        disabled={!canEdit}
      />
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

/** Onglet Caractéristiques : attributs de la famille et de la sous-famille. */
export function ItemAttributesForm({ item, canEdit }: { item: Item; canEdit: boolean }) {
  const { t } = useTranslation();
  const { data: category } = useItemCategory(item.category);
  if (!category) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  const attributes = [...category.inherited_attributes, ...category.attributes];
  if (attributes.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("items.noAttributes")}</p>;
  }
  return <AttributesEditorForm item={item} attributes={attributes} canEdit={canEdit} />;
}

type AttributeValues = { attributes: AttributeFormValues };

function AttributesEditorForm({
  item,
  attributes,
  canEdit,
}: {
  item: Item;
  attributes: Parameters<typeof toAttributePayload>[0];
  canEdit: boolean;
}) {
  const { t } = useTranslation();
  const update = useUpdateItem(item.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<AttributeValues>({
    defaultValues: {
      attributes: toAttributeFormValues(
        attributes,
        item.attributes as Record<string, unknown> | undefined,
      ),
    },
  });
  const {
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: AttributeValues) {
    setFormError(null);
    const invalid = attributeErrors(attributes, values.attributes, t);
    if (invalid.length > 0) {
      for (const [code, message] of invalid) {
        form.setError(`attributes.${code}`, { type: "manual", message });
      }
      return;
    }
    try {
      await update.mutateAsync({ attributes: toAttributePayload(attributes, values.attributes) });
      toast.success(t("items.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid max-w-4xl gap-4">
      <AttributeFields
        attributes={attributes}
        control={control}
        errors={errors.attributes as Partial<Record<string, { message?: string }>>}
        disabled={!canEdit}
        idPrefix="item-attribute"
      />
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
