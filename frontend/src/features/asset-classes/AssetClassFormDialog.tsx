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
import { Textarea } from "@/components/ui/textarea";
import { applyFieldErrors } from "@/lib/api/errors";
import { lifeUnitEnumValues } from "@/lib/api/schema";
import { useSaveAssetClass, type AssetClass, type AssetClassKind } from "./api";

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z.object({
    code: z
      .string()
      .trim()
      .min(1, required)
      .max(30, t("validation.maxLength", { max: 30 })),
    name: z
      .string()
      .trim()
      .min(1, required)
      .max(150, t("validation.maxLength", { max: 150 })),
    description: z.string(),
    default_life_value: z
      .string()
      .trim()
      .regex(/^(\d+([.,]\d)?)?$/, t("assetClasses.lifeFormat")),
    default_life_unit: z.string(),
  });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

type Props = {
  kind: AssetClassKind;
  parent?: AssetClass | null;
  assetClass?: AssetClass;
  onOpenChange: (open: boolean) => void;
  onSaved?: (saved: AssetClass) => void;
};

export function AssetClassFormDialog({ kind, parent, assetClass, onOpenChange, onSaved }: Props) {
  const { t } = useTranslation();
  const save = useSaveAssetClass();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      code: assetClass?.code ?? "",
      name: assetClass?.name ?? "",
      description: assetClass?.description ?? "",
      default_life_value: assetClass?.default_life_value ?? "",
      default_life_unit: assetClass?.default_life_unit ?? "",
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;
  const isComponentType = kind === "COMPONENT_TYPE";

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const life = isComponentType && values.default_life_value !== "";
    const body = {
      kind,
      parent: assetClass ? assetClass.parent : (parent?.id ?? null),
      code: values.code,
      name: values.name,
      description: values.description,
      default_life_value: life ? values.default_life_value.replace(",", ".") : null,
      default_life_unit: (life ? values.default_life_unit : "") as AssetClass["default_life_unit"],
    };
    try {
      const saved = await save.mutateAsync({ id: assetClass?.id, body });
      toast.success(t("assetClasses.saved"));
      onOpenChange(false);
      onSaved?.(saved);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  const title = assetClass
    ? t("assetClasses.editTitle")
    : t(isComponentType ? "assetClasses.newType" : "assetClasses.newFamily");

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          {parent && (
            <p className="text-sm text-muted-foreground">
              {t("assetClasses.parentOf", { name: parent.name })}
            </p>
          )}
          <div className="grid grid-cols-[1fr_2fr] gap-4">
            <Field id="class-code" label={t("assetClasses.code")} error={errors.code?.message}>
              <Input id="class-code" {...register("code")} />
            </Field>
            <Field id="class-name" label={t("assetClasses.name")} error={errors.name?.message}>
              <Input id="class-name" {...register("name")} />
            </Field>
          </div>
          <Field
            id="class-description"
            label={t("assetClasses.description")}
            error={errors.description?.message}
          >
            <Textarea id="class-description" rows={2} {...register("description")} />
          </Field>
          {isComponentType && (
            <div className="grid grid-cols-2 gap-4">
              <Field
                id="class-life"
                label={t("assetClasses.defaultLife")}
                error={errors.default_life_value?.message}
              >
                <Input id="class-life" inputMode="decimal" {...register("default_life_value")} />
              </Field>
              <Field
                id="class-life-unit"
                label={t("assetClasses.lifeUnit")}
                error={errors.default_life_unit?.message}
              >
                <NativeSelect
                  id="class-life-unit"
                  className="w-full"
                  {...register("default_life_unit")}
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
          )}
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
