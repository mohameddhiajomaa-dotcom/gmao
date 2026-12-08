import { useTranslation } from "react-i18next";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatDay } from "@/lib/format";
import type { LoadCapacity as LoadCapacityData } from "./api";
import { LEVEL_CLASSES, loadLevel } from "./gantt";

/** Tendance sur 4 semaines par métier (bloc 6.4) : un petit graphique charge / capacité par
 *  métier, au lieu d'un histogramme « semaine × métier » illisible. */
export function LoadCapacity({ data }: { data: LoadCapacityData }) {
  const { t, i18n } = useTranslation();
  const trades = new Map<
    string,
    { code: string; name: string; rows: { week: string; load: number; capacity: number }[] }
  >();
  for (const row of data.rows) {
    const key = row.trade ?? row.code;
    const trade = trades.get(key) ?? { code: row.code, name: row.name, rows: [] };
    trade.rows.push({
      week: formatDay(row.week, i18n.language),
      load: Number(row.load),
      capacity: Number(row.capacity),
    });
    trades.set(key, trade);
  }
  return (
    <section aria-labelledby="trend-title" className="grid gap-3 rounded-lg border bg-card p-4">
      <h2 id="trend-title" className="font-medium">
        {t("planning.charts.trend")}
      </h2>
      {data.backlog.length > 0 && (
        <p className="text-sm text-muted-foreground">
          {t("planning.toPlan")}{" "}
          {data.backlog
            .map((row) => `${row.code || t("planning.noTrade")} ${Number(row.hours)} h`)
            .join(", ")}
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {[...trades.values()].map((trade) => {
          const load = trade.rows.reduce((sum, row) => sum + row.load, 0);
          const capacity = trade.rows.reduce((sum, row) => sum + row.capacity, 0);
          const level = loadLevel(load, capacity);
          const over = trade.rows.some((row) => row.load > row.capacity);
          return (
            <article
              key={trade.code}
              aria-label={`${trade.code} ${trade.name}`}
              className="grid gap-1 rounded-md border p-2"
            >
              <div className="flex items-center justify-between gap-2 text-sm">
                <span>
                  <span className="font-mono font-semibold">{trade.code}</span> {trade.name}
                </span>
                <span className={`rounded px-1.5 py-0.5 text-xs ${LEVEL_CLASSES[level]}`}>
                  {`${Math.round(load)} h / ${Math.round(capacity)} h`}
                </span>
              </div>
              {over && <p className="text-xs text-destructive">{t("planning.overload")}</p>}
              <div className="h-28">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={trade.rows}
                    margin={{ top: 4, right: 4, bottom: 0, left: -20 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="week" fontSize={10} />
                    <YAxis fontSize={10} unit=" h" />
                    <Tooltip />
                    <Area
                      dataKey="load"
                      name={t("planning.charts.load")}
                      fill="var(--color-chart-1, #6366f1)"
                      fillOpacity={0.3}
                      stroke="var(--color-chart-1, #6366f1)"
                    />
                    <Line
                      dataKey="capacity"
                      name={t("planning.charts.capacity")}
                      stroke="currentColor"
                      strokeDasharray="5 3"
                      dot={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
