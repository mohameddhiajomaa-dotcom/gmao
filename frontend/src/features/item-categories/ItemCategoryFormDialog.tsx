import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useForm } from "react-hook-form";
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
import { applyFieldErrors } from "@/lib/api/errors";
import { technicalFamilyEnumValues } from "@/lib/api/schema";
import { useSaveItemCategory, type ItemCategory, type TechnicalFamily } from "./api";

function makeSchema(t: TFunction, isFamily: boolean) {
  const required = t("validation.required");
  return z
    .object({
      code: z
        .string()
        .trim()
        .regex(/^[A-Za-z0-9]{2,10}$/, t("itemCategories.codeFormat")),
      name: z
        .string()
        .trim()
        .min(1, required)
        .max(150, t("validation.maxLength", { max: 150 })),
      technical_family: z.string(),
      designation_template: z.string().max(200, t("validation.maxLength", { max: 200 })),
    })
    .superRefine((values, context) => {
      if (isFamily && !values.technical_family) {
        context.addIssue({ code: "custom", path: ["technical_family"], message: required });
      }
    });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

type Props = {
  /** Famille de la sous-famille créée ; absente pour une famille. */
  parent?: ItemCategory | null;
  category?: ItemCategory;
  onOpenChange: (open: boolean) => void;
  onSaved?: (saved: ItemCategory) => void;
};

export function ItemCategoryFormDialog({ parent, category, onOpenChange, onSaved }: Props) {
  const { t } = useTranslation();
  const save = useSaveItemCategory();
  const [formError, setFormError] = useState<string | null>(null);
  const isFamily = category ? !category.parent : !parent;
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t, isFamily)),
    defaultValues: {
      code: category?.code ?? "",
      name: category?.name ?? "",
      technical_family: category?.technical_family ?? "",
      designation_template: category?.designation_template ?? "",
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const body = {
      code: values.code.toUpperCase(),
      name: values.name,
      parent: category ? category.parent : (parent?.id ?? null),
      designation_template: values.designation_template.trim(),
      ...(isFamily ? { technical_family: values.technical_family as TechnicalFamily } : {}),
    };
    try {
      const saved = await save.mutateAsync({ id: category?.id, body });
      toast.success(t("itemCategories.saved"));
      onOpenChange(false);
      onSaved?.(saved);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  const title = category
    ? t("itemCategories.editTitle")
    : t(isFamily ? "itemCategories.newFamily" : "itemCategories.newSubFamily");

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          {parent && (
            <p className="text-sm text-muted-foreground">
              {t("itemCategories.parentOf", { name: `${parent.code} · ${parent.name}` })}
            </p>
          )}
          <div className="grid grid-cols-[1fr_2fr] gap-4">
            <Field
              id="category-code"
              label={t("itemCategories.code")}
              hint={category ? t("itemCategories.codeLocked") : t("itemCategories.codeHint")}
              error={errors.code?.message}
            >
              <Input id="category-code" disabled={Boolean(category)} {...register("code")} />
            </Field>
            <Field id="category-name" label={t("itemCategories.name")} error={errors.name?.message}>
              <Input id="category-name" {...register("name")} />
            </Field>
          </div>
          {isFamily && (
            <Field
              id="category-technical-family"
              label={t("itemCategories.technicalFamily")}
              error={errors.technical_family?.message}
            >
              <NativeSelect
                id="category-technical-family"
                className="w-full"
                {...register("technical_family")}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {technicalFamilyEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`itemCategories.technicalFamilies.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
          <Field
            id="category-template"
            label={t("itemCategories.template")}
            hint={t("itemCategories.templateHint")}
            error={errors.designation_template?.message}
          >
            <Input id="category-template" {...register("designation_template")} />
          </Field>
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
