import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import {
  initials,
  LEVEL_COLORS,
  PRIORITY_COLORS,
  type AssignmentLook,
  type TeamLoad,
} from "./gantt";

/** Contenu des événements du Gantt (refonte 2, E84), rendu par `eventContent` de FullCalendar. */

/** Affectation : carte claire, liseré gauche de la couleur de sa priorité. */
export function AssignmentCard({
  code,
  title,
  machineCode,
  outOfWeek,
  look,
}: {
  code: string;
  title: string;
  machineCode: string | null;
  outOfWeek: boolean;
  look: AssignmentLook;
}) {
  const { t } = useTranslation();
  return (
    <div
      data-stripe={look.stripe}
      title={[code, title, machineCode].filter(Boolean).join(" · ")}
      style={{ borderLeftColor: look.stripe }}
      className={cn(
        "gantt-card flex h-full min-w-0 flex-col justify-center overflow-hidden rounded-[5px] border border-l-4 bg-white px-1.5 py-0.5 text-[11px] leading-tight text-slate-800 shadow-xs",
        look.reassign && "border-dashed border-orange-500",
      )}
    >
      <span className="flex min-w-0 items-center gap-1">
        {outOfWeek && (
          <span role="img" aria-label={t("planning.legend.outOfWeek")} className="text-red-600">
            ⚠
          </span>
        )}
        {look.overridden && (
          <span
            role="img"
            aria-label={t("planning.legend.forced")}
            className="size-2 shrink-0 rounded-full bg-violet-600"
          />
        )}
        <span className="truncate font-mono font-semibold">{code}</span>
        {machineCode && <span className="truncate text-slate-500">· {machineCode}</span>}
      </span>
      <span className="truncate">{title}</span>
    </div>
  );
}

/** Charge d'une équipe un jour : chiffre et barre remplie à la proportion, couleur du niveau. */
export function TeamLoadGauge({ load, label }: { load: TeamLoad; label: string }) {
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.min(load.percent, 100)}
      aria-valuetext={`${load.percent} %`}
      data-level={load.level}
      className="grid w-full gap-0.5 px-1 py-0.5 text-[11px] leading-none text-slate-700"
    >
      <span className="flex items-baseline justify-between gap-1">
        <span className="truncate">{label}</span>
        <span className="font-semibold tabular-nums" style={{ color: LEVEL_COLORS[load.level] }}>
          {load.percent} %
        </span>
      </span>
      <span className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
        <span
          data-fill
          className="block h-full rounded-full"
          style={{ width: `${load.ratio * 100}%`, background: LEVEL_COLORS[load.level] }}
        />
      </span>
    </div>
  );
}

/** Personne : pastille de ses initiales et son nom. */
export function PersonLabel({ name }: { name: string }) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span
        aria-hidden
        className="grid size-6 shrink-0 place-items-center rounded-full bg-primary/10 text-[10px] font-semibold text-primary"
      >
        {initials(name)}
      </span>
      <span className="truncate">{name}</span>
    </span>
  );
}

const SWATCHES: { key: string; className?: string; style?: React.CSSProperties }[] = [
  { key: "p1", style: { borderLeft: `4px solid ${PRIORITY_COLORS[1]}` } },
  { key: "p2", style: { borderLeft: `4px solid ${PRIORITY_COLORS[2]}` } },
  { key: "p3", style: { borderLeft: `4px solid ${PRIORITY_COLORS[3]}` } },
  { key: "p45", style: { borderLeft: `4px solid ${PRIORITY_COLORS[4]}` } },
  { key: "shift", style: { background: "#d1fae5" } },
  { key: "absence", className: "gantt-absence" },
  { key: "onCall", style: { background: "#e0f2fe" } },
  { key: "closure", style: { background: "#fef3c7" } },
  { key: "overload", style: { background: "#fee2e2" } },
  { key: "outOfWeek", style: { outline: "2px solid #dc2626", outlineOffset: "-2px" } },
];

/** Légende sous la barre d'outils du Gantt. */
export function GanttLegend() {
  const { t } = useTranslation();
  return (
    <ul
      aria-label={t("planning.legend.title")}
      className="flex flex-wrap items-center gap-x-4 gap-y-1 px-1 text-xs text-muted-foreground"
    >
      {SWATCHES.map((swatch) => (
        <li key={swatch.key} className="flex items-center gap-1.5">
          <span
            aria-hidden
            className={cn("inline-block h-3 w-5 rounded-sm border bg-white", swatch.className)}
            style={swatch.style}
          />
          {t(`planning.legend.${swatch.key}`)}
        </li>
      ))}
    </ul>
  );
}
