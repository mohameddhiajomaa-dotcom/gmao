import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatValue, useSeries, type MeasurementPoint } from "./api";

const RANGES = [7, 30, 90, 365] as const;

/** Courbe d'un point (moyenne, minimum, maximum) avec les seuils d'alerte et d'alarme. */
export function SeriesChart({ point }: { point: MeasurementPoint }) {
  const { t, i18n } = useTranslation();
  const [days, setDays] = useState<number>(30);
  const { data } = useSeries(point.id, days);
  const unit = data?.unit ?? point.unit_code ?? "";
  const number = (value: string | null | undefined) => formatValue(value, i18n.language);
  const limits = data?.thresholds;
  const legend: string[] = [];
  if (limits?.warning_high != null)
    legend.push(t("monitoring.chart.warningAbove", { value: number(limits.warning_high) }));
  if (limits?.warning_low != null)
    legend.push(t("monitoring.chart.warningBelow", { value: number(limits.warning_low) }));
  if (limits?.alarm_high != null)
    legend.push(t("monitoring.chart.alarmAbove", { value: number(limits.alarm_high) }));
  if (limits?.alarm_low != null)
    legend.push(t("monitoring.chart.alarmBelow", { value: number(limits.alarm_low) }));
  const text = legend.join(" · ");
  const rows = (data?.points ?? []).map((row) => ({
    at: new Date(row.at).toLocaleDateString(i18n.language, { day: "2-digit", month: "2-digit" }),
    avg: Number(row.avg),
    min: Number(row.min),
    max: Number(row.max),
  }));
  return (
    <section aria-label={t("monitoring.chart.title", { name: point.name })} className="grid gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">{t("monitoring.chart.title", { name: point.name })}</h3>
        <NativeSelect
          aria-label={t("monitoring.chart.period")}
          value={String(days)}
          onChange={(event) => setDays(Number(event.target.value))}
        >
          {RANGES.map((value) => (
            <NativeSelectOption key={value} value={String(value)}>
              {t("monitoring.chart.days", { count: value })}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      {text && (
        <p className="text-xs text-muted-foreground">
          {legend.length ? `${text.charAt(0).toUpperCase()}${text.slice(1)} ${unit}`.trim() : ""}
        </p>
      )}
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("monitoring.chart.empty")}</p>
      ) : (
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="at" fontSize={11} />
              <YAxis fontSize={11} width={48} />
              <Tooltip />
              <Line type="monotone" dataKey="max" stroke="#94a3b8" dot={false} strokeWidth={1} />
              <Line type="monotone" dataKey="avg" stroke="#0284c7" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="min" stroke="#94a3b8" dot={false} strokeWidth={1} />
              {limits?.warning_high != null && (
                <ReferenceLine
                  y={Number(limits.warning_high)}
                  stroke="#d97706"
                  strokeDasharray="4 4"
                />
              )}
              {limits?.warning_low != null && (
                <ReferenceLine
                  y={Number(limits.warning_low)}
                  stroke="#d97706"
                  strokeDasharray="4 4"
                />
              )}
              {limits?.alarm_high != null && (
                <ReferenceLine y={Number(limits.alarm_high)} stroke="#dc2626" />
              )}
              {limits?.alarm_low != null && (
                <ReferenceLine y={Number(limits.alarm_low)} stroke="#dc2626" />
              )}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
