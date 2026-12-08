import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { dataTypeEnumValues } from "@/lib/api/schema";
import { useAllUnits, type AttributeDataType } from "./api";

/** Forme commune des attributs : familles de machines et familles d'articles. */
export type AttributeDefinition = {
  id: string;
  code: string;
  label: string;
  data_type: AttributeDataType;
  unit?: string | null;
  choices?: string[];
  required?: boolean;
  rank?: number;
  in_designation?: boolean;
};

export type AttributeBody = {
  code: string;
  label: string;
  data_type: AttributeDataType;
  unit: string | null;
  choices: string[];
  required: boolean;
  rank: number;
  in_designation?: boolean;
};

/** Enregistrement et suppression, fournis par la page (chaque famille a son API). */
export type AttributeActions = {
  save: (id: string | undefined, body: AttributeBody) => Promise<unknown>;
  remove: (id: string) => Promise<unknown>;
};

/** Règle du code : minuscules pour les machines ; les articles acceptent les majuscules. */
export type CodeRule = { pattern: RegExp; hint: string; format: string };

/** Tableau des attributs (lecture seule pour les attributs hérités). */
export function AttributesTable({
  attributes,
  onEdit,
  onDelete,
  withDesignation = false,
}: {
  attributes: AttributeDefinition[];
  onEdit?: (attribute: AttributeDefinition) => void;
  onDelete?: (attribute: AttributeDefinition) => void;
  withDesignation?: boolean;
}) {
  const { t } = useTranslation();
  const { data: units = [] } = useAllUnits();
  const unitCode = (id: string | null | undefined) => units.find((u) => u.id === id)?.code ?? "";
  return (
    <div className="rounded-md border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("assetClasses.attributeLabel")}</TableHead>
            <TableHead>{t("assetClasses.attributeCode")}</TableHead>
            <TableHead>{t("assetClasses.dataType")}</TableHead>
            <TableHead>{t("assetClasses.unit")}</TableHead>
            <TableHead>{t("assetClasses.required")}</TableHead>
            {withDesignation && <TableHead>{t("assetClasses.inDesignation")}</TableHead>}
            {(onEdit || onDelete) && <TableHead className="w-24" />}
          </TableRow>
        </TableHeader>
        <TableBody>
          {attributes.map((attribute) => (
            <TableRow key={attribute.id}>
              <TableCell>{attribute.label}</TableCell>
              <TableCell className="font-mono text-xs">{attribute.code}</TableCell>
              <TableCell>
                {t(`assetClasses.dataTypes.${attribute.data_type}`)}
                {attribute.data_type === "CHOICE" && (
                  <span className="block text-xs text-muted-foreground">
                    {attribute.choices?.join(" · ")}
                  </span>
                )}
              </TableCell>
              <TableCell>{unitCode(attribute.unit)}</TableCell>
              <TableCell>{attribute.required ? t("common.yes") : t("common.no")}</TableCell>
              {withDesignation && (
                <TableCell>{attribute.in_designation ? t("common.yes") : t("common.no")}</TableCell>
              )}
              {(onEdit || onDelete) && (
                <TableCell className="flex gap-1">
                  {onEdit && (
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t("assetClasses.editAttribute", { label: attribute.label })}
                      onClick={() => onEdit(attribute)}
                    >
                      <Pencil className="size-4" aria-hidden />
                    </Button>
                  )}
                  {onDelete && (
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t("assetClasses.deleteAttribute", { label: attribute.label })}
                      onClick={() => onDelete(attribute)}
                    >
                      <Trash2 className="size-4" aria-hidden />
                    </Button>
                  )}
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

/** Attributs propres d'une famille : ajout, modification, suppression. */
export function AttributesEditor({
  attributes,
  canEdit,
  actions,
  withDesignation = false,
  codeRule,
  deleteDescription,
}: {
  attributes: AttributeDefinition[];
  canEdit: boolean;
  actions: AttributeActions;
  withDesignation?: boolean;
  codeRule?: CodeRule;
  deleteDescription?: string;
}) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState<AttributeDefinition | "new" | null>(null);
  const [deleting, setDeleting] = useState<AttributeDefinition | null>(null);

  async function handleDelete() {
    if (!deleting) return;
    try {
      await actions.remove(deleting.id);
      toast.success(t("assetClasses.attributeDeleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-2" aria-labelledby="own-attributes">
      <div className="flex items-center justify-between gap-2">
        <h3 id="own-attributes" className="font-medium">
          {t("assetClasses.ownAttributes")}
        </h3>
        {canEdit && (
          <Button size="sm" onClick={() => setEditing("new")}>
            {t("assetClasses.addAttribute")}
          </Button>
        )}
      </div>
      {attributes.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("assetClasses.noAttributes")}</p>
      ) : (
        <AttributesTable
          attributes={attributes}
          onEdit={canEdit ? setEditing : undefined}
          onDelete={canEdit ? setDeleting : undefined}
          withDesignation={withDesignation}
        />
      )}
      {editing && (
        <AttributeDialog
          save={actions.save}
          attribute={editing === "new" ? undefined : editing}
          nextRank={attributes.length + 1}
          withDesignation={withDesignation}
          codeRule={codeRule}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("assetClasses.deleteAttributeTitle", { label: deleting?.label ?? "" })}
        description={deleteDescription ?? t("assetClasses.deleteAttributeDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </section>
  );
}

const MACHINE_CODE = /^[a-z][a-z0-9_]{0,39}$/;

function makeSchema(t: TFunction, codeRule?: CodeRule) {
  return z
    .object({
      code: z
        .string()
        .trim()
        .regex(codeRule?.pattern ?? MACHINE_CODE, codeRule?.format ?? t("assetClasses.codeFormat")),
      label: z
        .string()
        .trim()
        .min(1, t("validation.required"))
        .max(100, t("validation.maxLength", { max: 100 })),
      data_type: z.enum(dataTypeEnumValues as [AttributeDataType, ...AttributeDataType[]]),
      unit: z.string(),
      choices: z.string(),
      required: z.boolean(),
      in_designation: z.boolean(),
      rank: z.string().trim().regex(/^\d*$/, t("validation.integer")),
    })
    .superRefine((values, context) => {
      const choices = values.choices.split("\n").filter((line) => line.trim());
      if (values.data_type === "CHOICE" && choices.length === 0) {
        context.addIssue({
          code: "custom",
          path: ["choices"],
          message: t("assetClasses.choicesRequired"),
        });
      }
    });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

function AttributeDialog({
  save,
  attribute,
  nextRank,
  withDesignation,
  codeRule,
  onOpenChange,
}: {
  save: AttributeActions["save"];
  attribute?: AttributeDefinition;
  nextRank: number;
  withDesignation: boolean;
  codeRule?: CodeRule;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: units = [] } = useAllUnits();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t, codeRule)),
    defaultValues: {
      code: attribute?.code ?? "",
      label: attribute?.label ?? "",
      data_type: attribute?.data_type ?? "TEXT",
      unit: attribute?.unit ?? "",
      choices: (attribute?.choices ?? []).join("\n"),
      required: attribute?.required ?? false,
      in_designation: attribute?.in_designation ?? false,
      rank: String(attribute?.rank ?? nextRank),
    },
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;
  const dataType = useWatch({ control, name: "data_type" });

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const body: AttributeBody = {
      code: values.code,
      label: values.label,
      data_type: values.data_type,
      unit: values.unit || null,
      choices:
        values.data_type === "CHOICE"
          ? values.choices
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean)
          : [],
      required: values.required,
      rank: Number(values.rank || 0),
      ...(withDesignation ? { in_designation: values.in_designation } : {}),
    };
    try {
      await save(attribute?.id, body);
      toast.success(t("assetClasses.attributeSaved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {attribute ? t("assetClasses.editAttributeTitle") : t("assetClasses.addAttribute")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid grid-cols-2 gap-4">
            <Field
              id="attribute-code"
              label={t("assetClasses.attributeCode")}
              hint={codeRule?.hint ?? t("assetClasses.codeHint")}
              error={errors.code?.message}
            >
              <Input id="attribute-code" {...register("code")} />
            </Field>
            <Field
              id="attribute-label"
              label={t("assetClasses.attributeLabel")}
              error={errors.label?.message}
            >
              <Input id="attribute-label" {...register("label")} />
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <Field
              id="attribute-type"
              label={t("assetClasses.dataType")}
              error={errors.data_type?.message}
            >
              <NativeSelect id="attribute-type" className="w-full" {...register("data_type")}>
                {dataTypeEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`assetClasses.dataTypes.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="attribute-unit" label={t("assetClasses.unit")} error={errors.unit?.message}>
              <NativeSelect id="attribute-unit" className="w-full" {...register("unit")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {units.map((unit) => (
                  <NativeSelectOption key={unit.id} value={unit.id}>
                    {unit.code}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="attribute-rank" label={t("assetClasses.rank")} error={errors.rank?.message}>
              <Input id="attribute-rank" inputMode="numeric" {...register("rank")} />
            </Field>
          </div>
          {dataType === "CHOICE" && (
            <Field
              id="attribute-choices"
              label={t("assetClasses.choices")}
              hint={t("assetClasses.choicesHint")}
              error={errors.choices?.message}
            >
              <Textarea id="attribute-choices" rows={4} {...register("choices")} />
            </Field>
          )}
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="required"
              render={({ field }) => (
                <Checkbox
                  id="attribute-required"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
              )}
            />
            <Label htmlFor="attribute-required">{t("assetClasses.required")}</Label>
          </div>
          {withDesignation && (
            <div className="flex items-center gap-2">
              <Controller
                control={control}
                name="in_designation"
                render={({ field }) => (
                  <Checkbox
                    id="attribute-in-designation"
                    checked={field.value}
                    onCheckedChange={(checked) => field.onChange(checked === true)}
                  />
                )}
              />
              <Label htmlFor="attribute-in-designation">{t("assetClasses.inDesignation")}</Label>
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
