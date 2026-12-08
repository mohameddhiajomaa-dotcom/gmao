import { useTranslation } from "react-i18next";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { cn } from "@/lib/utils";
import {
  BAND_TONE,
  CAP_LIMITS,
  COMPONENTS,
  useAssetHealth,
  type AssetHealth,
  type ComponentName,
} from "./api";
import { PredictiveSection } from "@/features/predictive/PredictiveSection";
import { WeibullCard } from "@/features/reliability/weibull/WeibullCard";
import { HealthBadge } from "./HealthBadge";

/** Onglet « Santé » de la fiche machine (lot 28.2, SPEC 13) : score, composantes, tendance ;
 *  prédictif (lot 29.1) ; loi de Weibull (lot 29.2). */
export function HealthTab({ assetId, siteId }: { assetId: string; siteId?: string | null }) {
  const { t } = useTranslation();
  const { data, isPending, isError } = useAssetHealth(assetId);
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (isError || !data) return <p className="text-sm text-destructive">{t("health.error")}</p>;
  const total = Object.values(data.weights).reduce((sum, weight) => sum + weight, 0);
  // Seules les mesures et l'usure peuvent manquer (pannes et backlog sont toujours comptés).
  const missing = (["measurements", "wear"] as const).filter(
    (name) => !data.components[name].present,
  );
  // `caps` liste les plafonds dont la condition est remplie ; seul celui qui a fixé le score est
  // annoncé (un point en alerte ne « plafonne » pas une machine déjà à 52).
  const binding = data.components.caps.filter((reason) => data.score === CAP_LIMITS[reason]);
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">{t("health.tab.help")}</p>
      <section
        aria-label={t("health.tab.score")}
        className={cn("flex flex-wrap items-center gap-4 rounded-xl border p-4")}
      >
        <span
          data-testid="health-score"
          data-band={data.band}
          className={cn(
            "grid size-20 place-items-center rounded-full text-3xl font-bold tabular-nums",
            BAND_TONE[data.band],
          )}
        >
          {data.score}
        </span>
        <div className="grid gap-1">
          <span className="text-lg font-semibold">{t(`health.bands.${data.band}`)}</span>
          <span className="text-sm text-muted-foreground">
            {t("health.tab.scale", { version: data.method_version })}
          </span>
          {binding.map((reason) => (
            <span key={reason} className="text-sm">
              {t("health.capped", {
                limit: CAP_LIMITS[reason],
                reason: t(`health.caps.${reason}`),
              })}
            </span>
          ))}
          {missing.map((name) => (
            <span key={name} className="text-sm">
              {t(`health.reweighted.${name}`)}
            </span>
          ))}
        </div>
      </section>
      <div className="grid gap-3 md:grid-cols-2">
        {COMPONENTS.map((name) => (
          <ComponentCard
            key={name}
            name={name}
            health={data}
            weight={data.weights[name] ? Math.round((data.weights[name] / total) * 100) : null}
          />
        ))}
      </div>
      <Trend health={data} />
      <PredictiveSection assetId={assetId} siteId={siteId} machineCode={data.asset.code} />
      <WeibullCard assetId={assetId} siteId={siteId} />
    </div>
  );
}

function ComponentCard({
  name,
  health,
  weight,
}: {
  name: ComponentName;
  health: AssetHealth;
  weight: number | null;
}) {
  const { t } = useTranslation();
  const component = health.components[name];
  const titleId = `health-${name}`;
  return (
    <section aria-labelledby={titleId} className="grid content-start gap-2 rounded-xl border p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={titleId} className="font-semibold">
          {t(`health.components.${name}`)}
        </h3>
        <span className="text-sm tabular-nums">
          {component.present && component.score !== null ? (
            <>
              <span className="font-semibold">{component.score} / 100</span>
              {weight !== null && (
                <span className="text-muted-foreground">
                  {" "}
                  · {t("health.weight", { value: weight })}
                </span>
              )}
            </>
          ) : (
            <span className="text-muted-foreground">{t("health.notCounted")}</span>
          )}
        </span>
      </header>
      <ul className="grid gap-1 text-sm text-muted-foreground">
        {explain(name, health).map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </section>
  );

  function explain(component: ComponentName, data: AssetHealth): string[] {
    const parts = data.components;
    if (component === "measurements") {
      const measured = parts.measurements;
      const lines: string[] = [];
      if (!measured.present) lines.push(t("health.explain.measurementsAbsent"));
      else if (measured.alarm.length)
        lines.push(t("health.explain.worstAlarm", { points: measured.alarm.join(", ") }));
      else if (measured.warning.length)
        lines.push(t("health.explain.worstWarning", { points: measured.warning.join(", ") }));
      else lines.push(t("health.explain.allNormal", { count: measured.normal }));
      if (measured.stale.length)
        lines.push(t("health.explain.stale", { points: measured.stale.join(", ") }));
      return lines;
    }
    if (component === "failures") {
      return [t("health.explain.failures", { count: parts.failures.count })];
    }
    if (component === "backlog") {
      return [
        t("health.explain.openCorrectives", { value: parts.backlog.open_correctives }),
        t("health.explain.overdueOthers", { value: parts.backlog.overdue_others }),
      ];
    }
    const wear = parts.wear;
    if (!wear.present) return [t("health.explain.wearAbsent")];
    const lines = [
      wear.age_pct === null
        ? t("health.explain.ageUnknown")
        : t("health.explain.age", { value: wear.age_pct }),
    ];
    if (wear.components_pct === null) lines.push(t("health.explain.noTrackedComponents"));
    else if (wear.most_worn)
      lines.push(
        t("health.explain.componentsWorn", {
          count: wear.tracked_components ?? 0,
          value: wear.components_pct,
          code: wear.most_worn.code,
          name: wear.most_worn.name,
          pct: wear.most_worn.pct,
        }),
      );
    else
      lines.push(
        t("health.explain.components", {
          count: wear.tracked_components ?? 0,
          value: wear.components_pct,
        }),
      );
    return lines;
  }
}

function Trend({ health }: { health: AssetHealth }) {
  const { t, i18n } = useTranslation();
  const rows = health.history.map((row) => ({
    day: new Date(row.day).toLocaleDateString(i18n.language, { day: "2-digit", month: "2-digit" }),
    score: row.score,
  }));
  const previous = health.asset.previous_score;
  return (
    <section aria-labelledby="health-trend" className="grid gap-2 rounded-xl border p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="health-trend" className="font-semibold">
          {t("health.tab.trend")}
        </h3>
        {previous !== null && previous !== undefined && (
          <span className="flex items-center gap-2 text-sm text-muted-foreground">
            {t("health.tab.previous", { score: previous })}
            <span aria-hidden>→</span>
            <HealthBadge score={health.score} band={health.band} />
          </span>
        )}
      </header>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("health.tab.noHistory")}</p>
      ) : (
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
              <ReferenceArea y1={0} y2={40} fill="#fee2e2" fillOpacity={0.5} />
              <ReferenceArea y1={40} y2={70} fill="#fef3c7" fillOpacity={0.5} />
              <ReferenceArea y1={70} y2={100} fill="#d1fae5" fillOpacity={0.5} />
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="day" fontSize={12} />
              <YAxis domain={[0, 100]} fontSize={12} />
              <Tooltip />
              <Line
                type="monotone"
                dataKey="score"
                name={t("health.tab.score")}
                stroke="#2563eb"
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
