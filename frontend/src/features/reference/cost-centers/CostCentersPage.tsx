import { zodResolver } from "@hookform/resolvers/zod";
import type { ColumnDef } from "@tanstack/react-table";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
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
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useCostCenters, useDeleteCostCenter, useSaveCostCenter, type CostCenter } from "./api";

export function CostCentersPage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [siteId] = useCurrentSite();
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<{ open: boolean; center?: CostCenter }>({ open: false });
  const [toDelete, setToDelete] = useState<CostCenter | null>(null);
  const { data, isPending } = useCostCenters(siteId, page);
  const remove = useDeleteCostCenter();
  const siteCode = (id: string) => me?.sites.find((site) => site.id === id)?.code ?? "—";
  const canCreate = hasPerm(me, "core.add_costcenter");

  async function handleDelete(center: CostCenter) {
    try {
      await remove.mutateAsync(center.id);
      toast.success(t("costCenters.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const columns: ColumnDef<CostCenter>[] = [
    {
      accessorKey: "site",
      header: t("costCenters.site"),
      cell: (info) => siteCode(info.getValue<string>()),
    },
    {
      accessorKey: "code",
      header: t("costCenters.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    { accessorKey: "name", header: t("costCenters.name") },
    {
      accessorKey: "is_active",
      header: t("costCenters.active"),
      cell: (info) => (
        <Badge variant={info.getValue<boolean>() ? "default" : "secondary"}>
          {info.getValue<boolean>() ? t("common.yes") : t("common.no")}
        </Badge>
      ),
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) => (
        <div className="flex justify-end gap-2">
          {hasPerm(me, "core.change_costcenter", row.original.site) && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => setDialog({ open: true, center: row.original })}
            >
              {t("common.edit")}
            </Button>
          )}
          {hasPerm(me, "core.delete_costcenter", row.original.site) && (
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
        <h1 className="text-2xl font-semibold">{t("costCenters.title")}</h1>
        {canCreate && (
          <Button onClick={() => setDialog({ open: true })}>{t("costCenters.new")}</Button>
        )}
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("costCenters.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
      <CostCenterFormDialog
        open={dialog.open}
        center={dialog.center}
        defaultSite={siteId}
        onOpenChange={(open) => setDialog((current) => ({ ...current, open }))}
      />
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t("costCenters.deleteTitle", { code: toDelete?.code ?? "" })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (toDelete ? handleDelete(toDelete) : undefined)}
      />
    </div>
  );
}

type DialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  center?: CostCenter;
  defaultSite: string | null;
};

function CostCenterFormDialog({ open, onOpenChange, center, defaultSite }: DialogProps) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const permission = center ? "core.change_costcenter" : "core.add_costcenter";
  // Seuls les sites où l'utilisateur peut écrire sont proposés (l'API refuse les autres).
  const sites = (me?.sites ?? []).filter((site) => hasPerm(me, permission, site.id));
  const schema = useMemo(
    () =>
      z.object({
        site: z.string().min(1, t("validation.required")),
        code: z
          .string()
          .trim()
          .min(1, t("validation.required"))
          .max(30, t("validation.maxLength", { max: 30 })),
        name: z.string().trim().min(1, t("validation.required")).max(200),
        is_active: z.boolean(),
      }),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const firstSite = sites.find((site) => site.id === defaultSite)?.id ?? sites[0]?.id ?? "";
  // Recréé à chaque rendu : React Hook Form compare `values` en profondeur avant de réinitialiser.
  const defaults: Values = {
    site: center?.site ?? firstSite,
    code: center?.code ?? "",
    name: center?.name ?? "",
    is_active: center?.is_active ?? true,
  };
  const form = useForm<Values>({ resolver: zodResolver(schema), values: defaults });
  const save = useSaveCostCenter();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    try {
      await save.mutateAsync({
        id: center?.id,
        values: { ...values, code: values.code.toUpperCase() },
      });
      toast.success(t("costCenters.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {center ? t("costCenters.editTitle") : t("costCenters.createTitle")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field id="cost-center-site" label={t("costCenters.site")} error={errors.site?.message}>
            <NativeSelect id="cost-center-site" className="w-full" {...register("site")}>
              {sites.map((site) => (
                <NativeSelectOption key={site.id} value={site.id}>
                  {site.code} — {site.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="cost-center-code" label={t("costCenters.code")} error={errors.code?.message}>
            <Input id="cost-center-code" {...register("code")} />
          </Field>
          <Field id="cost-center-name" label={t("costCenters.name")} error={errors.name?.message}>
            <Input id="cost-center-name" {...register("name")} />
          </Field>
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="is_active"
              render={({ field }) => (
                <Checkbox
                  id="cost-center-active"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
              )}
            />
            <Label htmlFor="cost-center-active">{t("costCenters.active")}</Label>
          </div>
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
