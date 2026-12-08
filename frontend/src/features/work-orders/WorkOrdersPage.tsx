import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { ExportMenu } from "@/components/ExportMenu";
import { PageHeader } from "@/components/page/PageHeader";
import { Button } from "@/components/ui/button";
import { formatTimestamp } from "@/features/audit/format";
import { FilterBar } from "@/features/filters/FilterBar";
import { useListFilter, whereOf } from "@/features/filters/list-filter";
import { ToggleChip } from "@/features/filters/ToggleChip";
import type { ConditionTree } from "@/features/filters/types";
import { api } from "@/lib/api/client";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { formatCost } from "@/lib/format";
import {
  isOverdue,
  listQuery,
  useWorkOrders,
  type WorkOrder,
  type WorkOrderListParams,
} from "./api";
import { PriorityBadge, StatusBadge } from "./labels";
import { legacyWorkOrderTree } from "./legacy-views";
import { WorkOrderCreateDialog } from "./WorkOrderCreateDialog";

/** Filtres que l'on peut passer dans l'adresse (liens « Voir tout » de l'accueil). */
export type WorkOrdersSearch = { mine?: boolean; open?: boolean; overdue?: boolean };

/** Cellule « Machine » (bloc 5.1, E64) : machine racine en gras, nom dessous, composant visé ;
 *  sans machine, l'emplacement. */
function MachineCell({ order }: { order: WorkOrder }) {
  const machine = order.machine;
  if (!machine && !order.asset_code)
    return order.location_name ? (
      <span className="text-muted-foreground italic">{order.location_name}</span>
    ) : null;
  const code = machine?.code ?? order.asset_code;
  const name = machine?.name ?? order.asset_name;
  const component = machine && order.asset_code && order.asset_code !== machine.code;
  return (
    <span className="grid leading-tight">
      <span className="font-mono font-semibold">{code}</span>
      {name && <span className="text-xs text-muted-foreground">{name}</span>}
      {component && (
        <span className="text-xs text-muted-foreground">
          › {order.asset_code} · {order.asset_name}
        </span>
      )}
    </span>
  );
}

/** Ordres de travail (SPEC 6) : une seule barre de filtres (bloc 6.3), bascules, export. */
export function WorkOrdersPage({ search: initial = {} }: { search?: WorkOrdersSearch }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [mine, setMine] = useState(initial.mine ?? false);
  const [open, setOpen] = useState(initial.open ?? true);
  const [overdue, setOverdue] = useState(initial.overdue ?? false);
  const [creating, setCreating] = useState(false);
  const filter = useListFilter("work_orders", site);
  const params: WorkOrderListParams = {
    page,
    where: filter.where,
    search,
    site: site ?? undefined,
    mine,
    open,
    overdue,
  };
  const { data, isPending } = useWorkOrders(params);
  const canCreate = usePermission("work.add_workorder");
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const preview = async (tree: ConditionTree) => {
    const { data: rows } = await api.GET("/api/v1/work-orders/", {
      params: { query: listQuery({ ...params, page: 1, pageSize: 1, where: whereOf(tree) }) },
    });
    return rows?.count ?? 0;
  };
  const exportParams = Object.fromEntries(
    Object.entries(listQuery({ ...params, page: undefined }))
      .filter(([key]) => key !== "page")
      .map(([key, value]) => [key, value === undefined ? undefined : String(value)]),
  );
  const reset =
    <T,>(setter: (value: T) => void) =>
    (value: T) => {
      setter(value);
      setPage(1);
    };

  const columns: ColumnDef<WorkOrder>[] = [
    {
      accessorKey: "code",
      header: t("workOrders.code"),
      cell: ({ row }) => (
        <Link
          to="/work-orders/$workOrderId"
          params={{ workOrderId: row.original.id }}
          className="font-mono font-medium underline-offset-4 hover:underline"
        >
          {row.original.code}
        </Link>
      ),
    },
    {
      id: "machine",
      header: t("workOrders.machineColumn"),
      cell: ({ row }) => <MachineCell order={row.original} />,
    },
    {
      accessorKey: "title",
      header: t("workOrders.titleField"),
      cell: ({ row }) => (
        <span className="grid leading-tight">
          <span>{row.original.title}</span>
          <span className="text-xs text-muted-foreground">{row.original.wo_type_label}</span>
        </span>
      ),
    },
    {
      accessorKey: "priority",
      header: t("workOrders.priority"),
      cell: ({ row }) => <PriorityBadge priority={row.original.priority ?? 3} />,
    },
    {
      id: "status",
      header: t("workOrders.status"),
      cell: ({ row }) => <StatusBadge status={row.original.status} />,
    },
    {
      id: "team",
      header: t("workOrders.team"),
      cell: ({ row }) => (
        <span className="grid leading-tight">
          <span>{row.original.team_name}</span>
          {row.original.lead_employee_name && (
            <span className="text-xs text-muted-foreground">{row.original.lead_employee_name}</span>
          )}
        </span>
      ),
    },
    {
      accessorKey: "due_date",
      header: t("workOrders.dueDate"),
      cell: ({ row }) =>
        row.original.due_date ? (
          <span className={isOverdue(row.original) ? "font-medium text-destructive" : undefined}>
            {formatTimestamp(row.original.due_date, language, timeZone)}
            {isOverdue(row.original) && ` · ${t("workOrders.overdue")}`}
          </span>
        ) : null,
    },
    {
      accessorKey: "total_cost",
      header: t("workOrders.totalCost"),
      cell: ({ row }) => (
        <span className="font-mono">
          {row.original.total_cost == null ? "—" : formatCost(row.original.total_cost, language)}
        </span>
      ),
    },
  ];

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("workOrders.title")}
        actions={
          <>
            <ExportMenu
              path="/api/v1/work-orders/export/"
              name="ordres-de-travail"
              params={exportParams}
            />
            {canCreate && <Button onClick={() => setCreating(true)}>{t("workOrders.new")}</Button>}
          </>
        }
      />
      <FilterBar
        resource="work_orders"
        source={filter.source}
        tree={filter.tree}
        onChange={(tree) => {
          filter.setTree(tree);
          setPage(1);
        }}
        quickFields={["status", "team", "wo_type", "priority", "asset"]}
        count={t("filters.results", { count: data?.count ?? 0 })}
        preview={preview}
        onText={(text) => reset(setSearch)(text)}
        legacy={legacyWorkOrderTree}
        toggles={
          <>
            <ToggleChip label={t("workOrders.openOnly")} pressed={open} onChange={reset(setOpen)} />
            <ToggleChip label={t("workOrders.mine")} pressed={mine} onChange={reset(setMine)} />
            <ToggleChip
              label={t("workOrders.overdueOnly")}
              pressed={overdue}
              onChange={reset(setOverdue)}
            />
          </>
        }
      />
      {search && (
        <p className="text-sm text-muted-foreground">
          {t("workOrders.searching", { text: search })}{" "}
          <button
            type="button"
            className="underline underline-offset-4"
            onClick={() => reset(setSearch)("")}
          >
            {t("filters.clearAll")}
          </button>
        </p>
      )}
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("workOrders.empty")}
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
      {creating && <WorkOrderCreateDialog onOpenChange={setCreating} />}
    </div>
  );
}
