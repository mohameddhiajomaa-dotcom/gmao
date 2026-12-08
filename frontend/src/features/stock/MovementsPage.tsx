import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { movementTypeEnumValues } from "@/lib/api/schema";
import { useMe } from "@/lib/auth/session";
import { PageHeader } from "@/components/page/PageHeader";
import { useMovements, useWarehouses, type MovementType, type StockMovement } from "./api";

/** Journal des mouvements de stock (lecture seule), filtrable. */
export function MovementsPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const [page, setPage] = useState(1);
  const [warehouse, setWarehouse] = useState("");
  const [movementType, setMovementType] = useState<MovementType | "">("");
  const [search, setSearch] = useState("");
  const { data: warehouses = [] } = useWarehouses();
  const { data, isPending } = useMovements({ page, warehouse, movementType, search });

  const columns: ColumnDef<StockMovement>[] = [
    {
      accessorKey: "performed_at",
      header: t("stock.date"),
      cell: ({ row }) => formatTimestamp(row.original.performed_at, language, timeZone),
    },
    {
      accessorKey: "movement_type",
      header: t("stock.type"),
      cell: ({ row }) => t(`stock.types.${row.original.movement_type}`),
    },
    {
      accessorKey: "item_code",
      header: t("stock.item"),
      cell: ({ row }) => (
        <span>
          <span className="font-mono">{row.original.item_code}</span> · {row.original.item_name}
          {row.original.lot_number ? ` · ${t("stock.lot")} ${row.original.lot_number}` : ""}
        </span>
      ),
    },
    { accessorKey: "warehouse_code", header: t("stock.warehouse") },
    {
      accessorKey: "quantity",
      header: t("stock.quantity"),
      cell: ({ row }) => formatAmount(row.original.quantity, language),
    },
    {
      accessorKey: "total_cost",
      header: t("stock.cost"),
      cell: ({ row }) => formatAmount(row.original.total_cost, language),
    },
    {
      id: "imputation",
      header: t("stock.imputation"),
      cell: ({ row }) =>
        row.original.work_order ? (
          <Link
            to="/work-orders/$workOrderId"
            params={{ workOrderId: row.original.work_order }}
            className="underline-offset-4 hover:underline"
          >
            {row.original.work_order_code}
            {row.original.asset_code ? ` · ${row.original.asset_code}` : ""}
          </Link>
        ) : (
          (row.original.cost_center_code ?? row.original.reason_label ?? row.original.comment ?? "")
        ),
    },
    { accessorKey: "performed_by_name", header: t("stock.by") },
  ];

  return (
    <div className="grid gap-4">
      <PageHeader title={t("stock.movementsTitle")}></PageHeader>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="movements-type">{t("stock.type")}</Label>
          <NativeSelect
            id="movements-type"
            value={movementType}
            onChange={(event) => {
              setMovementType(event.target.value as MovementType | "");
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("stock.allTypes")}</NativeSelectOption>
            {movementTypeEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`stock.types.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <Label htmlFor="movements-warehouse">{t("stock.warehouse")}</Label>
          <NativeSelect
            id="movements-warehouse"
            value={warehouse}
            onChange={(event) => {
              setWarehouse(event.target.value);
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("stock.allWarehouses")}</NativeSelectOption>
            {warehouses.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {row.code}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <Label htmlFor="movements-search">{t("common.search")}</Label>
          <Input
            id="movements-search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </div>
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("stock.noMovement")}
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
    </div>
  );
}
