import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import type { TFunction } from "i18next";
import { useEffect, useState } from "react";
import { useForm, useWatch, type Resolver } from "react-hook-form";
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
import { useAllUnits } from "@/features/asset-classes/api";
import {
  attributeErrors,
  toAttributePayload,
  type AttributeFormValues,
} from "@/features/assets/attribute-values";
import { AttributeFields } from "@/features/assets/AttributeFields";
import { previewDesignation, useItemCategories } from "@/features/item-categories/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { useCreateItem } from "./api";
import {
  checkClassification,
  classificationDefaults,
  classificationFields,
  toClassificationBody,
} from "./item-form-values";
import { ClassificationFields } from "./ItemForm";

const PREVIEW_DELAY_MS = 300;

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z
    .object({
      ...classificationFields(t),
      family: z.string().min(1, required),
      category: z.string().min(1, required),
      code: z
        .string()
        .trim()
        .max(40, t("validation.maxLength", { max: 40 })),
      // Contrôlés à part : les champs dépendent de la sous-famille choisie.
      attributes: z.record(z.string(), z.unknown()),
    })
    .superRefine(checkClassification(t));
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

/** Nouvel article : sous-famille, caractéristiques, désignation proposée, unités, classification. */
export function ItemCreateDialog({ onOpenChange }: { onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: categories = [] } = useItemCategories();
  const { data: units = [] } = useAllUnits();
  const create = useCreateItem();
  const [formError, setFormError] = useState<string | null>(null);
  // Désignation saisie à la main ; `null` : la désignation proposée est reprise.
  const [typedName, setTypedName] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)) as Resolver<FormValues>,
    defaultValues: {
      family: "",
      category: "",
      code: "",
      attributes: {},
      ...classificationDefaults(),
    },
  });
  const {
    register,
    control,
    setValue,
    formState: { errors, isSubmitting },
  } = form;
  const familyId = useWatch({ control, name: "family" });
  const categoryId = useWatch({ control, name: "category" });
  const rawAttributes = useWatch({ control, name: "attributes" }) as AttributeFormValues;
  const families = categories.filter((category) => !category.parent);
  const subfamilies = categories.filter((category) => category.parent === familyId);
  const subfamily = subfamilies.find((category) => category.id === categoryId);
  const attributes = subfamily ? [...subfamily.inherited_attributes, ...subfamily.attributes] : [];

  // Désignation proposée par l'API, recalculée peu après chaque saisie.
  const previewKey = JSON.stringify(rawAttributes ?? {});
  const [debouncedKey, setDebouncedKey] = useState(previewKey);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedKey(previewKey), PREVIEW_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [previewKey]);
  const { data: proposed = "" } = useQuery({
    queryKey: ["item-categories", "designation-preview", categoryId, debouncedKey],
    enabled: Boolean(subfamily),
    queryFn: () => {
      const values = JSON.parse(debouncedKey) as Record<string, unknown>;
      const filled = Object.fromEntries(
        Object.entries(values).filter(([, value]) => value !== "" && value !== false),
      );
      return previewDesignation(categoryId, filled);
    },
  });
  const name = typedName ?? proposed;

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
      const created = await create.mutateAsync({
        ...toClassificationBody(values),
        category: values.category,
        code: values.code,
        name: name.trim(),
        attributes: toAttributePayload(attributes, values.attributes as AttributeFormValues),
      });
      toast.success(t("items.created"));
      onOpenChange(false);
      await navigate({ to: "/items/$itemId", params: { itemId: created.id } });
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{t("items.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="item-family" label={t("items.family")} error={errors.family?.message}>
              <NativeSelect
                id="item-family"
                className="w-full"
                {...register("family", {
                  onChange: () => setValue("category", ""),
                })}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {families.map((option) => (
                  <NativeSelectOption key={option.id} value={option.id}>
                    {`${option.code} · ${option.name}`}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="item-category" label={t("items.subfamily")} error={errors.category?.message}>
              <NativeSelect
                id="item-category"
                className="w-full"
                disabled={!familyId}
                {...register("category")}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {subfamilies.map((option) => (
                  <NativeSelectOption key={option.id} value={option.id}>
                    {`${option.full_code} · ${option.name}`}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <AttributeFields
            attributes={attributes}
            control={control}
            errors={errors.attributes as Partial<Record<string, { message?: string }>>}
            idPrefix="item-create-attribute"
          />
          <div className="grid gap-4 sm:grid-cols-[1fr_2fr]">
            <Field
              id="item-code"
              label={t("items.code")}
              hint={
                subfamily
                  ? t("items.codeHint", { prefix: subfamily.full_code })
                  : t("items.codeHintGeneric")
              }
              error={errors.code?.message}
            >
              <Input id="item-code" {...register("code")} />
            </Field>
            <Field
              id="item-name"
              label={t("items.name")}
              hint={typedName === null ? t("items.nameProposed") : undefined}
            >
              <div className="grid gap-1">
                <Input
                  id="item-name"
                  value={name}
                  onChange={(event) => setTypedName(event.target.value)}
                />
                {typedName !== null && proposed && typedName !== proposed && (
                  <Button
                    type="button"
                    variant="link"
                    size="sm"
                    className="justify-self-start px-0"
                    onClick={() => setTypedName(null)}
                  >
                    {t("items.useProposedName", { name: proposed })}
                  </Button>
                )}
              </div>
            </Field>
          </div>
          <ClassificationFields
            register={register}
            control={control}
            errors={errors}
            units={units}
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
