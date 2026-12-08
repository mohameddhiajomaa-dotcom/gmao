import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { formatAmount } from "@/features/kpis/format";
import { cn } from "@/lib/utils";
import { formatRate, rateTone } from "./format";
import { useOrderQuality, type QualityRow } from "./quality-api";

/** Qualité d'un BC (dès la première réception) : commandé, reçu, conforme, non conforme, à temps. */
export function OrderQualityCard({ orderId }: { orderId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data } = useOrderQuality(orderId);
  if (!data || Number(data.totals.received) === 0) return null;
  const title = t("purchasing.quality.title");
  const totals = data.totals;
  return (
    <section aria-label={title} className="grid gap-3 rounded-md border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        <div className="flex flex-wrap gap-2">
          <Badge className={cn(rateTone(totals.conformity_rate))}>
            {t("purchasing.quality.conformity")} {formatRate(totals.conformity_rate, language)}
          </Badge>
          <Badge className={cn(rateTone(totals.on_time_rate))}>
            {t("purchasing.quality.onTime")} {formatRate(totals.on_time_rate, language)}
          </Badge>
          <Badge className={cn(rateTone(totals.fill_rate))}>
            {t("purchasing.quality.fill")} {formatRate(totals.fill_rate, language)}
          </Badge>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.quality.ordered")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.quality.received")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.quality.accepted")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.quality.rejected")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.quality.onTimeQty")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">{t("purchasing.quality.late")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.quality.remaining")}
              </th>
              <th className="py-1 text-right font-medium">{t("purchasing.quality.conformity")}</th>
            </tr>
          </thead>
          <tbody>
            {data.lines.map((row) => (
              <QualityTableRow
                key={row.line ?? row.label}
                row={row}
                label={row.label ?? ""}
                language={language}
              />
            ))}
            <QualityTableRow
              row={totals}
              label={t("purchasing.quality.total")}
              language={language}
            />
          </tbody>
        </table>
      </div>
      {data.open_nonconformities > 0 && (
        <Link
          to="/purchasing/non-conformities"
          className="text-sm text-destructive underline-offset-4 hover:underline"
        >
          {t("purchasing.quality.openNonconformities", { count: data.open_nonconformities })}
        </Link>
      )}
    </section>
  );
}

function QualityTableRow({
  row,
  label,
  language,
}: {
  row: QualityRow;
  label: string;
  language: string;
}) {
  const quantity = (value: string) => formatAmount(value, language);
  return (
    <tr className="border-b tabular-nums">
      <th scope="row" className="py-1 pr-3 text-left font-normal">
        {label}
      </th>
      <td className="py-1 pr-3 text-right">{quantity(row.ordered)}</td>
      <td className="py-1 pr-3 text-right">{quantity(row.received)}</td>
      <td className="py-1 pr-3 text-right">{quantity(row.accepted)}</td>
      <td className="py-1 pr-3 text-right">
        {Number(row.rejected) > 0 ? (
          <span className="text-destructive">{quantity(row.rejected)}</span>
        ) : (
          quantity(row.rejected)
        )}
      </td>
      <td className="py-1 pr-3 text-right">{quantity(row.on_time)}</td>
      <td className="py-1 pr-3 text-right">{quantity(row.late)}</td>
      <td className="py-1 pr-3 text-right">{quantity(row.remaining)}</td>
      <td className="py-1 text-right">{formatRate(row.conformity_rate, language)}</td>
    </tr>
  );
}
