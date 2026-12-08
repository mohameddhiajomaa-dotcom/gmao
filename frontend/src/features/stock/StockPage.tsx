import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { PageHeader } from "@/components/page/PageHeader";
import { StatTiles } from "@/components/page/StatTiles";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { FilterBar } from "@/features/filters/FilterBar";
import { useListFilter, whereOf } from "@/features/filters/list-filter";
import { ToggleChip } from "@/features/filters/ToggleChip";
import { sameTree, type ConditionTree } from "@/features/filters/types";
import { formatAmount } from "@/features/kpis/format";
import { api } from "@/lib/api/client";
import { usePermission } from "@/lib/auth/permissions";
import { useStock, useStockSummary, type ItemStock } from "./api";
import { MovementDialog, type MovementKind } from "./MovementDialogs";

const SOON_DAYS = 30;

/** Lots qui périment dans les 30 jours (ou déjà périmés). */
function expiringLots(line: ItemStock) {
  const limit = new Date();
  limit.setDate(limit.getDate() + SOON_DAYS);
  return line.lots.filter(
    (lot) => lot.expires_on && new Date(`${lot.expires_on}T00:00:00`) <= limit,
  );
}

/** Soldes par article et par magasin (SPEC 10.3) ; mouvements selon les droits. */
export type StockSearch = { alert?: "below_reorder_point" | "below_safety_stock" };

const tile = (field: string, operator: string, value?: unknown): ConditionTree => ({
  op: "and",
  rules: [{ field, operator, value }],
});
const SAFETY = tile("alert", "in", ["safety"]);
const REORDER = tile("alert", "in", ["reorder"]);
const EXPIRING = tile("expiring", "is_true");
const OTHER_MOVES: MovementKind[] = ["receive", "transfer", "adjust", "scrap"];

/** Soldes par article et par magasin ; `search.alert` ouvre la liste filtrée sur un seuil (depuis
 * l'accueil, lot 12.2), lignes sans stock comprises. Bloc 5.1 (E64) : tuiles, une seule barre de
 * filtres, « Sortie » + « Autre mouvement ». */
