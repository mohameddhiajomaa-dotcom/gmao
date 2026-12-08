import { AlertTriangle, CalendarCheck, Info } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { cn } from "@/lib/utils";
import type { BacklogRow, LoadCapacity as LoadCapacityData, PlanningEvents } from "./api";
import type { PlanningMatch } from "./fields";
import { LEVEL_CLASSES, LEVEL_COLORS, loadLevel } from "./gantt";
import { LoadCapacity } from "./LoadCapacity";
import { PersonLoadTable } from "./PersonLoadTable";
import { synthesis, type Alert } from "./synthesis";

function Kpi({
  label,
  value,
  detail,
  tone,
}: {
  label: string;
  value: string;
  detail?: string;
  tone?: string;
}) {
  return (
    <div className="grid gap-0.5 rounded-lg border bg-card p-3">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className={cn("text-xl font-semibold", tone)}>{value}</span>
      {detail && <span className="text-xs text-muted-foreground">{detail}</span>}
    </div>
  );
}

/** Onglet « Charge et capacité » (bloc 6.4) : chiffres clés, phrases de synthèse, courbe par
 *  jour, charge par métier, synthèse par équipe (cliquable), charge par personne, tendance. */
export function LoadTab({
  data,
  backlog,
  match,
  range,
  load,
  onFocus,
  onPerson,
}: {
  data: PlanningEvents | undefined;
  backlog: BacklogRow[];
  match: PlanningMatch;
  range: { from: string; to: string } | null;
  load: LoadCapacityData | undefined;
  onFocus: (focus: { team: string; day: string }) => void;
  onPerson: (employee: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const number = useMemo(
    () => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }),
    [i18n.language],
  );
  const dayLabel = useMemo(
    () =>
      new Intl.DateTimeFormat(i18n.language, {
        weekday: "short",
        day: "2-digit",
        month: "2-digit",
      }),
    [i18n.language],
  );
  const day = (value: string) => dayLabel.format(new Date(`${value}T12:00`));
  const result = useMemo(
    () => synthesis(data, backlog, match, t("planning.noTeam")),
    [data, backlog, match, t],
  );
  const { kpis } = result;
  const backlogCount = backlog.filter((row) => match.backlog.has(row.id)).length;

  function alertText(alert: Alert): string {
    switch (alert.key) {
      case "teamDay":
        return t("planning.alerts.teamDay", {
          day: day(alert.day),
          team: alert.teamName,
          pct: alert.pct,
          trade: alert.trade || "—",
          load: number.format(alert.tradeLoad),
          capacity: number.format(alert.tradeCapacity),
        });
      case "freest":
        return t("planning.alerts.freest", {
          day: day(alert.day),
          free: number.format(alert.free),
        });
      case "backlogFits":
      case "backlogGap":
        return t(`planning.alerts.${alert.key}`, {
          backlog: number.format(alert.backlog),
          free: number.format(alert.free),
          gap: number.format(alert.gap),
        });
      default:
        return t("planning.alerts.nothing");
    }
  }

  const chart = result.byDay.map((row) => ({
    label: day(row.day),
    load: row.load,
    capacity: row.capacity,
    over: row.over,
  }));
  const tradeChart = result.byTrade.map((row) => ({
    label: row.code,
    pct: Math.min(row.pct, 150),
    level: loadLevel(row.load, row.capacity),
    detail: `${number.format(row.load)} h / ${number.format(row.capacity)} h`,
  }));
  const days = result.byDay.map((row) => row.day);

  return (
    <div className="grid gap-4">
      <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <Kpi
          label={t("planning.kpi.load")}
          value={`${kpis.loadPct} %`}
          detail={t("planning.kpi.loadDetail", {
            load: number.format(kpis.load),
            capacity: number.format(kpis.capacity),
          })}
          tone={
            kpis.loadPct > 75 ? "text-red-600" : kpis.loadPct > 60 ? "text-amber-600" : undefined
          }
        />
        <Kpi
          label={t("planning.kpi.tightest")}
          value={kpis.tightestTrade?.code ?? t("planning.kpi.none")}
          detail={
            kpis.tightestTrade
              ? t("planning.kpi.tightestDetail", {
                  pct: kpis.tightestTrade.pct,
                  load: number.format(kpis.tightestTrade.load),
                  capacity: number.format(kpis.tightestTrade.capacity),
                })
              : undefined
          }
          tone={kpis.tightestTrade && kpis.tightestTrade.pct > 75 ? "text-red-600" : undefined}
        />
        <Kpi
          label={t("planning.kpi.freest")}
          value={kpis.freestDay ? day(kpis.freestDay.day) : t("planning.kpi.none")}
          detail={
            kpis.freestDay
              ? t("planning.kpi.freestDetail", { free: number.format(kpis.freestDay.free) })
              : undefined
          }
        />
        <Kpi
          label={t("planning.kpi.backlog")}
          value={`${number.format(kpis.backlogHours)} h`}
          detail={t("planning.kpi.backlogDetail", { count: backlogCount })}
        />
        <Kpi
          label={t("planning.kpi.overloaded")}
          value={String(kpis.overloadedPeople)}
          tone={kpis.overloadedPeople ? "text-red-600" : undefined}
        />
        <Kpi
          label={t("planning.kpi.outOfWeek")}
          value={String(kpis.outOfWeek)}
          tone={kpis.outOfWeek ? "text-amber-600" : undefined}
        />
      </div>

      <section aria-labelledby="alerts-title" className="grid gap-2 rounded-lg border bg-card p-4">
        <h2 id="alerts-title" className="font-medium">
          {t("planning.alerts.title")}
        </h2>
        <ul className="grid gap-1.5 text-sm">
          {result.alerts.map((alert, index) => (
            <li
              key={index}
              data-level={alert.level}
              className={cn(
                "flex items-start gap-2 rounded-md px-3 py-2",
                alert.level === "red" &&
                  "bg-red-50 text-red-900 dark:bg-red-950/50 dark:text-red-100",
                alert.level === "orange" &&
                  "bg-amber-50 text-amber-900 dark:bg-amber-950/50 dark:text-amber-100",
                alert.level === "info" && "bg-muted/60",
              )}
            >
              {alert.level === "info" ? (
                alert.key === "freest" ? (
                  <CalendarCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
                ) : (
                  <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
                )
              ) : (
                <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
              )}
              <span className="grow">{alertText(alert)}</span>
              {alert.key === "teamDay" && (
                <button
                  type="button"
                  className="shrink-0 underline underline-offset-4"
                  onClick={() => onFocus({ team: alert.team, day: alert.day })}
                >
                  {t("planning.charts.openGantt", { team: alert.teamName, day: day(alert.day) })}
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section
          aria-labelledby="by-day-title"
          className="grid gap-2 rounded-lg border bg-card p-4"
        >
          <h2 id="by-day-title" className="font-medium">
            {t("planning.charts.byDay")}
          </h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chart} margin={{ top: 4, right: 8, bottom: 0, left: -12 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" fontSize={11} />
                <YAxis fontSize={11} unit=" h" />
                <Tooltip />
                <Legend />
                <Area
                  dataKey="load"
                  name={t("planning.charts.load")}
                  fill="var(--color-chart-1, #6366f1)"
                  fillOpacity={0.35}
                  stroke="var(--color-chart-1, #6366f1)"
                />
                <Bar dataKey="over" name={t("planning.charts.over")} fill="#dc2626" barSize={10} />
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
        </section>
        <section
          aria-labelledby="by-trade-title"
          className="grid gap-2 rounded-lg border bg-card p-4"
        >
          <h2 id="by-trade-title" className="font-medium">
            {t("planning.charts.byTrade")}
          </h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={tradeChart}
                layout="vertical"
                margin={{ top: 4, right: 16, bottom: 0, left: 8 }}
              >
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" domain={[0, 150]} unit=" %" fontSize={11} />
                <YAxis type="category" dataKey="label" fontSize={11} width={48} />
                <Tooltip formatter={(_value, _name, item) => item.payload.detail} />
                <Bar dataKey="pct" name="%">
                  {tradeChart.map((row) => (
                    <Cell key={row.label} fill={LEVEL_COLORS[row.level]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <section aria-labelledby="by-team-title" className="grid gap-2 rounded-lg border bg-card p-4">
        <h2 id="by-team-title" className="font-medium">
          {t("planning.charts.byTeam")}
        </h2>
        <div className="overflow-x-auto">
          <table
            aria-label={t("planning.charts.byTeam")}
            className="w-full border-collapse text-sm"
          >
            <thead>
              <tr className="text-muted-foreground">
                <th scope="col" className="px-2 py-1 text-left font-medium">
                  {t("planning.team")}
                </th>
                {days.map((value) => (
                  <th key={value} scope="col" className="px-2 py-1 font-medium whitespace-nowrap">
                    {day(value)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.byTeam.map((team) => {
                const byDay = new Map(team.days.map((row) => [row.day, row]));
                return (
                  <tr key={team.team} className="border-t">
                    <th scope="row" className="px-2 py-1 text-left font-medium whitespace-nowrap">
                      {team.name}
                    </th>
                    {days.map((value) => {
                      const cell = byDay.get(value);
                      const level = loadLevel(cell?.load ?? 0, cell?.capacity ?? 0);
                      const pct =
                        cell && cell.capacity > 0
                          ? Math.round((cell.load / cell.capacity) * 100)
                          : null;
                      return (
                        <td key={value} className="px-1 py-1">
                          <button
                            type="button"
                            data-level={level}
                            disabled={level === "none"}
                            aria-label={t("planning.charts.openGantt", {
                              team: team.name,
                              day: day(value),
                            })}
                            className={cn(
                              "w-full rounded px-2 py-1 text-center text-xs font-semibold",
                              LEVEL_CLASSES[level],
                            )}
                            onClick={() => onFocus({ team: team.team, day: value })}
                          >
                            {pct === null ? (level === "none" ? "—" : "!") : `${pct} %`}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {data && range && (
        <div className="rounded-lg border bg-card p-4">
          <PersonLoadTable data={data} range={range} people={match.people} onSelect={onPerson} />
        </div>
      )}
      {load && <LoadCapacity data={load} />}
    </div>
  );
}
