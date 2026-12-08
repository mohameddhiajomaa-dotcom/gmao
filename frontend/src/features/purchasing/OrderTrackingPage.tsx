import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useCompanyOptions } from "@/features/companies/api";
import { formatAmount } from "@/features/kpis/format";
import { formatDay } from "@/lib/format";
import { formatPrice } from "./format";
import { DelayBadges, TrackingStatusBadge } from "./labels";
import {
  useOrderTracking,
  type LineTrackingStatus,
  type TrackedLine,
  type TrackingParams,
} from "./tracking-api";

const STATUSES: LineTrackingStatus[] = [
  "AWAITING_CONFIRMATION",
  "CONFIRMED",
  "SHIPPED",
  "AT_CUSTOMS",
  "PARTIALLY_RECEIVED",
];

/** Suivi des commandes, tous fournisseurs : l'écran de travail quotidien de l'acheteur. */
export function OrderTrackingPage() {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{t("purchasing.tracking.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("purchasing.tracking.subtitle")}</p>
      </div>
      <TrackingTable />
    </div>
  );
}

/** Lignes suivies, filtrables ; `supplier` fixe le fournisseur (onglet de la fiche tiers). */
export function TrackingTable({ supplier }: { supplier?: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [params, setParams] = useState<TrackingParams>({ supplier });
  const { data } = useOrderTracking({ ...params, supplier: supplier ?? params.supplier });
  // Tous les tiers (200 au plus), pas seulement la première page (audit, défaut 72).
  const { data: companies = [] } = useCompanyOptions();
  const rows = data?.results ?? [];
  const title = t("purchasing.tracking.title");

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        {!supplier && (
          <NativeSelect
            aria-label={t("purchasing.orders.supplier")}
            value={params.supplier ?? ""}
            onChange={(event) => setParams({ ...params, supplier: event.target.value, page: 1 })}
          >
            <NativeSelectOption value="">
              {t("purchasing.tracking.allSuppliers")}
            </NativeSelectOption>
            {companies.map((company) => (
              <NativeSelectOption key={company.id} value={company.id}>
                {company.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        )}
        <NativeSelect
          aria-label={t("purchasing.tracking.tracking")}
          value={params.tracking_status ?? ""}
          onChange={(event) =>
            setParams({
              ...params,
              tracking_status: event.target.value as LineTrackingStatus | "",
              page: 1,
            })
          }
        >
          <NativeSelectOption value="">{t("purchasing.tracking.allStatuses")}</NativeSelectOption>
          {STATUSES.map((status) => (
            <NativeSelectOption key={status} value={status}>
              {t(`purchasing.tracking.statuses.${status}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={params.late ?? false}
            onChange={(event) => setParams({ ...params, late: event.target.checked, page: 1 })}
          />
          {t("purchasing.tracking.lateOnly")}
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={params.at_risk ?? false}
            onChange={(event) => setParams({ ...params, at_risk: event.target.checked, page: 1 })}
          />
          {t("purchasing.tracking.atRiskOnly")}
        </label>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.order")}</th>
              {!supplier && (
                <th className="py-1 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
              )}
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.tracking.remaining")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.tracking.unitCostTnd")}
              </th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.promised")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.expected")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.tracking")}</th>
              <th className="py-1 font-medium">{t("purchasing.tracking.workOrders")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-3 text-muted-foreground">
                  {t("purchasing.tracking.empty")}
                </td>
              </tr>
            ) : (
              rows.map((row) => (
                <TrackedRow key={row.id} row={row} language={language} showSupplier={!supplier} />
              ))
            )}
          </tbody>
        </table>
      </div>
      {data && data.count > rows.length && (
        <div className="flex gap-2 text-sm">
          <button
            type="button"
            className="underline-offset-4 hover:underline disabled:opacity-50"
            disabled={!data.previous}
            onClick={() => setParams({ ...params, page: (params.page ?? 1) - 1 })}
          >
            {t("common.previous")}
          </button>
          <button
            type="button"
            className="underline-offset-4 hover:underline disabled:opacity-50"
            disabled={!data.next}
            onClick={() => setParams({ ...params, page: (params.page ?? 1) + 1 })}
          >
            {t("common.next")}
          </button>
        </div>
      )}
    </div>
  );
}

function TrackedRow({
  row,
  language,
  showSupplier,
}: {
  row: TrackedLine;
  language: string;
  showSupplier: boolean;
}) {
  const day = (value: string | null | undefined) => (value ? formatDay(value, language) : "—");
  return (
    <tr className="border-b tabular-nums">
      <td className="py-1 pr-3">
        <Link
          to="/purchasing/orders/$orderId"
          params={{ orderId: row.order_id }}
          className="font-mono underline-offset-4 hover:underline"
        >
          {row.order_code}
        </Link>
      </td>
      {showSupplier && <td className="py-1 pr-3">{row.supplier_name}</td>}
      <td className="py-1 pr-3">
        {row.item_code && <span className="font-mono">{row.item_code}</span>}{" "}
        {row.item_name ?? row.description}
        {row.warehouse_code && (
          <span className="block text-xs text-muted-foreground">{row.warehouse_code}</span>
        )}
      </td>
      <td className="py-1 pr-3 text-right">{formatAmount(row.remaining, language)}</td>
      <td className="py-1 pr-3 text-right">
        {formatPrice(row.unit_cost_tnd, language, "TND")}
        {row.currency !== "TND" && (
          <span className="block text-xs text-muted-foreground">
            {formatPrice(row.unit_price, language, row.currency)}
          </span>
        )}
      </td>
      <td className="py-1 pr-3">{day(row.promised_on)}</td>
      <td className="py-1 pr-3">{day(row.expected_on)}</td>
      <td className="py-1 pr-3">
        <div className="flex flex-wrap gap-1">
          <TrackingStatusBadge status={row.tracking_status} />
          <DelayBadges lateDays={row.late_days} atRisk={row.is_at_risk} />
        </div>
      </td>
      <td className="py-1">
        {row.work_orders.map((workOrder) => (
          <Link
            key={workOrder.id}
            to="/work-orders/$workOrderId"
            params={{ workOrderId: workOrder.id }}
            className="mr-2 font-mono underline-offset-4 hover:underline"
          >
            {workOrder.code}
          </Link>
        ))}
      </td>
    </tr>
  );
}
