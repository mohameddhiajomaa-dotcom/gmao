import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatDay } from "@/lib/format";
import { usePermission } from "@/lib/auth/permissions";
import { useRfqs, type Rfq, type RfqView } from "./api";
import { RfqStatusBadge } from "./labels";
import { NewRfqDialog } from "./NewRfqDialog";

export type RfqsSearch = { new?: string; item?: string; lines?: string };

const VIEWS: RfqView[] = ["open", "draft", "closed", "all"];

/** Demandes de prix (lot 21) : en cours, brouillons, closes ; « Nouvelle demande de prix ». */
export function RfqsPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const navigate = useNavigate();
  const search = useSearch({ strict: false }) as RfqsSearch;
  const canCreate = usePermission("purchasing.add_rfq");
  const [view, setView] = useState<RfqView>("open");
  const [overdue, setOverdue] = useState(false);
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(Boolean(search.new));
  const { data, isPending } = useRfqs({ view, overdue, search: text, page });

  const columns: ColumnDef<Rfq>[] = [
    {
      accessorKey: "code",
      header: t("purchasing.rfqs.code"),
      cell: ({ row }) => (
        <Link
          to="/purchasing/rfqs/$rfqId"
          params={{ rfqId: row.original.id }}
          className="font-mono underline-offset-4 hover:underline"
        >
          {row.original.code}
        </Link>
      ),
    },
    { accessorKey: "site_code", header: t("purchasing.orders.site") },
    {
      id: "lines",
      header: t("purchasing.rfqs.lines"),
      cell: ({ row }) => {
        const [first, ...others] = row.original.lines;
        if (!first) return "—";
        const name = first.item_code ? `${first.item_code} ${first.item_name}` : first.description;
        return others.length > 0
          ? t("purchasing.rfqs.andOthers", { first: name, count: others.length })
          : name;
      },
    },
    {
      id: "suppliers",
      header: t("purchasing.rfqs.suppliers"),
      cell: ({ row }) =>
        row.original.suppliers.map((supplier) => supplier.supplier_name).join(", ") || "—",
    },
    {
      id: "responses",
      header: t("purchasing.rfqs.responses"),
      cell: ({ row }) => `${row.original.responses} / ${row.original.invited}`,
    },
    {
      accessorKey: "response_due_on",
      header: t("purchasing.rfqs.responseDue"),
      cell: ({ row }) => (
        <span className={row.original.is_overdue ? "font-medium text-destructive" : undefined}>
          {row.original.response_due_on ? formatDay(row.original.response_due_on, language) : "—"}
          {row.original.is_overdue ? ` · ${t("purchasing.rfqs.late")}` : ""}
        </span>
      ),
    },
    {
      accessorKey: "status",
      header: t("purchasing.orders.status"),
      cell: ({ row }) => <RfqStatusBadge status={row.original.status} />,
    },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">{t("purchasing.rfqs.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("purchasing.rfqs.subtitle")}</p>
        </div>
        {canCreate && <Button onClick={() => setCreating(true)}>{t("purchasing.rfqs.new")}</Button>}
      </div>
      <Tabs
        value={view}
        onValueChange={(value) => {
          setView(value as RfqView);
          setPage(1);
        }}
      >
        <TabsList>
          {VIEWS.map((value) => (
            <TabsTrigger key={value} value={value}>
              {t(`purchasing.rfqs.views.${value}`)}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="rfqs-search">{t("common.search")}</Label>
          <Input
            id="rfqs-search"
            value={text}
            onChange={(event) => {
              setText(event.target.value);
              setPage(1);
            }}
          />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input
            type="checkbox"
            checked={overdue}
            onChange={(event) => {
              setOverdue(event.target.checked);
              setPage(1);
            }}
          />
          {t("purchasing.rfqs.overdueOnly")}
        </label>
      </div>
      <DataTable
        label={t("purchasing.rfqs.title")}
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("purchasing.rfqs.empty")}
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
        <NewRfqDialog
          initialItem={search.item}
          initialLines={search.lines ? search.lines.split(",") : []}
          onClose={() => setCreating(false)}
          onCreated={(rfq) =>
            void navigate({ to: "/purchasing/rfqs/$rfqId", params: { rfqId: rfq.id } })
          }
        />
      )}
    </div>
  );
}
