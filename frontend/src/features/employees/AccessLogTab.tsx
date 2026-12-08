import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { formatTimestamp } from "@/features/audit/format";
import { useMe } from "@/lib/auth/session";
import type { Employee } from "./api";
import { useAccessLog, type AccessLogRow } from "./sensitive-api";

/** Qui a consulté ou modifié les données sensibles de la personne (SPEC 9.12). */
export function AccessLogTab({ employee }: { employee: Employee }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [page, setPage] = useState(1);
  const { data, isPending } = useAccessLog(employee.id, page);
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  // « emergency_contact.phone » → clé « emergency_contact_phone » (le point sépare les clés).
  const fieldLabel = (field: string) =>
    t(`sensitive.fields.${field.replace(".", "_")}`, { defaultValue: field });

  const columns: ColumnDef<AccessLogRow>[] = [
    {
      accessorKey: "at",
      header: t("sensitive.at"),
      cell: ({ row }) => formatTimestamp(row.original.at, language, timeZone),
    },
    {
      accessorKey: "viewer_name",
      header: t("sensitive.viewer"),
      cell: ({ row }) => row.original.viewer_name ?? "—",
    },
    {
      accessorKey: "action",
      header: t("sensitive.action"),
      cell: ({ row }) => t(`sensitive.actions.${row.original.action}`),
    },
    {
      accessorKey: "fields",
      header: t("sensitive.fieldsHeader"),
      cell: ({ row }) => (row.original.fields ?? []).map(fieldLabel).join(", "),
    },
    {
      accessorKey: "remote_addr",
      header: t("sensitive.address"),
      cell: ({ row }) => row.original.remote_addr ?? "—",
    },
  ];

  return (
    <DataTable
      columns={columns}
      data={data?.results}
      isPending={isPending}
      emptyLabel={t("sensitive.noAccess")}
      pagination={
        data && {
          page,
          count: data.count,
          hasNext: Boolean(data.next),
          hasPrevious: Boolean(data.previous),
          onPageChange: setPage,
        }
      }
    />
  );
}
