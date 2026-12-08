import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "@/components/ui/button";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import {
  useAssetPredictions,
  useRefreshPredictions,
  type AssetPredictions,
  type PointPrediction,
} from "./api";

const ANOMALY_TONE: Record<PointPrediction["anomaly"]["status"], string> = {
  ANOMALY: "bg-violet-100 text-violet-900",
  NORMAL: "bg-emerald-50 text-emerald-900",
  INSUFFICIENT_DATA: "bg-muted text-muted-foreground",
  NOT_COMPUTED: "bg-muted text-muted-foreground",
};

const RUL_TONE: Partial<Record<PointPrediction["rul"]["status"], string>> = {
  REACHED: "bg-red-100 text-red-900",
  ESTIMATED: "bg-amber-100 text-amber-900",
};

function shortDay(day: string, language: string): string {
  return new Date(`${day}T12:00:00`).toLocaleDateString(language, {
    day: "2-digit",
    month: "2-digit",
  });
}

/** Section « Prédictif » de l'onglet Santé (lot 29.1, SPEC 13) : anomalies et durée de vie
 *  résiduelle de chaque point de mesure de la machine (composants compris). */
export function PredictiveSection({
  assetId,
  siteId,
  machineCode,
}: {
  assetId: string;
  siteId?: string | null;
  machineCode?: string;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const canRefresh = hasPerm(me, "monitoring.change_measurementpoint", siteId);
  const { data, isPending, isError } = useAssetPredictions(assetId);
  const refresh = useRefreshPredictions(assetId);
  const [chosen, setChosen] = useState<string | null>(null);
  const selected = data?.points.find((row) => row.point.id === chosen) ?? data?.points[0];
  return (
    <section aria-labelledby="predictive-title" className="grid gap-3 rounded-xl border p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="grid gap-1">
          <h3 id="predictive-title" className="font-semibold">
            {t("predictive.title")}
          </h3>
          {data && data.points.length > 0 && <p className="text-sm">{summaryText(data, t)}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {data &&
            (data.computed_at
              ? t("predictive.computedAt", {
                  date: new Date(data.computed_at).toLocaleString(i18n.language, {
                    dateStyle: "short",
                    timeStyle: "short",
                  }),
                })
              : t("predictive.notComputed"))}
          {canRefresh && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => refresh.mutate()}
              disabled={refresh.isPending}
            >
              <RefreshCw
                aria-hidden
                className={cn("size-4", refresh.isPending && "animate-spin")}
              />
              {t("predictive.refresh")}
            </Button>
          )}
        </div>
      </header>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : isError || !data ? (
        <p className="text-sm text-destructive">{t("predictive.error")}</p>
      ) : data.points.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("predictive.empty")}</p>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">{t("predictive.help")}</p>
          <div className="overflow-x-auto">
            <table aria-label={t("predictive.table.label")} className="w-full text-sm">
              <thead>
                <tr>
                  <th className="text-left">{t("predictive.table.point")}</th>
                  <th className="text-left">{t("predictive.table.anomaly")}</th>
                  <th className="text-left">{t("predictive.table.rul")}</th>
                </tr>
              </thead>
              <tbody>
                {data.points.map((row) => (
                  <PointRow
                    key={row.point.id}
                    row={row}
                    active={row.point.id === selected?.point.id}
                    onChoose={() => setChosen(row.point.id)}
                    machineCode={machineCode}
                  />
                ))}
              </tbody>
            </table>
          </div>
          {selected && <PointChart row={selected} />}
          <p className="text-xs text-muted-foreground">{t("predictive.method")}</p>
        </>
      )}
    </section>
  );
}

type T = ReturnType<typeof useTranslation>["t"];

function summaryText(data: AssetPredictions, t: T): string {
  const { anomalous_points: count, shortest_rul: shortest } = data.summary;
  const anomalies = count
    ? t("predictive.summary.anomalies", { count })
    : t("predictive.summary.noAnomaly");
  const rul = !shortest
    ? t("predictive.summary.noRul")
    : shortest.status === "REACHED"
      ? t("predictive.summary.reached", { code: shortest.code })
      : t("predictive.summary.estimated", { code: shortest.code, days: Math.round(shortest.days) });
  return `${anomalies} · ${rul}`;
}

function rulText(rul: PointPrediction["rul"], t: T): string {
  if (rul.status !== "ESTIMATED" || rul.days === null) return t(`predictive.rul.${rul.status}`);
  const values = { days: Math.round(rul.days), low: Math.round(rul.low ?? 0) };
  return rul.high === null
    ? t("predictive.rul.ESTIMATED_open", values)
    : t("predictive.rul.ESTIMATED", { ...values, high: Math.round(rul.high) });
}

