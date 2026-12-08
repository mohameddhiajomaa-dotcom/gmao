import { useTranslation } from "react-i18next";
import {
  Bar,
  ComposedChart,
  Line,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CostsByMonthRow } from "./api";
import { formatAmount, formatMonth } from "./format";

const SERIES = [
  { key: "labor", color: "var(--chart-1)" },
  { key: "parts", color: "var(--chart-2)" },
  { key: "services", color: "var(--chart-3)" },
] as const;

/** Coûts par mois (MO, pièces, sous-traitance empilés), puis le même tableau en clair : la perte
 *  de production y figure à part. Sans droit sur la main-d'œuvre (E56), le serveur la renvoie
 *  vide : la série disparaît et le total devient « hors main-d'œuvre ». */
export function CostsChart({ rows }: { rows: CostsByMonthRow[] }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const hidden = rows.length > 0 && rows.every((row) => row.labor == null);
  const series = hidden ? SERIES.filter((serie) => serie.key !== "labor") : SERIES;
  const total = (row: CostsByMonthRow) =>
    hidden ? Number(row.parts) + Number(row.services) : row.total;
  const data = rows.map((row) => ({
    month: formatMonth(row.month, language),
    labor: Number(row.labor),
    parts: Number(row.parts),
    services: Number(row.services),
    total: Number(total(row)),
  }));
  const sum = (pick: (row: CostsByMonthRow) => unknown) =>
    rows.reduce((value, row) => value + Number(pick(row) ?? 0), 0);
  return (
    <div className="grid gap-4">
      <div className="h-64 w-full" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="month" fontSize={12} />
            <YAxis fontSize={12} width={70} />
            <Tooltip formatter={(value) => formatAmount(Number(value), language)} />
            <Legend />
            {series.map((serie) => (
              <Bar
                key={serie.key}
                dataKey={serie.key}
                name={t(`kpis.cost.${serie.key}`)}
                stackId="costs"
                fill={serie.color}
              />
            ))}
            <Line
              type="monotone"
              dataKey="total"
              name={t(hidden ? "kpis.cost.totalWithoutLabor" : "kpis.cost.total")}
              stroke="var(--foreground)"
              strokeDasharray="4 3"
              dot={false}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="overflow-x-auto">
        <table aria-label={t("kpis.costsByMonth")} className="w-full text-sm">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("kpis.month")}</th>
              {series.map((serie) => (
                <th key={serie.key} className="py-1 pr-3 text-right font-medium">
                  {t(`kpis.cost.${serie.key}`)}
                </th>
              ))}
              <th className="py-1 pr-3 text-right font-medium">
                {t(hidden ? "kpis.cost.totalWithoutLabor" : "kpis.cost.total")}
              </th>
              <th className="py-1 text-right font-medium">{t("kpis.productionLoss")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.month} className="border-b tabular-nums">
                <td className="py-1 pr-3">{formatMonth(row.month, language)}</td>
                {series.map((serie) => (
                  <td key={serie.key} className="py-1 pr-3 text-right">
                    {formatAmount(row[serie.key], language)}
                  </td>
                ))}
                <td className="py-1 pr-3 text-right font-medium">
                  {formatAmount(total(row), language)}
                </td>
                <td className="py-1 text-right text-muted-foreground">
                  {formatAmount(row.production_loss, language)}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t font-semibold tabular-nums">
              <td className="py-1 pr-3">{t("table.total")}</td>
              {series.map((serie) => (
                <td key={serie.key} className="py-1 pr-3 text-right">
                  {formatAmount(
                    sum((row) => row[serie.key]),
                    language,
                  )}
                </td>
              ))}
              <td className="py-1 pr-3 text-right">{formatAmount(sum(total), language)}</td>
              <td className="py-1 text-right">
                {formatAmount(
                  sum((row) => row.production_loss),
                  language,
                )}
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}
