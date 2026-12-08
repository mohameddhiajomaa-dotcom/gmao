import { Link } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { PageHeader } from "@/components/page/PageHeader";
import { StatTiles } from "@/components/page/StatTiles";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatAmount } from "@/features/kpis/format";
import { errorMessage } from "@/features/purchasing/messages";
import { usePermission } from "@/lib/auth/permissions";
import { formatDay } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  REASONS,
  useCreateRequests,
  useProposals,
  type ProposalReason,
  type ProposalRow,
} from "./replenishment-api";

const norm = (value: string) => value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Propositions de réapprovisionnement (SPEC 10.4, 11.4) : ce qui est à commander aujourd'hui ;
 * bloc 5.2 (E65) : une tuile par motif, un tableau unique filtrable, une barre de sélection.
 * « Créer les DA » pour les lignes cochées (DA brouillon). */
export function ProposalsPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [reason, setReason] = useState<ProposalReason | "">("");
  const [warehouse, setWarehouse] = useState("");
  const [supplier, setSupplier] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const canCreate = usePermission("purchasing.add_purchaserequest");
  const { data: rows = [], isPending } = useProposals({ warehouse: "" });
  const create = useCreateRequests();

  const warehouses = useMemo(
    () => [...new Set(rows.map((row) => row.warehouse_code ?? ""))].filter(Boolean).sort(),
    [rows],
  );
  const suppliers = useMemo(
    () => [...new Set(rows.map((row) => row.main_supplier_name ?? ""))].filter(Boolean).sort(),
    [rows],
  );
  const visible = rows
    .filter((row) => !reason || row.reason === reason)
    .filter((row) => !warehouse || row.warehouse_code === warehouse)
    .filter((row) => !supplier || row.main_supplier_name === supplier)
    .filter(
      (row) =>
        !search ||
        norm(`${row.item_code} ${row.item_name} ${row.work_order_code ?? ""}`).includes(
          norm(search),
        ),
    )
    .sort((a, b) => REASONS.indexOf(a.reason) - REASONS.indexOf(b.reason));
  const selectable = visible.filter((row) => row.open_request === null);
  const allChecked = selectable.length > 0 && selectable.every((row) => selected.has(row.key));

  const toggle = (key: string, on: boolean) => {
    const next = new Set(selected);
    if (on) next.add(key);
    else next.delete(key);
    setSelected(next);
  };
  const toggleAll = (on: boolean) => {
    const next = new Set(selected);
    for (const row of selectable) {
      if (on) next.add(row.key);
      else next.delete(row.key);
    }
    setSelected(next);
  };
  const submit = () =>
    create.mutate([...selected], {
      onSuccess: (created) => {
        setSelected(new Set());
        toast.success(t("proposals.created", { count: created.length }));
      },
      onError: (error) => toast.error(errorMessage(error, t("proposals.createFailed"))),
    });
  const present = REASONS.filter((value) => rows.some((row) => row.reason === value));

  return (
    <div className="grid gap-4 pb-16">
      <PageHeader
        title={t("proposals.title")}
        description={t("proposals.subtitle")}
        actions={
          <Link
            to="/stock/replenishment/settings"
            className="text-sm text-primary underline-offset-4 hover:underline"
          >
            {t("replenishment.settingsLink")}
          </Link>
        }
      ></PageHeader>
      {present.length > 0 && (
        <StatTiles
          tiles={present.map((value) => ({
            id: value,
            label: t(`proposals.reasonsShort.${value}`),
            value: rows.filter((row) => row.reason === value).length,
            tone: value === "SAFETY_STOCK" ? ("red" as const) : ("default" as const),
            hint: t("proposals.linesHint"),
            active: reason === value,
            onClick: () => setReason(reason === value ? "" : value),
          }))}
        />
      )}
      <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-card p-3">
        <Input
          type="search"
          className="h-9 w-64"
          aria-label={t("common.search")}
          placeholder={`${t("common.search")}…`}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <NativeSelect
          aria-label={t("stock.warehouse")}
          value={warehouse}
          onChange={(event) => setWarehouse(event.target.value)}
        >
          <NativeSelectOption value="">{t("stock.allWarehouses")}</NativeSelectOption>
          {warehouses.map((code) => (
            <NativeSelectOption key={code} value={code}>
              {code}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={t("proposals.supplier")}
          value={supplier}
          onChange={(event) => setSupplier(event.target.value)}
        >
          <NativeSelectOption value="">{t("proposals.allSuppliers")}</NativeSelectOption>
          {suppliers.map((name) => (
            <NativeSelectOption key={name} value={name}>
              {name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <span role="status" className="ml-auto text-sm font-medium">
          {t("proposals.shown", { count: visible.length })}
        </span>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : visible.length === 0 ? (
        <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
          {t("proposals.empty")}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm" aria-label={t("proposals.title")}>
            <thead className="bg-muted/40">
              <tr className="text-left text-muted-foreground">
                {canCreate && (
                  <th className="w-8 px-3 py-2">
                    <Checkbox
                      aria-label={t("proposals.selectAll")}
                      checked={allChecked}
                      disabled={selectable.length === 0}
                      onCheckedChange={(value) => toggleAll(value === true)}
                    />
                  </th>
                )}
                <th className="px-3 py-2 font-medium">{t("proposals.item")}</th>
                <th className="px-3 py-2 font-medium">{t("proposals.reason")}</th>
                <th className="px-3 py-2 font-medium">{t("stock.warehouse")}</th>
                <th className="px-3 py-2 text-right font-medium">{t("stock.available")}</th>
                <th className="px-3 py-2 text-right font-medium">{t("stock.onOrder")}</th>
                <th className="px-3 py-2 text-right font-medium">{t("proposals.threshold")}</th>
                <th className="px-3 py-2 text-right font-medium">{t("proposals.quantity")}</th>
                <th className="px-3 py-2 font-medium">{t("proposals.neededBy")}</th>
                <th className="px-3 py-2 font-medium">{t("proposals.supplier")}</th>
                <th className="px-3 py-2 font-medium">{t("proposals.openRequest")}</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((row) => (
                <ProposalLine
                  key={row.key}
                  row={row}
                  language={language}
                  selectable={canCreate}
                  checked={selected.has(row.key)}
                  onToggle={toggle}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {canCreate && selected.size > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-20 border-t bg-background/95 px-4 py-3 shadow-lg backdrop-blur">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3">
            <span className="text-sm font-medium">
              {t("proposals.selectedCount", { count: selected.size })}
            </span>
            <span className="flex gap-2">
              <Button variant="ghost" onClick={() => setSelected(new Set())}>
                {t("proposals.clearSelection")}
              </Button>
              <Button disabled={create.isPending} onClick={submit}>
                {t("proposals.createRequests", { count: selected.size })}
              </Button>
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

function ProposalLine({
  row,
  language,
  selectable,
  checked,
  onToggle,
}: {
  row: ProposalRow;
  language: string;
  selectable: boolean;
  checked: boolean;
  onToggle: (key: string, on: boolean) => void;
}) {
  const { t } = useTranslation();
  const urgent = row.reason === "SAFETY_STOCK";
  return (
    <tr className={cn("border-t tabular-nums", urgent && "bg-red-50/60 dark:bg-red-950/20")}>
      {selectable && (
        <td className="px-3 py-2">
          {row.open_request === null && (
            <Checkbox
              aria-label={t("proposals.select", { code: row.item_code })}
              checked={checked}
              onCheckedChange={(value) => onToggle(row.key, value === true)}
            />
          )}
        </td>
      )}
      <td className="px-3 py-2">
        <span className="grid leading-tight">
          <Link
            to="/items/$itemId"
            params={{ itemId: row.item }}
            className="font-medium underline-offset-4 hover:underline"
          >
            {row.item_name}
          </Link>
          <span className="font-mono text-xs text-muted-foreground">
            {row.item_code}
            {row.work_order_code && ` · ${row.work_order_code}`}
          </span>
        </span>
      </td>
      <td className="px-3 py-2">
        <span className="flex flex-wrap items-center gap-1">
          <Badge variant={urgent ? "destructive" : "outline"}>
            {t(`proposals.reasonsShort.${row.reason}`)}
          </Badge>
          {urgent && <span className="text-xs text-red-700">{t("proposals.urgent")}</span>}
        </span>
      </td>
      <td className="px-3 py-2 font-mono">{row.warehouse_code ?? t("proposals.toWorkOrder")}</td>
      <td className="px-3 py-2 text-right">{formatAmount(row.qty_available, language)}</td>
      <td className="px-3 py-2 text-right">{formatAmount(row.qty_on_order, language)}</td>
      <td className="px-3 py-2 text-right">{formatAmount(row.threshold, language)}</td>
      <td className="px-3 py-2 text-right font-semibold">
        {formatAmount(row.proposed_qty, language)}
        {row.pack_stock_qty && Number(row.pack_stock_qty) > 1 && (
          <span className="block text-xs font-normal text-muted-foreground">
            {t("proposals.byPack", {
              pack: formatAmount(row.pack_stock_qty, language).replace(/,000$/, ""),
            })}
          </span>
        )}
      </td>
      <td className="px-3 py-2">{row.needed_by ? formatDay(row.needed_by, language) : ""}</td>
      <td className="px-3 py-2">{row.main_supplier_name ?? ""}</td>
      <td className="px-3 py-2">
        {row.open_request ? (
          <Link
            to="/purchasing/requests/$requestId"
            params={{ requestId: row.open_request.id }}
            className="font-mono underline-offset-4 hover:underline"
          >
            {row.open_request.code}
          </Link>
        ) : (
          ""
        )}
      </td>
    </tr>
  );
}
