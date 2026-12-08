import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { formatTimestamp } from "@/features/audit/format";
import { useKpiSummary, periodRange } from "@/features/kpis/api";
import { formatHours, formatMoney } from "@/features/kpis/format";
import { KpiCards } from "@/features/kpis/KpiCards";
import { useWorkOrders } from "@/features/work-orders/api";
import { StatusBadge } from "@/features/work-orders/labels";
import { useMe } from "@/lib/auth/session";
import type { Asset } from "./api";

const FILTERS = ["open", "closed", "all"] as const;
type Filter = (typeof FILTERS)[number];

/** Historique OT (SPEC 14, E34) : indicateurs sur 12 mois et OT de l'actif et de ses composants. */
export function WorkHistoryTab({ asset }: { asset: Asset }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const currency = me?.organisation?.currency ?? "TND";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const [filter, setFilter] = useState<Filter>("all");
  const { data: summary } = useKpiSummary({ asset: asset.id, ...periodRange("last12m") });
  const { data, isPending } = useWorkOrders({
    asset: asset.id,
    pageSize: 50,
    ordering: "-created_at",
    open: filter === "open",
    closed: filter === "closed",
  });
  const rows = data?.results ?? [];
  return (
    <div className="grid gap-6">
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("kpis.last12Months")}</h2>
        {summary ? (
          <KpiCards summary={summary} />
        ) : (
          <p className="text-muted-foreground">{t("common.loading")}</p>
        )}
      </section>
      <section className="grid gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">{t("assets.workHistory.title")}</h2>
          <div className="flex gap-1" role="group" aria-label={t("assets.workHistory.filter")}>
            {FILTERS.map((value) => (
              <Button
                key={value}
                size="sm"
                variant={filter === value ? "default" : "outline"}
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
              >
                {t(`assets.workHistory.filters.${value}`)}
              </Button>
            ))}
          </div>
        </div>
        {isPending ? (
          <p className="text-muted-foreground">{t("common.loading")}</p>
        ) : rows.length === 0 ? (
          <p className="text-muted-foreground">{t("assets.workHistory.empty")}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1 pr-3 font-medium">{t("workOrders.code")}</th>
                  <th className="py-1 pr-3 font-medium">{t("workOrders.titleField")}</th>
                  <th className="py-1 pr-3 font-medium">{t("workOrders.type")}</th>
                  <th className="py-1 pr-3 font-medium">{t("workOrders.status")}</th>
                  <th className="py-1 pr-3 font-medium">{t("assets.workHistory.started")}</th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("assets.workHistory.downtime")}
                  </th>
                  <th className="py-1 text-right font-medium">{t("assets.workHistory.cost")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id} className="border-b">
                    <td className="py-1 pr-3 font-mono">
                      <Link
                        to="/work-orders/$workOrderId"
                        params={{ workOrderId: row.id }}
                        className="underline-offset-2 hover:underline"
                      >
                        {row.code}
                      </Link>
                    </td>
                    <td className="py-1 pr-3">
                      {row.title}
                      {row.asset !== asset.id && row.asset_code && (
                        <span className="text-muted-foreground"> · {row.asset_code}</span>
                      )}
                    </td>
                    <td className="py-1 pr-3">{row.wo_type_label}</td>
                    <td className="py-1 pr-3">
                      <StatusBadge status={row.status} />
                    </td>
                    <td className="py-1 pr-3">
                      {row.actual_start
                        ? formatTimestamp(row.actual_start, language, timeZone)
                        : "—"}
                    </td>
                    <td className="py-1 pr-3 text-right tabular-nums">
                      {formatHours(row.downtime_hours, language)}
                    </td>
                    <td className="py-1 text-right tabular-nums">
                      {formatMoney(row.total_cost, language, currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data && data.count > rows.length && (
              <p className="pt-2 text-sm text-muted-foreground">
                {t("assets.workHistory.more", { shown: rows.length, count: data.count })}
              </p>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
