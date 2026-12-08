import { useTranslation } from "react-i18next";
import { useMe } from "@/lib/auth/session";
import type { KpiSummary } from "./api";
import { formatHours, formatMoney, formatRatio } from "./format";

type Card = { key: string; label: string; value: string; hint?: string };

/** Indicateurs clés d'un périmètre : MTBF, MTTR, disponibilité, défaillances, pertes, coûts. */
export function KpiCards({
  summary,
  showResponseTime = false,
}: {
  summary: KpiSummary;
  showResponseTime?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const currency = me?.organisation?.currency ?? "TND";
  const { reliability, costs } = summary;
  const noFailure = reliability.failures === 0 ? t("kpis.noFailure") : undefined;
  const cards: Card[] = [
    {
      key: "mtbf",
      label: t("kpis.mtbf"),
      value: formatHours(reliability.mtbf_hours, language),
      hint: reliability.mtbf_hours == null ? noFailure : t("kpis.mtbfHint"),
    },
    {
      key: "mttr",
      label: t("kpis.mttr"),
      value: formatHours(reliability.mttr_hours, language),
      hint: reliability.mttr_hours == null ? noFailure : t("kpis.mttrHint"),
    },
    {
      key: "availability",
      label: t("kpis.availability"),
      value: formatRatio(reliability.availability, language),
      hint:
        reliability.availability == null
          ? t("kpis.noMachine")
          : t("kpis.operatingHours", {
              hours: formatHours(reliability.operating_hours, language),
            }),
    },
    {
      key: "failures",
      label: t("kpis.failures"),
      value: String(reliability.failures),
      hint: t("kpis.downtime", { hours: formatHours(reliability.downtime_hours, language) }),
    },
    {
      key: "loss",
      label: t("kpis.productionLoss"),
      value: formatMoney(reliability.production_loss, language, currency),
    },
    summary.labor_cost_visible
      ? {
          key: "cost",
          label: t("kpis.totalCost"),
          value: formatMoney(costs.total, language, currency),
          hint: t("kpis.workOrders", { count: costs.work_orders }),
        }
      : {
          key: "cost",
          label: t("kpis.costWithoutLabor"),
          value: formatMoney(Number(costs.parts) + Number(costs.services), language, currency),
          hint: t("kpis.laborReserved"),
        },
  ];
  if (showResponseTime) {
    cards.push({
      key: "response",
      label: t("kpis.responseTime"),
      value: formatHours(reliability.request_response_hours, language),
      hint: t("kpis.responseTimeHint"),
    });
  }
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
      {cards.map((card) => (
        <div key={card.key} className="grid gap-1 rounded-lg border p-3">
          <dt className="text-sm text-muted-foreground">{card.label}</dt>
          <dd className="text-xl font-semibold tabular-nums">{card.value}</dd>
          {card.hint && <dd className="text-xs text-muted-foreground">{card.hint}</dd>}
        </div>
      ))}
    </dl>
  );
}
