import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { ExportMenu } from "@/components/ExportMenu";
import { PageHeader } from "@/components/page/PageHeader";
import { Button } from "@/components/ui/button";
import { FilterBar, type Preset } from "@/features/filters/FilterBar";
import { useListFilter, whereOf } from "@/features/filters/list-filter";
import type { ConditionTree } from "@/features/filters/types";
import { api } from "@/lib/api/client";
import { useOrgPermission } from "@/lib/auth/permissions";
import { listQuery, useItems, useToReviewCount, type Item, type ItemListParams } from "./api";
import { ItemCreateDialog } from "./ItemCreateDialog";
import { ItemCriticalityBadge, ItemFlags, ReviewBadge } from "./labels";
import { legacyItemTree } from "./legacy-views";
import { ReferenceSearchField } from "./ReferenceSearchPage";

const rule = (field: string, operator: string, value?: unknown): ConditionTree => ({
  op: "and",
  rules: [{ field, operator, value }],
});

/** Catalogue des pièces de rechange (SPEC 10.1) ; une seule barre de filtres (bloc 5.1, E64). */
export function ItemsPage() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const filter = useListFilter("items", undefined);
  const params: ItemListParams = { page, where: filter.where, search };
  const { data, isPending } = useItems(params);
  const canCreate = useOrgPermission("inventory.add_item");
  const { data: toReviewCount = 0 } = useToReviewCount();
  const exportParams = Object.fromEntries(
    Object.entries(listQuery({ ...params, page: 1 }))
      .filter(([key]) => key !== "page")
      .map(([key, value]) => [key, value === undefined ? undefined : String(value)]),
  );
  const presets: Preset[] = [
    {
      id: "review",
      label:
        toReviewCount > 0
          ? t("items.toReviewShortcut", { count: toReviewCount })
          : t("items.presets.toReview"),
      tree: rule("review_status", "in", ["TO_REVIEW"]),
    },
    { id: "strategic", label: t("items.presets.strategic"), tree: rule("is_strategic", "is_true") },
    {
      id: "consumable",
      label: t("items.presets.consumable"),
      tree: rule("is_consumable", "is_true"),
    },
    {
      id: "repairable",
      label: t("items.presets.repairable"),
      tree: rule("is_repairable", "is_true"),
    },
  ];

  const columns: ColumnDef<Item>[] = [
    {
      accessorKey: "name",
      header: t("items.name"),
      cell: ({ row }) => (
        <span className="grid leading-tight">
          <Link
            to="/items/$itemId"
            params={{ itemId: row.original.id }}
            className="font-medium underline-offset-4 hover:underline"
          >
            {row.original.name}
          </Link>
          <span className="font-mono text-xs text-muted-foreground">{row.original.code}</span>
        </span>
      ),
    },
    {
      id: "category",
      header: t("items.category"),
      cell: ({ row }) => (
        <span className="grid leading-tight">
          <span>{row.original.category_name}</span>
          <span className="text-xs text-muted-foreground">{row.original.family_name}</span>
        </span>
      ),
    },
    { accessorKey: "stock_unit_code", header: t("items.unit") },
    {
      accessorKey: "criticality",
      header: t("items.criticality"),
      cell: ({ row }) => (
        <ItemCriticalityBadge criticality={row.original.criticality ?? "STANDARD"} />
      ),
    },
    {
      id: "flags",
      header: t("items.type"),
      cell: ({ row }) => (
        <span className="flex flex-wrap items-center gap-1">
          <ItemFlags item={row.original} />
          {row.original.review_status === "TO_REVIEW" && (
            <ReviewBadge reason={row.original.review_reason} />
          )}
        </span>
      ),
    },
  ];

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("items.title")}
        description={t("items.subtitle")}
        actions={
          <>
            <ReferenceSearchField compact />
            <ExportMenu path="/api/v1/items/export/" name="articles" params={exportParams} />
            {canCreate && <Button onClick={() => setCreating(true)}>{t("items.new")}</Button>}
          </>
        }
      />
      <FilterBar
        resource="items"
        source={filter.source}
        tree={filter.tree}
        onChange={(tree) => {
          filter.setTree(tree);
          setPage(1);
        }}
        presets={presets}
        quickFields={["category", "criticality", "stock_policy", "supply_policy"]}
        count={t("filters.results", { count: data?.count ?? 0 })}
        preview={async (tree: ConditionTree) => {
          const { data: rows } = await api.GET("/api/v1/items/", {
            params: { query: listQuery({ ...params, page: 1, where: whereOf(tree) }) },
          });
          return rows?.count ?? 0;
        }}
        onText={(text) => {
          setSearch(text);
          setPage(1);
        }}
        legacy={legacyItemTree}
      />
      {search && (
        <p className="text-sm text-muted-foreground">
          {t("workOrders.searching", { text: search })}{" "}
          <button
            type="button"
            className="underline underline-offset-4"
            onClick={() => setSearch("")}
          >
            {t("filters.clearAll")}
          </button>
        </p>
      )}
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("items.empty")}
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
      {creating && <ItemCreateDialog onOpenChange={setCreating} />}
    </div>
  );
}
