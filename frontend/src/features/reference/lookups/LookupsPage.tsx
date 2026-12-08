import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useDeleteLookup, useLookupDomains, useLookups, type LookupValue } from "./api";
import { LookupFormDialog } from "./LookupFormDialog";

export function LookupsPage() {
  const { t } = useTranslation();
  const { data: domains } = useLookupDomains();
  const [chosen, setChosen] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<{ open: boolean; value?: LookupValue }>({ open: false });
  const [toDelete, setToDelete] = useState<LookupValue | null>(null);
  const domain = domains?.find((d) => d.code === chosen) ?? domains?.[0];
  const { data, isPending } = useLookups(domain?.code, page);
  const remove = useDeleteLookup();
  const canCreate = useOrgPermission("core.add_lookupvalue");
  const canEdit = useOrgPermission("core.change_lookupvalue");
  const canDelete = useOrgPermission("core.delete_lookupvalue");
  const categoryLabel = (code: string) =>
    domain?.categories.find((category) => category.code === code)?.label ?? code;

  async function handleDelete(value: LookupValue) {
    try {
      await remove.mutateAsync(value.id);
      toast.success(t("lookups.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const columns: ColumnDef<LookupValue>[] = [
    {
      accessorKey: "code",
      header: t("lookups.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    { accessorKey: "label_fr", header: t("lookups.labelFr") },
    { accessorKey: "label_en", header: t("lookups.labelEn") },
    {
      accessorKey: "system_category",
      header: t("lookups.category"),
      cell: (info) => (info.getValue<string>() ? categoryLabel(info.getValue<string>()) : "—"),
    },
    { accessorKey: "rank", header: t("lookups.rank") },
    {
      accessorKey: "color",
      header: t("lookups.color"),
      cell: (info) =>
        info.getValue<string>() ? (
          <span
            className="inline-block size-4 rounded-full border"
            style={{ backgroundColor: info.getValue<string>() }}
            title={info.getValue<string>()}
          />
        ) : (
          "—"
        ),
    },
    {
      accessorKey: "is_active",
      header: t("lookups.active"),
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
          {canEdit && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => setDialog({ open: true, value: row.original })}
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

  if (!domains) return <p className="text-muted-foreground">{t("common.loading")}</p>;

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("lookups.title")}</h1>
        {canCreate && domain && (
          <Button onClick={() => setDialog({ open: true })}>{t("lookups.new")}</Button>
        )}
      </div>
      <div className="max-w-sm">
        <Field id="lookup-domain" label={t("lookups.domain")}>
          <NativeSelect
            id="lookup-domain"
            className="w-full"
            value={domain?.code ?? ""}
            onChange={(event) => {
              setChosen(event.target.value);
              setPage(1);
            }}
          >
            {(domains ?? []).map((option) => (
              <NativeSelectOption key={option.code} value={option.code}>
                {option.label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("lookups.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
      {domain && (
        <LookupFormDialog
          open={dialog.open}
          domain={domain}
          value={dialog.value}
          onOpenChange={(open) => setDialog((current) => ({ ...current, open }))}
        />
      )}
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t("lookups.deleteTitle", { label: toDelete?.label_fr ?? "" })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (toDelete ? handleDelete(toDelete) : undefined)}
      />
    </div>
  );
}
