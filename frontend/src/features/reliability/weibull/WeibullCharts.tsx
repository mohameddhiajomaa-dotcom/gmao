import { useTranslation } from "react-i18next";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { WeibullAnalysis } from "./api";
import { PROBABILITY_TICKS, lineY, logTicks, plotY, reliabilityCurve } from "./math";

function percent(value: number, language: string, digits = 0): string {
  return `${(value * 100).toLocaleString(language, { maximumFractionDigits: digits })} %`;
}

function hours(value: number, language: string): string {
  return `${Math.round(value).toLocaleString(language)} h`;
}

/** Papier de Weibull : points (rangs médians) et droite de la loi ajustée. */
export function ProbabilityPlot({ analysis }: { analysis: WeibullAnalysis }) {
  const { t, i18n } = useTranslation();
  const { beta, eta_hours: eta, points } = analysis;
  const dots = points
    .filter((point) => point.t > 0)
    .map((point) => ({ t: point.t, y: plotY(point.f) }));
  const times = dots.map((point) => point.t);
  const low = Math.min(...times, eta) * 0.7;
  const high = Math.max(...times, eta) * 1.4;
  const line = [low, high].map((time) => ({ t: time, y: lineY(time, beta, eta) }));
  const ticks = PROBABILITY_TICKS.map((tick) => tick.y);
  const label = (y: number) => {
    const tick = PROBABILITY_TICKS.find((item) => Math.abs(item.y - y) < 1e-9);
    return tick ? percent(tick.f, i18n.language, 1) : "";
  };
  return (
    <figure
      aria-label={t("weibull.charts.probability")}
      data-points={dots.length}
      className="grid gap-1"
    >
      <figcaption className="text-sm font-medium">{t("weibull.charts.probability")}</figcaption>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 12, bottom: 4, left: 4 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis
              type="number"
              dataKey="t"
              scale="log"
              domain={[low, high]}
              ticks={logTicks(low, high)}
              allowDataOverflow
              tickFormatter={(value: number) => hours(value, i18n.language)}
              fontSize={11}
              name={t("weibull.charts.time")}
            />
            <YAxis
              type="number"
              dataKey="y"
              ticks={ticks}
              domain={[ticks[0], ticks[ticks.length - 1]]}
              allowDataOverflow
              tickFormatter={label}
              fontSize={11}
              width={56}
              name={t("weibull.charts.failed")}
            />
            <Tooltip
              formatter={(value, name) =>
                name === t("weibull.charts.time")
                  ? hours(Number(value), i18n.language)
                  : Number(value).toFixed(2)
              }
            />
            <Scatter name={t("weibull.charts.observed")} data={dots} fill="#2563eb" />
            <Scatter
              name={t("weibull.charts.law")}
              data={line}
              line={{ stroke: "#d97706", strokeWidth: 2 }}
              shape={() => <g />}
              legendType="none"
            />
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/** Courbe de fiabilité R(t), avec l'intervalle recommandé et la fiabilité cible. */
export function ReliabilityChart({ analysis }: { analysis: WeibullAnalysis }) {
  const { t, i18n } = useTranslation();
  const interval = analysis.recommended_interval_hours;
  const maxT = Math.max(analysis.eta_hours * 2, (interval ?? 0) * 1.5);
  const curve = reliabilityCurve(analysis.beta, analysis.eta_hours, maxT);
  return (
    <figure aria-label={t("weibull.charts.reliability")} className="grid gap-1">
      <figcaption className="text-sm font-medium">{t("weibull.charts.reliability")}</figcaption>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={curve} margin={{ top: 8, right: 12, bottom: 4, left: 4 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis
              type="number"
              dataKey="t"
              domain={[0, maxT]}
              tickFormatter={(value: number) => hours(value, i18n.language)}
              fontSize={11}
            />
            <YAxis
              domain={[0, 1]}
              tickFormatter={(value: number) => percent(value, i18n.language)}
              fontSize={11}
              width={48}
            />
            <Tooltip
              labelFormatter={(value) => hours(Number(value), i18n.language)}
              formatter={(value) => percent(Number(value), i18n.language, 1)}
            />
            <ReferenceLine
              y={analysis.target_reliability}
              stroke="#6b7280"
              strokeDasharray="4 4"
              label={{
                value: t("weibull.charts.target", {
                  value: percent(analysis.target_reliability, i18n.language),
                }),
                fontSize: 11,
                position: "insideTopRight",
              }}
            />
            {interval !== null && interval !== undefined && (
              <ReferenceLine
                x={interval}
                stroke="#d97706"
                strokeDasharray="4 4"
                label={{ value: hours(interval, i18n.language), fontSize: 11, fill: "#b45309" }}
              />
            )}
            <Line
              type="monotone"
              dataKey="r"
              name={t("weibull.charts.reliabilityShort")}
              stroke="#2563eb"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