export function StockPage({ search: initial = {} }: { search?: StockSearch }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [inStock, setInStock] = useState(!initial.alert);
  const [dialog, setDialog] = useState<MovementKind | null>(null);
  const filter = useListFilter(
    "stock",
    undefined,
    initial.alert === "below_safety_stock"
      ? SAFETY
      : initial.alert === "below_reorder_point"
        ? REORDER
        : undefined,
  );
  const params = { page, where: filter.where, search, inStock };
  const { data, isPending } = useStock(params);
  const { data: summary } = useStockSummary({ where: filter.where, inStock, search });
  const can: Record<MovementKind, boolean> = {
    receive: usePermission("inventory.receive_stock"),
    issue: usePermission("inventory.issue_stock"),
    transfer: usePermission("inventory.transfer_stock"),
    adjust: usePermission("inventory.adjust_stock"),
    scrap: usePermission("inventory.adjust_stock"),
  };
  const others = OTHER_MOVES.filter((kind) => can[kind]);
  const qty = (value: string) => formatAmount(value, language).replace(/,000$/, "");
  const setTree = (tree: ConditionTree) => {
    filter.setTree(tree);
    setPage(1);
  };
  const toggleTile = (target: ConditionTree) => {
    // Un seuil s'examine sur toutes les lignes, y compris celles à zéro.
    if (!sameTree(filter.tree, target)) setInStock(false);
    setTree(sameTree(filter.tree, target) ? { op: "and", rules: [] } : target);
  };

  const columns: ColumnDef<ItemStock>[] = [
    {
      accessorKey: "item_code",
      header: t("stock.item"),
      cell: ({ row }) => (
        <span className="grid leading-tight">
          <Link
            to="/items/$itemId"
            params={{ itemId: row.original.item }}
            className="font-medium underline-offset-4 hover:underline"
          >
            {row.original.item_name}
          </Link>
          <span className="font-mono text-xs text-muted-foreground">{row.original.item_code}</span>
        </span>
      ),
    },
    {
      accessorKey: "warehouse_code",
      header: t("stock.warehouse"),
      cell: ({ row }) => (
        <span className="grid leading-tight">
          <span className="font-mono">{row.original.warehouse_code}</span>
          {row.original.default_bin_code && (
            <span className="font-mono text-xs text-muted-foreground">
              {row.original.default_bin_code}
            </span>
          )}
        </span>
      ),
    },
    {
      accessorKey: "qty_on_hand",
      header: t("stock.onHand"),
      cell: ({ row }) => `${qty(row.original.qty_on_hand)} ${row.original.stock_unit}`,
    },
    {
      accessorKey: "qty_reserved",
      header: t("stock.reserved"),
      cell: ({ row }) => qty(row.original.qty_reserved),
    },
    {
      accessorKey: "qty_available",
      header: t("stock.available"),
      cell: ({ row }) => (
        <div className="flex flex-wrap items-center gap-1">
          <span className="font-medium">{qty(row.original.qty_available)}</span>
          {row.original.below_safety_stock ? (
            <Badge variant="destructive">{t("stock.belowSafetyStock")}</Badge>
          ) : row.original.below_reorder_point ? (
            <Badge variant="secondary" title={t("stock.belowReorderPointHint")}>
              {t("stock.belowReorderPoint")}
            </Badge>
          ) : null}
        </div>
      ),
    },
    {
      accessorKey: "qty_on_order",
      header: t("stock.onOrder"),
      cell: ({ row }) => qty(row.original.qty_on_order),
    },
    {
      accessorKey: "value",
      header: t("stock.value"),
      cell: ({ row }) => (
        <span className="grid leading-tight">
          <span>{formatAmount(row.original.value, language)}</span>
          <span className="text-xs text-muted-foreground">
            {t("stock.atAverageCost", { cost: formatAmount(row.original.average_cost, language) })}
          </span>
        </span>
      ),
    },
    {
      id: "lots",
      header: t("stock.lots"),
      cell: ({ row }) => {
        const soon = expiringLots(row.original);
        return soon.length > 0 ? (
          <Badge variant="destructive">{t("stock.expiringSoon", { count: soon.length })}</Badge>
        ) : (
          row.original.lots.length || ""
        );
      },
    },
    {
      accessorKey: "supply_policy",
      header: t("stock.policy"),
      cell: ({ row }) => (
        <span className="text-xs text-muted-foreground">
          {t(`classification.policies.${row.original.supply_policy}`)}
        </span>
      ),
    },
  ];

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("stock.title")}
        description={t("stock.subtitle")}
        actions={
          <>
            {others.length > 0 && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline">
                    {t("stock.otherMovement")}
                    <ChevronDown className="size-4" aria-hidden />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  {others.map((kind) => (
                    <DropdownMenuItem key={kind} onSelect={() => setDialog(kind)}>
                      {t(`stock.actions.${kind}`)}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            )}
            {can.issue && (
              <Button onClick={() => setDialog("issue")}>{t("stock.actions.issue")}</Button>
            )}
          </>
        }
      ></PageHeader>
      <StatTiles
        tiles={[
          {
            id: "value",
            label: t("stock.tiles.value"),
            value: summary ? formatAmount(summary.value, language) : "…",
            hint: t("stock.tiles.valueHint"),
          },
          {
            id: "safety",
            label: t("stock.belowSafetyStock"),
            value: summary?.below_safety ?? "…",
            tone: summary?.below_safety ? "red" : "default",
            active: sameTree(filter.tree, SAFETY),
            onClick: () => toggleTile(SAFETY),
          },
          {
            id: "reorder",
            label: t("stock.belowReorderPoint"),
            value: summary?.below_reorder ?? "…",
            tone: summary?.below_reorder ? "orange" : "default",
            active: sameTree(filter.tree, REORDER),
            onClick: () => toggleTile(REORDER),
          },
          {
            id: "expiring",
            label: t("stock.tiles.expiring"),
            value: summary?.expiring ?? "…",
            tone: summary?.expiring ? "orange" : "default",
            active: sameTree(filter.tree, EXPIRING),
            onClick: () => toggleTile(EXPIRING),
          },
        ]}
      />
      <FilterBar
        resource="stock"
        source={filter.source}
        tree={filter.tree}
        onChange={setTree}
        quickFields={["warehouse", "category", "supply_policy", "criticality"]}
        count={t("filters.results", { count: data?.count ?? 0 })}
        preview={async (tree: ConditionTree) => {
          const { data: rows } = await api.GET("/api/v1/stock/", {
            params: {
              query: {
                where: whereOf(tree),
                in_stock: inStock || undefined,
                search: search || undefined,
                page_size: 1,
              },
            },
          });
          return rows?.count ?? 0;
        }}
        onText={(text) => {
          setSearch(text);
          setPage(1);
        }}
        toggles={
          <ToggleChip
            label={t("stock.inStockOnly")}
            pressed={inStock}
            onChange={(value) => {
              setInStock(value);
              setPage(1);
            }}
          />
        }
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
        emptyLabel={t("stock.empty")}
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
      {dialog && <MovementDialog kind={dialog} onClose={() => setDialog(null)} />}
    </div>
  );
}
