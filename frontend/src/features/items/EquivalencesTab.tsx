import { zodResolver } from "@hookform/resolvers/zod";
import { Link } from "@tanstack/react-router";
import type { TFunction } from "i18next";
import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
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
import { interchangeabilityEnumValues } from "@/lib/api/schema";
import { useOrgPermission } from "@/lib/auth/permissions";
import {
  useDeleteEquivalence,
  useItemEquivalences,
  useSaveEquivalence,
  type ItemEquivalence,
} from "./api";
import { ItemPicker, type ItemOption } from "./ItemPicker";

type Interchangeability = ItemEquivalence["interchangeability"];

function directionKey(row: ItemEquivalence) {
  if (row.can_replace_this && row.this_replaces) return "items.equivalences.bothWays";
  return row.can_replace_this
    ? "items.equivalences.replacesThis"
    : "items.equivalences.replacedByThis";
}

/** Articles interchangeables : totalement ou partiellement, dans un sens ou dans les deux. */
export function EquivalencesTab({ itemId }: { itemId: string }) {
  const { t } = useTranslation();
  const { data: rows = [], isPending } = useItemEquivalences(itemId);
  const canEdit = useOrgPermission("inventory.change_item");
  const remove = useDeleteEquivalence(itemId);
  const [editing, setEditing] = useState<ItemEquivalence | "new" | null>(null);
  const [deleting, setDeleting] = useState<ItemEquivalence | null>(null);

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("items.equivalences.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-2" aria-labelledby="item-equivalences">
      <div className="flex items-center justify-between gap-2">
        <h2 id="item-equivalences" className="font-medium">
          {t("items.equivalences.title")}
        </h2>
        {canEdit && (
          <Button size="sm" onClick={() => setEditing("new")}>
            {t("items.equivalences.add")}
          </Button>
        )}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("items.equivalences.empty")}</p>
      ) : (
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("items.equivalences.item")}</TableHead>
                <TableHead>{t("items.equivalences.interchangeability")}</TableHead>
                <TableHead>{t("items.equivalences.direction")}</TableHead>
                <TableHead>{t("items.equivalences.conditions")}</TableHead>
                <TableHead>{t("items.equivalences.validatedBy")}</TableHead>
                {canEdit && <TableHead className="w-24" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={row.id}>
                  <TableCell>
                    <Link
                      to="/items/$itemId"
                      params={{ itemId: row.equivalent_id }}
                      className="hover:underline"
                    >
                      <span className="font-mono">{row.equivalent_code}</span> ·{" "}
                      {row.equivalent_name}
                    </Link>
                  </TableCell>
                  <TableCell>{t(`items.equivalences.kinds.${row.interchangeability}`)}</TableCell>
                  <TableCell>{t(directionKey(row))}</TableCell>
                  <TableCell className="whitespace-pre-line">{row.conditions || "—"}</TableCell>
                  <TableCell>{row.validated_by_name ?? "—"}</TableCell>
                  {canEdit && (
                    <TableCell className="flex gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("items.equivalences.edit", { code: row.equivalent_code })}
                        onClick={() => setEditing(row)}
                      >
                        <Pencil className="size-4" aria-hidden />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("items.equivalences.delete", { code: row.equivalent_code })}
                        onClick={() => setDeleting(row)}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {editing && (
        <EquivalenceDialog
          itemId={itemId}
          equivalence={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("items.equivalences.deleteTitle", { code: deleting?.equivalent_code ?? "" })}
        description={t("items.equivalences.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </section>
  );
}

function makeSchema(t: TFunction) {
  return z
    .object({
      equivalent: z.custom<ItemOption | null>(),
      interchangeability: z.enum(
        interchangeabilityEnumValues as [Interchangeability, ...Interchangeability[]],
      ),
      two_way: z.boolean(),
      conditions: z.string().trim(),
    })
    .superRefine((values, context) => {
      if (!values.equivalent) {
        context.addIssue({
          code: "custom",
          path: ["equivalent"],
          message: t("validation.required"),
        });
      }
      if (values.interchangeability === "PARTIAL" && !values.conditions) {
        context.addIssue({
          code: "custom",
          path: ["conditions"],
          message: t("items.equivalences.conditionsRequired"),
        });
      }
    });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

function EquivalenceDialog({
  itemId,
  equivalence,
  onOpenChange,
}: {
  itemId: string;
  equivalence?: ItemEquivalence;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveEquivalence(itemId);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      equivalent: equivalence
        ? {
            id: equivalence.equivalent_id,
            code: equivalence.equivalent_code,
            name: equivalence.equivalent_name,
          }
        : null,
      interchangeability: equivalence?.interchangeability ?? "TOTAL",
      two_way: equivalence?.two_way ?? false,
      conditions: equivalence?.conditions ?? "",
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
      equivalent_item: values.equivalent?.id ?? "",
      interchangeability: values.interchangeability,
      two_way: values.two_way,
      conditions: values.conditions,
    };
    try {
      await save.mutateAsync({ id: equivalence?.id, body });
      toast.success(t("items.equivalences.saved"));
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
            {equivalence ? t("items.equivalences.editTitle") : t("items.equivalences.add")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <p className="text-sm text-muted-foreground">{t("items.equivalences.meaning")}</p>
          <div className="grid gap-1">
            <Controller
              control={control}
              name="equivalent"
              render={({ field }) => (
                <ItemPicker
                  id="equivalence-item"
                  label={t("items.equivalences.equivalentItem")}
                  value={field.value ?? null}
                  onChange={field.onChange}
                  excludeId={itemId}
                  disabled={Boolean(equivalence)}
                />
              )}
            />
            {errors.equivalent?.message && (
              <p className="text-sm text-destructive">{errors.equivalent.message}</p>
            )}
          </div>
          <Field
            id="equivalence-kind"
            label={t("items.equivalences.interchangeability")}
            error={errors.interchangeability?.message}
          >
            <NativeSelect
              id="equivalence-kind"
              className="w-full"
              {...register("interchangeability")}
            >
              {interchangeabilityEnumValues.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`items.equivalences.kinds.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="two_way"
              render={({ field }) => (
                <Checkbox
                  id="equivalence-two-way"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
              )}
            />
            <Label htmlFor="equivalence-two-way">{t("items.equivalences.twoWay")}</Label>
          </div>
          <Field
            id="equivalence-conditions"
            label={t("items.equivalences.conditions")}
            hint={t("items.equivalences.conditionsHint")}
            error={errors.conditions?.message}
          >
            <Textarea id="equivalence-conditions" rows={3} {...register("conditions")} />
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
