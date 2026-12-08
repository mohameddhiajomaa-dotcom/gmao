import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatMoney } from "@/features/kpis/format";
import { usePermission } from "@/lib/auth/permissions";
import { formatDay } from "@/lib/format";
import { useMe } from "@/lib/auth/session";
import { useWarehouses } from "./api";
import { CountLaunchDialog } from "./CountLaunchDialog";
import { PageHeader } from "@/components/page/PageHeader";
import { useCountDue, useStockCounts, type StockCount, type StockCountStatus } from "./counts-api";

const STATUSES: StockCountStatus[] = ["DRAFT", "IN_PROGRESS", "COUNTED", "VALIDATED", "CANCELLED"];
const STATUS_VARIANT: Record<StockCountStatus, "default" | "secondary" | "outline"> = {
  DRAFT: "outline",
  IN_PROGRESS: "default",
  COUNTED: "default",
  VALIDATED: "secondary",
  CANCELLED: "outline",
};

export function CountStatusBadge({ status }: { status: StockCountStatus }) {
  const { t } = useTranslation();
  return <Badge variant={STATUS_VARIANT[status]}>{t(`counts.statuses.${status}`)}</Badge>;
}

/** Inventaires (SPEC 10.6) : lignes à compter par classe et par magasin, liste, lancement. */
export function CountsPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const currency = me?.organisation?.currency ?? "TND";
  const [page, setPage] = useState(1);
  const [warehouse, setWarehouse] = useState("");
  const [status, setStatus] = useState<StockCountStatus | "">("");
  const [launching, setLaunching] = useState(false);
  const canLaunch = usePermission("inventory.add_stockcount");
  const { data: warehouses = [] } = useWarehouses();
  const { data: due = [] } = useCountDue();
  const { data, isPending } = useStockCounts({ page, warehouse, status });
  const showsVariance = (data?.results ?? []).some((row) => row.can_validate);

  const columns: ColumnDef<StockCount>[] = [
    {
      accessorKey: "code",
      header: t("counts.code"),
      cell: ({ row }) => (
        <Link
          to="/stock/counts/$countId"
          params={{ countId: row.original.id }}
          className="font-mono underline-offset-4 hover:underline"
        >
          {row.original.code}
        </Link>
      ),
    },
    { accessorKey: "warehouse_code", header: t("stock.warehouse") },
    {
      accessorKey: "mode",
      header: t("counts.mode"),
      cell: ({ row }) => t(`counts.modes.${row.original.mode}`),
    },
    {
      accessorKey: "status",
      header: t("counts.status"),
      cell: ({ row }) => <CountStatusBadge status={row.original.status} />,
    },
    {
      accessorKey: "planned_on",
      header: t("counts.plannedOn"),
      cell: ({ row }) =>
        row.original.planned_on ? formatDay(row.original.planned_on, language) : "",
    },
    {
      id: "progress",
      header: t("counts.progressHeader"),
      cell: ({ row }) =>
        t("counts.progress", {
          counted: row.original.counted_lines,
          total: row.original.lines_count,
        }),
    },
    ...(showsVariance
      ? [
          {
            id: "variance",
            header: t("counts.varianceValue"),
            cell: ({ row }: { row: { original: StockCount } }) =>
              row.original.variance_value === null || row.original.counted_lines === 0
                ? ""
                : formatMoney(row.original.variance_value, language, currency),
          } satisfies ColumnDef<StockCount>,
        ]
      : []),
  ];

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("counts.title")}
        description={t("counts.subtitle")}
        actions={
          canLaunch && <Button onClick={() => setLaunching(true)}>{t("counts.launch")}</Button>
        }
      ></PageHeader>
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("counts.due")}</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label={t("counts.due")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-3 font-medium">{t("stock.warehouse")}</th>
                <th className="py-1 pr-3 text-right font-medium">A</th>
                <th className="py-1 pr-3 text-right font-medium">B</th>
                <th className="py-1 pr-3 text-right font-medium">C</th>
                <th className="py-1 pr-3 text-right font-medium">{t("counts.unclassified")}</th>
                <th className="py-1 text-right font-medium">{t("counts.total")}</th>
              </tr>
            </thead>
            <tbody>
              {due.map((row) => (
                <tr key={row.warehouse} className="border-b tabular-nums">
                  <td className="py-1 pr-3">
                    <span className="font-mono">{row.warehouse_code}</span> · {row.warehouse_name}
                  </td>
                  <td className="py-1 pr-3 text-right">{row.A}</td>
                  <td className="py-1 pr-3 text-right">{row.B}</td>
                  <td className="py-1 pr-3 text-right">{row.C}</td>
                  <td className="py-1 pr-3 text-right">{row.unclassified}</td>
                  <td className="py-1 text-right font-medium">{row.total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="counts-warehouse">{t("stock.warehouse")}</Label>
          <NativeSelect
            id="counts-warehouse"
            value={warehouse}
            onChange={(event) => {
              setWarehouse(event.target.value);
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("stock.allWarehouses")}</NativeSelectOption>
            {warehouses.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {row.code} · {row.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <Label htmlFor="counts-status">{t("counts.status")}</Label>
          <NativeSelect
            id="counts-status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as StockCountStatus | "");
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("counts.allStatuses")}</NativeSelectOption>
            {STATUSES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`counts.statuses.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("counts.empty")}
        pagination={
          data
            ? {
                page,
                count: data.count,
                hasNext: Boolean(data.next),
                hasPrevious: Boolean(data.previous),
                onPageChange: setPage,
              }
            : undefined
        }
      />
      {launching && <CountLaunchDialog onClose={() => setLaunching(false)} />}
    </div>
  );
}
