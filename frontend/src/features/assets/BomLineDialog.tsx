import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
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
import { Textarea } from "@/components/ui/textarea";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { applyFieldErrors } from "@/lib/api/errors";
import { useSaveBomLine, type SparePart } from "./bom-api";

const QUANTITY = /^\d+([.,]\d{1,3})?$/;

function makeSchema(t: TFunction) {
  return z
    .object({
      item: z.custom<ItemOption | null>(),
      installed_quantity: z
        .string()
        .trim()
        .refine(
          (value) => QUANTITY.test(value) && Number(value.replace(",", ".")) > 0,
          t("bom.quantityFormat"),
        ),
      position_ref: z
        .string()
        .trim()
        .max(30, t("validation.maxLength", { max: 30 })),
      notes: z.string(),
    })
    .superRefine((values, context) => {
      if (!values.item) {
        context.addIssue({ code: "custom", path: ["item"], message: t("validation.required") });
      }
    });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

/** Ajout ou modification d'une ligne de la nomenclature d'un nœud. */
export function BomLineDialog({
  assetId,
  line,
  onOpenChange,
}: {
  assetId: string;
  line?: SparePart;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveBomLine(assetId);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      item: line ? { id: line.item, code: line.item_code, name: line.item_name } : null,
      installed_quantity: line ? String(Number(line.installed_quantity)) : "",
      position_ref: line?.position_ref ?? "",
      notes: "",
    },
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const body = {
      item: values.item?.id ?? "",
      installed_quantity: values.installed_quantity.replace(",", "."),
      position_ref: values.position_ref,
      notes: values.notes,
    };
    try {
      await save.mutateAsync({ id: line?.id ?? undefined, body });
      toast.success(t("bom.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{line ? t("bom.editTitle") : t("bom.add")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-1">
            <Controller
              control={control}
              name="item"
              render={({ field }) => (
                <ItemPicker
                  id="bom-item"
                  label={t("bom.item")}
                  value={field.value ?? null}
                  onChange={field.onChange}
                  disabled={Boolean(line)}
                />
              )}
            />
            {errors.item?.message && (
              <p className="text-sm text-destructive">{errors.item.message}</p>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="bom-quantity"
              label={t("bom.quantity")}
              error={errors.installed_quantity?.message}
            >
              <Input id="bom-quantity" inputMode="decimal" {...register("installed_quantity")} />
            </Field>
            <Field
              id="bom-position"
              label={t("bom.position")}
              hint={t("bom.positionHint")}
              error={errors.position_ref?.message}
            >
              <Input id="bom-position" {...register("position_ref")} />
            </Field>
          </div>
          <Field id="bom-notes" label={t("bom.notes")} error={errors.notes?.message}>
            <Textarea id="bom-notes" rows={2} {...register("notes")} />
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
