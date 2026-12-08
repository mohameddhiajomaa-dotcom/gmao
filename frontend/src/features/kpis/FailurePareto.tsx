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
import { usePermission } from "@/lib/auth/permissions";
import type { FailureAnalysis } from "./failures-api";
import { formatHours } from "./format";

/** Pareto des défaillances par mode standard ; « À classer » à part (bloc 1.2). */
export function FailurePareto({ data }: { data: FailureAnalysis }) {
  const { t, i18n } = useTranslation();
  const canClassify = usePermission("work.change_failurecode");
  const language = i18n.resolvedLanguage ?? "fr";
  const chart = data.pareto.map((row) => ({
    label: row.to_classify ? t("failures.pending") : row.code,
    count: row.count,
  }));
  // Part cumulée de chaque mode dans le total des défaillances (bloc 4.2).
  const all = data.pareto.reduce((sum, row) => sum + row.count, 0);
  let running = 0;
  const shares = new Map<string, number>();
  for (const row of data.pareto) {
    running += row.count;
    shares.set(row.code || "pending", all ? Math.round((running / all) * 100) : 0);
  }
  const shareOf = (row: (typeof data.pareto)[number]) => shares.get(row.code || "pending") ?? 0;
  const cumulative = chart.map((point, index) => ({
    ...point,
    cumulative: shareOf(data.pareto[index]),
  }));
  return (
    <section className="grid content-start gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">{t("failures.pareto")}</h2>
        <p className="text-sm">
          <span>
            {data.classified_rate == null
              ? t("failures.noFailure")
              : t("failures.classifiedRate", { rate: data.classified_rate })}
          </span>
          {data.to_classify > 0 && (
            <>
              {" · "}
              {canClassify ? (
                <Link to="/failures/to-classify" className="underline">
                  {t("failures.toClassifyCount", { count: data.to_classify })}
                </Link>
              ) : (
                t("failures.toClassifyCount", { count: data.to_classify })
              )}
            </>
          )}
        </p>
      </div>
      {data.pareto.length > 0 && (
        <>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              {/* Bloc 4.2 : barres par mode et courbe cumulée en % (règle des 80 / 20). */}
              <ComposedChart data={cumulative} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" fontSize={11} interval={0} />
                <YAxis yAxisId="count" allowDecimals={false} fontSize={11} width={32} />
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
                  yAxisId="count"
                  dataKey="count"
                  name={t("failures.count")}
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
          <table aria-label={t("failures.pareto")} className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-3 font-normal">{t("failures.mode")}</th>
                <th className="py-1 pr-3 text-right font-normal">{t("failures.count")}</th>
                <th className="py-1 pr-3 text-right font-normal">{t("failures.downtime")}</th>
                <th className="py-1 text-right font-normal">{t("failures.cumulative")}</th>
              </tr>
            </thead>
            <tbody>
              {data.pareto.map((row) => (
                <tr key={row.code || "pending"} className="border-b last:border-0">
                  <td className="py-1 pr-3">
                    {row.to_classify ? (
                      <span className="text-amber-700 dark:text-amber-400">
                        {t("failures.pending")}
                      </span>
                    ) : (
                      <>
                        <span className="font-mono text-xs text-muted-foreground">{row.code}</span>{" "}
                        {row.mode}
                      </>
                    )}
                  </td>
                  <td className="py-1 pr-3 text-right tabular-nums">{row.count}</td>
                  <td className="py-1 pr-3 text-right tabular-nums">
                    {formatHours(row.downtime_hours, language)}
                  </td>
                  <td className="py-1 text-right text-muted-foreground tabular-nums">
                    {shareOf(row)} %
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