function PointRow({
  row,
  active,
  onChoose,
  machineCode,
}: {
  row: PointPrediction;
  active: boolean;
  onChoose: () => void;
  /** Code de la machine : seul le code d'un composant est rappelé à côté du point. */
  machineCode?: string;
}) {
  const { t, i18n } = useTranslation();
  const { anomaly, rul, point } = row;
  return (
    <tr className={cn(active && "bg-muted/60")}>
      <td>
        <button
          type="button"
          aria-pressed={active}
          onClick={onChoose}
          className="grid text-left hover:underline"
        >
          <span className="font-medium">
            {point.code}
            {point.asset_code && point.asset_code !== machineCode ? (
              <span className="ml-1 text-xs text-muted-foreground">{point.asset_code}</span>
            ) : null}
          </span>
          <span className="text-xs text-muted-foreground">{point.name}</span>
        </button>
      </td>
      <td>
        <span className={cn("rounded px-1.5 py-0.5 text-xs", ANOMALY_TONE[anomaly.status])}>
          {anomaly.status === "ANOMALY" && anomaly.since
            ? t("predictive.anomaly.ANOMALY", { date: shortDay(anomaly.since, i18n.language) })
            : t(`predictive.anomaly.${anomaly.status}`)}
        </span>
        {anomaly.status !== "NOT_COMPUTED" && anomaly.status !== "INSUFFICIENT_DATA" && (
          <span className="block text-xs text-muted-foreground">
            {t("predictive.anomaly.recent", { count: anomaly.recent })}
          </span>
        )}
      </td>
      <td>
        <span className={cn("rounded px-1.5 py-0.5 text-xs", RUL_TONE[rul.status])}>
          {rulText(rul, t)}
        </span>
      </td>
    </tr>
  );
}

function PointChart({ row }: { row: PointPrediction }) {
  const { t, i18n } = useTranslation();
  const { point, series, projection, rul } = row;
  const anomalies = series.filter((day) => day.is_anomaly).length;
  // Axe du temps réel (et non des catégories) : la tendance prolongée garde sa vraie pente.
  type Row = { time: number; mean?: number; anomaly?: number; trend?: number };
  const byDay = new Map<string, Row>();
  const timeOf = (day: string) => Date.parse(`${day}T12:00:00`);
  for (const day of series) {
    byDay.set(day.day, {
      time: timeOf(day.day),
      mean: day.mean ?? undefined,
      anomaly: day.is_anomaly && day.mean !== null ? day.mean : undefined,
    });
  }
  for (const step of projection) {
    byDay.set(step.day, {
      ...(byDay.get(step.day) ?? { time: timeOf(step.day) }),
      trend: step.value,
    });
  }
  const rows = [...byDay.values()].sort((a, b) => a.time - b.time);
  const label = (time: number) =>
    new Date(time).toLocaleDateString(i18n.language, { day: "2-digit", month: "2-digit" });
  const alarms = [point.alarm_high, point.alarm_low].filter(
    (value): value is string => value !== null,
  );
  return (
    <figure
      aria-label={t("predictive.chart.label", { code: point.code, name: point.name })}
      data-anomalies={anomalies}
      data-projection={projection.length}
      className="grid gap-2"
    >
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("predictive.chart.noSeries")}</p>
      ) : (
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis
                dataKey="time"
                type="number"
                scale="time"
                domain={["dataMin", "dataMax"]}
                fontSize={12}
                tickFormatter={label}
              />
              <YAxis fontSize={12} domain={["auto", "auto"]} />
              <Tooltip labelFormatter={(time) => label(Number(time))} />
              {alarms.map((value) => (
                <ReferenceLine
                  key={value}
                  y={Number(value)}
                  stroke="#dc2626"
                  strokeDasharray="4 4"
                  label={{
                    value: t("predictive.chart.alarm"),
                    fontSize: 11,
                    fill: "#dc2626",
                    position: "insideTopLeft",
                  }}
                />
              ))}
              <Line
                type="monotone"
                dataKey="mean"
                name={t("predictive.chart.mean")}
                stroke="#2563eb"
                dot={false}
                connectNulls
              />
              <Scatter dataKey="anomaly" name={t("predictive.chart.anomalous")} fill="#7c3aed" />
              <Line
                type="linear"
                dataKey="trend"
                name={t("predictive.chart.trend")}
                stroke="#d97706"
                strokeDasharray="6 4"
                dot={false}
                connectNulls
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
      <figcaption className="text-xs text-muted-foreground">
        {t("predictive.chart.caption", { count: anomalies, total: series.length })}
        {projection.length > 0 &&
          rul.threshold !== null &&
          ` · ${t("predictive.chart.projection", { threshold: rul.threshold, unit: point.unit })}`}
      </figcaption>
    </figure>
  );
}
