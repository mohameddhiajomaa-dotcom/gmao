import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { FailurePareto } from "./api";
import { formatHours, formatMoney } from "./format";

/** Lot 22.2 : Pareto des pannes par machine (nombre) ou par coût, avec la courbe cumulée. */
export function MachinePareto({ data, currency }: { data: FailurePareto; currency: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const byCost = data.by === "cost";
  const chart = data.rows.map((row) => ({
    label: row.code,
    value: byCost ? Number(row.cost ?? 0) : row.count,
    cumulative: row.cumulative_percent,
  }));
  const title = t(byCost ? "kpis.paretoByCost" : "kpis.paretoByMachine");
  if (data.rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("kpis.noFailure")}</p>;
  }
  return (
    <div className="grid gap-3">
      {byCost && !data.labor_included && (
        <p className="text-sm text-muted-foreground">{t("kpis.costWithoutLabor")}</p>
      )}
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="label" fontSize={11} interval={0} />
            <YAxis yAxisId="value" allowDecimals={byCost} fontSize={11} width={48} />
            <YAxis
              yAxisId="share"
              orientation="right"
              domain={[0, 100]}
              unit=" %"
              fontSize={11}
              width={44}
            />
            <Tooltip />
            <Bar
              yAxisId="value"
              dataKey="value"
              name={byCost ? t("kpis.failureCost") : t("failures.count")}
              fill="var(--color-chart-1, #2563eb)"
            />
            <Line
              yAxisId="share"
              type="monotone"
              dataKey="cumulative"
              name={t("failures.cumulative")}
              stroke="var(--color-chart-3, #f59e0b)"
              dot={false}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <table aria-label={title} className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-1 pr-3 font-normal">{t("kpis.machine")}</th>
            <th className="py-1 pr-3 text-right font-normal">{t("failures.count")}</th>
            <th className="py-1 pr-3 text-right font-normal">
              {byCost ? t("kpis.failureCost") : t("failures.downtime")}
            </th>
            <th className="py-1 text-right font-normal">{t("failures.cumulative")}</th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row) => (
            <tr key={row.asset_id} className="border-b last:border-0">
              <td className="py-1 pr-3">
                <Link
                  to="/assets/$assetId"
                  params={{ assetId: row.asset_id }}
                  className="underline-offset-2 hover:underline"
                >
                  <span className="font-mono">{row.code}</span> · {row.name}
                </Link>
              </td>
              <td className="py-1 pr-3 text-right tabular-nums">{row.count}</td>
              <td className="py-1 pr-3 text-right tabular-nums">
                {byCost
                  ? formatMoney(row.cost, language, currency)
                  : formatHours(row.downtime_hours, language)}
              </td>
              <td className="py-1 text-right text-muted-foreground tabular-nums">
                {row.cumulative_percent.toLocaleString(language, { maximumFractionDigits: 1 })} %
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
