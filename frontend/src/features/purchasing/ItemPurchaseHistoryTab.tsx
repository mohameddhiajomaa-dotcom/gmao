import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatAmount } from "@/features/kpis/format";
import { formatCost, formatDay } from "@/lib/format";
import { formatPrice, formatRate } from "./format";
import { TrackingStatusBadge } from "./labels";
import { useItemPurchaseHistory, type HistoryParams } from "./quality-api";
import type { LineTrackingStatus } from "./tracking-api";

/** Onglet « Historique des commandes » d'un article : synthèse par fournisseur, puis chaque ligne
 * de BC avec son prix dans la devise du BC et son coût en TND. */
export function ItemPurchaseHistoryTab({
  itemId,
  onShowRanking,
}: {
  itemId: string;
  onShowRanking?: () => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [params, setParams] = useState<HistoryParams>({ page: 1 });
  const { data } = useItemPurchaseHistory(itemId, params);
  // Les fournisseurs du filtre : ceux de l'historique complet (même requête sans filtre).
  const { data: unfiltered } = useItemPurchaseHistory(itemId, { page: 1 });
  const suppliers = (unfiltered?.by_supplier ?? []).map((row) => ({
    id: row.supplier,
    name: row.supplier_name,
  }));
  const summary = data?.by_supplier ?? [];
  const tnd = (value: string | null | undefined) =>
    value == null ? "—" : `${formatCost(value, language)} TND`;
  const day = (value: string | null | undefined) => (value ? formatDay(value, language) : "—");

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="grid gap-1">
          {t("purchasing.orders.supplier")}
          <NativeSelect
            value={params.supplier ?? ""}
            onChange={(event) => setParams({ ...params, supplier: event.target.value, page: 1 })}
          >
            <NativeSelectOption value="">
              {t("purchasing.tracking.allSuppliers")}
            </NativeSelectOption>
            {suppliers.map((supplier) => (
              <NativeSelectOption key={supplier.id} value={supplier.id}>
                {supplier.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </label>
        <label className="grid gap-1">
          {t("purchasing.evaluation.from")}
          <Input
            type="date"
            className="w-44"
            value={params.from ?? ""}
            onChange={(event) => setParams({ ...params, from: event.target.value, page: 1 })}
          />
        </label>
        <label className="grid gap-1">
          {t("purchasing.evaluation.to")}
          <Input
            type="date"
            className="w-44"
            value={params.to ?? ""}
            onChange={(event) => setParams({ ...params, to: event.target.value, page: 1 })}
          />
        </label>
        {onShowRanking && (
          <Button variant="link" className="ml-auto" onClick={onShowRanking}>
            {t("purchasing.itemHistory.showRanking")}
          </Button>
        )}
      </div>

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.itemHistory.bySupplier")}</h2>
        {summary.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("purchasing.itemHistory.empty")}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm" aria-label={t("purchasing.itemHistory.bySupplier")}>
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.itemHistory.orders")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.quality.ordered")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.quality.accepted")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.quality.rejected")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.evaluation.onTime")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.evaluation.conformity")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.itemHistory.avgCost")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.itemHistory.lastCost")}
                  </th>
                  <th className="py-1 font-medium">{t("purchasing.itemHistory.lastOrder")}</th>
                </tr>
              </thead>
              <tbody>
                {summary.map((row) => (
                  <tr key={row.supplier} className="border-b tabular-nums">
                    <td className="py-1 pr-3">
                      <Link
                        to="/companies/$companyId"
                        params={{ companyId: row.supplier }}
                        className="text-primary underline-offset-4 hover:underline"
                      >
                        {row.supplier_name}
                      </Link>
                    </td>
                    <td className="py-1 pr-3 text-right">{row.orders}</td>
                    <td className="py-1 pr-3 text-right">
                      {formatAmount(row.quantity_ordered, language)}
                    </td>
                    <td className="py-1 pr-3 text-right">
                      {formatAmount(row.quantity_accepted, language)}
                    </td>
                    <td className="py-1 pr-3 text-right">
                      {formatAmount(row.quantity_rejected, language)}
                    </td>
                    <td className="py-1 pr-3 text-right">
                      {formatRate(row.on_time_rate, language)}
                    </td>
                    <td className="py-1 pr-3 text-right">
                      {formatRate(row.conformity_rate, language)}
                    </td>
                    <td className="py-1 pr-3 text-right">{tnd(row.avg_cost_tnd)}</td>
                    <td className="py-1 pr-3 text-right">
                      {formatPrice(row.last_cost_tnd, language, "TND")}
                    </td>
                    <td className="py-1">{day(row.last_ordered_on)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.itemHistory.lines")}</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label={t("purchasing.itemHistory.lines")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.order")}</th>
                <th className="py-1 pr-3 font-medium">{t("purchasing.orders.orderedOn")}</th>
                <th className="py-1 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.quality.ordered")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.quality.accepted")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.quality.rejected")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.receipts.orderPrice")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.receipts.unitCostTnd")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.itemHistory.amountTnd")}
                </th>
                <th className="py-1 pr-3 font-medium">{t("purchasing.itemHistory.delivery")}</th>
                <th className="py-1 font-medium">{t("purchasing.tracking.tracking")}</th>
              </tr>
            </thead>
            <tbody>
              {(data?.results ?? []).map((row, index) => (
                <tr key={`${row.order_id}-${index}`} className="border-b tabular-nums">
                  <td className="py-1 pr-3">
                    <Link
                      to="/purchasing/orders/$orderId"
                      params={{ orderId: row.order_id }}
                      className="font-mono underline-offset-4 hover:underline"
                    >
                      {row.order_code}
                    </Link>
                    <span className="block text-xs text-muted-foreground">{row.site_code}</span>
                  </td>
                  <td className="py-1 pr-3">{day(row.ordered_on)}</td>
                  <td className="py-1 pr-3">{row.supplier_name}</td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(row.quantity_ordered, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(row.quantity_accepted, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {Number(row.quantity_rejected) > 0
                      ? formatAmount(row.quantity_rejected, language)
                      : "—"}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatPrice(row.unit_price, language, row.currency)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatPrice(row.unit_cost_tnd, language, "TND")}
                  </td>
                  <td className="py-1 pr-3 text-right">{tnd(row.amount_tnd)}</td>
                  <td className="py-1 pr-3">
                    {row.on_time == null ? (
                      row.delay_days > 0 ? (
                        <Badge className="bg-destructive/10 text-destructive">
                          {t("purchasing.itemHistory.lateBy", { count: row.delay_days })}
                        </Badge>
                      ) : (
                        "—"
                      )
                    ) : row.on_time ? (
                      <Badge className="bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100">
                        {t("purchasing.itemHistory.onTime")}
                      </Badge>
                    ) : (
                      <Badge className="bg-destructive/10 text-destructive">
                        {t("purchasing.itemHistory.lateBy", { count: row.delay_days })}
                      </Badge>
                    )}
                  </td>
                  <td className="py-1">
                    <TrackingStatusBadge status={row.tracking_status as LineTrackingStatus | ""} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data && data.count > (data.results?.length ?? 0) && (
          <div className="flex gap-2 text-sm">
            <Button
              variant="ghost"
              size="sm"
              disabled={!data.previous}
              onClick={() => setParams({ ...params, page: (params.page ?? 1) - 1 })}
            >
              {t("common.previous")}
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={!data.next}
              onClick={() => setParams({ ...params, page: (params.page ?? 1) + 1 })}
            >
              {t("common.next")}
            </Button>
          </div>
        )}
      </section>
    </div>
  );
}
