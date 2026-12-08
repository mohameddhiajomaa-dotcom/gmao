import { Link, useNavigate } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePermission } from "@/lib/auth/permissions";
import { useFmeas, type Fmea, type FmeaStatus } from "./api";
import { fmeaTarget } from "./format";
import { CriticalityPill, FmeaStatusBadge } from "./labels";
import { NewFmeaDialog } from "./NewFmeaDialog";

type View = "current" | "DRAFT" | "VALIDATED" | "ARCHIVED" | "generic";

/** Fiabilité › AMDEC (lot 22.1) : machines, composants et types ; actions en retard. */
export function FmeasPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const canCreate = usePermission("reliability.add_fmea");
  const [view, setView] = useState<View>("current");
  const [overdue, setOverdue] = useState(false);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const status: FmeaStatus | "" =
    view === "DRAFT" || view === "VALIDATED" || view === "ARCHIVED" ? view : "";
  const { data, isPending } = useFmeas({
    status,
    generic: view === "generic" ? true : undefined,
    overdueActions: overdue,
    search,
    page,
  });
  const rows = (data?.results ?? []).filter(
    (row) => view !== "current" || row.status !== "ARCHIVED",
  );

  const columns: ColumnDef<Fmea>[] = [
    {
      accessorKey: "code",
      header: t("reliability.code"),
      cell: ({ row }) => (
        <Link
          to="/reliability/fmeas/$fmeaId"
          params={{ fmeaId: row.original.id }}
          className="font-mono underline-offset-4 hover:underline"
        >
          {row.original.code} ·{" "}
          {t("reliability.revisionShort", { revision: row.original.revision })}
        </Link>
      ),
    },
    { id: "target", header: t("reliability.target"), cell: ({ row }) => fmeaTarget(row.original) },
    { accessorKey: "title", header: t("reliability.title") },
    {
      id: "site",
      header: t("reliability.site"),
      cell: ({ row }) => row.original.site_code ?? t("reliability.allSites"),
    },
    {
      id: "lines",
      header: t("reliability.lines"),
      cell: ({ row }) => row.original.lines_count,
    },
    {
      id: "max",
      header: t("reliability.maxCriticality"),
      cell: ({ row }) => (
        <span className="flex items-center gap-2">
          <CriticalityPill
            value={row.original.max_criticality}
            band={row.original.critical_count > 0 ? "CRITICAL" : ""}
          />
          {row.original.critical_count > 0 &&
            t("reliability.criticalCount", { count: row.original.critical_count })}
        </span>
      ),
    },
    {
      id: "overdue",
      header: t("reliability.overdueActions"),
      cell: ({ row }) =>
        row.original.overdue_actions > 0 ? (
          <span className="font-medium text-destructive">{row.original.overdue_actions}</span>
        ) : (
          "—"
        ),
    },
    {
      accessorKey: "status",
      header: t("reliability.status"),
      cell: ({ row }) => <FmeaStatusBadge status={row.original.status} />,
    },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">{t("reliability.pageTitle")}</h1>
          <p className="text-sm text-muted-foreground">{t("reliability.subtitle")}</p>
        </div>
        {canCreate && <Button onClick={() => setCreating(true)}>{t("reliability.new")}</Button>}
      </div>
      <Tabs
        value={view}
        onValueChange={(value) => {
          setView(value as View);
          setPage(1);
        }}
      >
        <TabsList>
          {(["current", "DRAFT", "VALIDATED", "ARCHIVED", "generic"] as View[]).map((value) => (
            <TabsTrigger key={value} value={value}>
              {t(`reliability.views.${value}`)}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="fmeas-search">{t("common.search")}</Label>
          <Input
            id="fmeas-search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input
            type="checkbox"
            checked={overdue}
            onChange={(event) => setOverdue(event.target.checked)}
          />
          {t("reliability.overdueOnly")}
        </label>
      </div>
      <DataTable
        label={t("reliability.pageTitle")}
        columns={columns}
        data={data ? rows : undefined}
        isPending={isPending}
        emptyLabel={t("reliability.empty")}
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
      {creating && (
        <NewFmeaDialog
          onClose={() => setCreating(false)}
          onCreated={(fmea) =>
            void navigate({ to: "/reliability/fmeas/$fmeaId", params: { fmeaId: fmea.id } })
          }
        />
      )}
    </div>
  );
}
