import { useTranslation } from "react-i18next";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useAdvancedKpis, useStockAnalyses, type KpiFilters } from "./api";
import { EMPTY, formatMoney, formatRatio } from "./format";

type Card = { key: string; label: string; value: string; hint?: string };

/** Page Indicateurs › « Préventif, backlog, stock, fournisseurs » (lot 25.1, SPEC 14, 02 § 18). */
export function AdvancedCards({ filters, enabled }: { filters: KpiFilters; enabled: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const currency = me?.organisation?.currency ?? "TND";
  const canStock = usePermission("inventory.view_stockmovement");
  const { data } = useAdvancedKpis(filters, enabled);
  const { data: stock } = useStockAnalyses(filters.site, 12, enabled && canStock);
  if (!data) return null;
  // Backlog et fournisseurs se lisent sur le site : un filtre machine ou emplacement ne s'y applique pas.
  const siteWide = filters.asset || filters.location ? ` ${t("advancedKpis.siteWide")}` : "";
  const ratio = (value: string | number | null | undefined) =>
    value == null ? EMPTY : formatRatio(Number(value), language);
  const cards: Card[] = [
    {
      key: "preventive",
      label: t("advancedKpis.preventiveShare"),
      value: ratio(data.preventive.preventive_share),
      hint: t("advancedKpis.preventiveHint", {
        preventive: Number(data.preventive.preventive_hours),
        corrective: Number(data.preventive.corrective_hours),
      }),
    },
    {
      key: "pm",
      label: t("advancedKpis.pmRate"),
      value: ratio(data.pm.rate),
      hint: t("advancedKpis.pmHint", { onTime: data.pm.on_time, due: data.pm.due }),
    },
    {
      key: "backlog",
      label: `${t("advancedKpis.backlogWeeks")}${siteWide}`,
      value:
        data.backlog.weeks == null
          ? EMPTY
          : t("advancedKpis.weeks", {
              count: Number(data.backlog.weeks),
              value: new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(
                Number(data.backlog.weeks),
              ),
            }),
      hint: [
        t("advancedKpis.backlogHint", {
          hours: Number(data.backlog.remaining_hours),
          capacity: Number(data.backlog.weekly_capacity),
        }),
        data.backlog.without_estimate
          ? t("advancedKpis.withoutEstimate", { count: data.backlog.without_estimate })
          : "",
      ]
        .filter(Boolean)
        .join(" · "),
    },
    {
      key: "suppliers",
      label: `${t("advancedKpis.onTime")}${siteWide}`,
      value: ratio(data.suppliers.on_time_rate),
      hint: t("advancedKpis.onTimeHint", { count: data.suppliers.received_lines }),
    },
  ];
  if (stock) {
    cards.push(
      {
        key: "stock-value",
        label: t("advancedKpis.stockValue"),
        value: formatMoney(stock.value, language, currency),
      },
      {
        key: "rotation",
        label: t("advancedKpis.rotation"),
        value: stock.rotation.rate == null ? EMPTY : `${Number(stock.rotation.rate)}`,
        hint: t("advancedKpis.rotationHint"),
      },
      {
        key: "service",
        label: t("advancedKpis.serviceRate"),
        value: ratio(stock.service.rate),
        hint: t("advancedKpis.serviceHint", { count: stock.service.stockouts }),
      },
    );
  }
  return (
    <section className="grid gap-2" aria-labelledby="advanced-kpis">
      <h2 id="advanced-kpis" className="text-lg font-semibold">
        {t("advancedKpis.title")}
      </h2>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {cards.map((card) => (
          <div key={card.key} className="grid gap-1 rounded-lg border p-3">
            <dt className="text-sm text-muted-foreground">{card.label}</dt>
            <dd className="text-xl font-semibold tabular-nums">{card.value}</dd>
            {card.hint && <dd className="text-xs text-muted-foreground">{card.hint}</dd>}
          </div>
        ))}
      </dl>
    </section>
  );
}
