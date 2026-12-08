import { zodResolver } from "@hookform/resolvers/zod";
import type { ColumnDef } from "@tanstack/react-table";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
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
import { quantityKindEnumValues } from "@/lib/api/schema";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useDeleteUnit, useSaveUnit, useUnits, type Unit } from "./api";

export function UnitsPage() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<{ open: boolean; unit?: Unit }>({ open: false });
  const [toDelete, setToDelete] = useState<Unit | null>(null);
  const { data, isPending } = useUnits(page);
  const remove = useDeleteUnit();
  const canCreate = useOrgPermission("core.add_unitofmeasure");
  const canEdit = useOrgPermission("core.change_unitofmeasure");
  const canDelete = useOrgPermission("core.delete_unitofmeasure");

  async function handleDelete(unit: Unit) {
    try {
      await remove.mutateAsync(unit.id);
      toast.success(t("units.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const columns: ColumnDef<Unit>[] = [
    {
      accessorKey: "code",
      header: t("units.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    { accessorKey: "label", header: t("units.label") },
    {
      accessorKey: "quantity_kind",
      header: t("units.kind"),
      cell: (info) => t(`units.kinds.${info.getValue<string>()}`),
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) => (
        <div className="flex justify-end gap-2">
          {canEdit && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => setDialog({ open: true, unit: row.original })}
            >
              {t("common.edit")}
            </Button>
          )}
          {canDelete && (
            <Button size="sm" variant="ghost" onClick={() => setToDelete(row.original)}>
              {t("common.delete")}
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("units.title")}</h1>
        {canCreate && <Button onClick={() => setDialog({ open: true })}>{t("units.new")}</Button>}
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("units.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
      <UnitFormDialog
        open={dialog.open}
        unit={dialog.unit}
        onOpenChange={(open) => setDialog((current) => ({ ...current, open }))}
      />
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t("units.deleteTitle", { code: toDelete?.code ?? "" })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (toDelete ? handleDelete(toDelete) : undefined)}
      />
    </div>
  );
}

type DialogProps = { open: boolean; onOpenChange: (open: boolean) => void; unit?: Unit };

function UnitFormDialog({ open, onOpenChange, unit }: DialogProps) {
  const { t } = useTranslation();
  const schema = useMemo(
    () =>
      z.object({
        code: z
          .string()
          .trim()
          .min(1, t("validation.required"))
          .max(20, t("validation.maxLength", { max: 20 })),
        label: z.string().trim().min(1, t("validation.required")).max(100),
        quantity_kind: z.enum(quantityKindEnumValues),
      }),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const defaults = useMemo<Values>(
    () => ({
      code: unit?.code ?? "",
      label: unit?.label ?? "",
      quantity_kind: unit?.quantity_kind ?? "COUNT",
    }),
    [unit],
  );
  const form = useForm<Values>({ resolver: zodResolver(schema), values: defaults });
  const save = useSaveUnit();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    try {
      await save.mutateAsync({ id: unit?.id, values });
      toast.success(t("units.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{unit ? t("units.editTitle") : t("units.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field id="unit-code" label={t("units.code")} error={errors.code?.message}>
            <Input id="unit-code" {...register("code")} />
          </Field>
          <Field id="unit-label" label={t("units.label")} error={errors.label?.message}>
            <Input id="unit-label" {...register("label")} />
          </Field>
          <Field id="unit-kind" label={t("units.kind")} error={errors.quantity_kind?.message}>
            <NativeSelect id="unit-kind" className="w-full" {...register("quantity_kind")}>
              {quantityKindEnumValues.map((kind) => (
                <NativeSelectOption key={kind} value={kind}>
                  {t(`units.kinds.${kind}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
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
