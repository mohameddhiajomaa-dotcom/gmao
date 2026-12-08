import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { auditActionEnumValues } from "@/lib/api/schema";
import { useMe } from "@/lib/auth/session";
import { useAuditLog, type AuditAction, type AuditEntry } from "./api";
import { ChangesList } from "./ChangesList";
import { formatTimestamp } from "./format";

export function AuditLogPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [page, setPage] = useState(1);
  const [action, setAction] = useState<AuditAction | "">("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const { data, isPending } = useAuditLog({
    page,
    action: action || undefined,
    dateFrom,
    dateTo,
  });
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const language = i18n.resolvedLanguage ?? "fr";

  const columns: ColumnDef<AuditEntry>[] = [
    {
      accessorKey: "timestamp",
      header: t("audit.date"),
      cell: (info) => (
        <span className="whitespace-nowrap">
          {formatTimestamp(info.getValue<string>(), language, timeZone)}
        </span>
      ),
    },
    {
      id: "actor",
      header: t("audit.user"),
      cell: ({ row }) => row.original.actor?.full_name ?? t("audit.system"),
    },
    {
      accessorKey: "action",
      header: t("audit.action"),
      cell: (info) => t(`audit.actions.${info.getValue<string>()}`),
    },
    {
      id: "object",
      header: t("audit.object"),
      cell: ({ row }) => (
        <div className="grid">
          <span>{row.original.object_repr}</span>
          <Badge variant="outline" className="w-fit font-mono text-[10px]">
            {row.original.target_type}
          </Badge>
        </div>
      ),
    },
    {
      id: "changes",
      header: t("audit.changes"),
      cell: ({ row }) => <ChangesList changes={row.original.changes} />,
    },
  ];

  function resetPage<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setPage(1);
    };
  }

  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold">{t("audit.title")}</h1>
      <div className="grid max-w-2xl grid-cols-3 gap-4">
        <Field id="audit-action" label={t("audit.action")}>
          <NativeSelect
            id="audit-action"
            className="w-full"
            value={action}
            onChange={(event) => resetPage(setAction)(event.target.value as AuditAction | "")}
          >
            <NativeSelectOption value="">{t("audit.allActions")}</NativeSelectOption>
            {auditActionEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`audit.actions.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="audit-from" label={t("audit.from")}>
          <Input
            id="audit-from"
            type="date"
            value={dateFrom}
            onChange={(event) => resetPage(setDateFrom)(event.target.value)}
          />
        </Field>
        <Field id="audit-to" label={t("audit.to")}>
          <Input
            id="audit-to"
            type="date"
            value={dateTo}
            onChange={(event) => resetPage(setDateTo)(event.target.value)}
          />
        </Field>
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("audit.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
    </div>
  );
}
