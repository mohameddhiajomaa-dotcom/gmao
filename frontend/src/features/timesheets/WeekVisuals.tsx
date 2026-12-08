import { useTranslation } from "react-i18next";
import { StatTiles } from "@/components/page/StatTiles";
import { cn } from "@/lib/utils";
import type { WeekView } from "./api";
import { formatHours, toHours } from "./hours";

type Week = WeekView["week"];

/** Quatre tuiles de la semaine (refonte 3, E84) : sur OT, hors OT, poste, au-delà du poste. */
export function WeekTiles({ week }: { week: Week }) {
  const { t } = useTranslation();
  const excess = toHours(week.excess);
  return (
    <StatTiles
      tiles={[
        { id: "wo", label: t("timesheets.visuals.wo"), value: formatHours(week.wo_hours) },
        { id: "other", label: t("timesheets.visuals.other"), value: formatHours(week.other_hours) },
        { id: "shift", label: t("timesheets.visuals.shift"), value: formatHours(week.capacity) },
        {
          id: "excess",
          label: t("timesheets.visuals.excess"),
          value: formatHours(week.excess),
          tone: excess > 0 ? "orange" : "default",
        },
      ]}
    />
  );
}

/** Une barre par jour : OT (bleu) et hors OT (violet) empilés, face au trait du poste. */
export function WeekBars({ days }: { days: Week["days"] }) {
  const { t, i18n } = useTranslation();
  const rows = days.map((row) => {
    const wo = row.entries.reduce((sum, entry) => sum + toHours(entry.hours), 0);
    const other = row.other.reduce((sum, line) => sum + toHours(line.hours), 0);
    return { row, wo, other, total: toHours(row.total), shift: toHours(row.capacity) };
  });
  // Échelle commune : au moins 10 h, sinon la plus grande journée (pointée ou poste).
  const scale = Math.max(
    10,
    ...rows.map((row) => Math.max(row.total, row.wo + row.other, row.shift)),
  );
  const share = (value: number) => `${Math.min((value / scale) * 100, 100)}%`;
  return (
    <div className="grid gap-2 rounded-lg border bg-card p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{t("timesheets.visuals.title")}</h3>
        <span className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <span aria-hidden className="size-2.5 rounded-sm bg-blue-500" />
            {t("timesheets.visuals.wo")}
          </span>
          <span className="flex items-center gap-1">
            <span aria-hidden className="size-2.5 rounded-sm bg-violet-500" />
            {t("timesheets.visuals.other")}
          </span>
          <span className="flex items-center gap-1">
            <span aria-hidden className="h-0 w-3 border-t-2 border-dashed border-slate-500" />
            {t("timesheets.visuals.shift")}
          </span>
        </span>
      </div>
      <ul aria-label={t("timesheets.visuals.title")} className="grid grid-cols-7 gap-2">
        {rows.map(({ row, wo, other, total, shift }) => {
          const label = new Date(`${row.day}T12:00`).toLocaleDateString(i18n.language, {
            weekday: "short",
            day: "2-digit",
            month: "2-digit",
          });
          const over = shift > 0 && total > shift;
          return (
            <li
              key={row.day}
              data-off={String(shift === 0)}
              aria-label={t("timesheets.visuals.day", {
                day: label,
                total: formatHours(total),
                shift: formatHours(shift),
              })}
              className={cn(
                "grid gap-1 rounded-md p-1 text-center",
                shift === 0 && "bg-muted/60 text-muted-foreground",
              )}
            >
              <div className="relative mx-auto flex h-28 w-8 flex-col justify-end overflow-hidden rounded-sm bg-muted">
                {other > 0 && (
                  <span
                    data-part="other"
                    className="block bg-violet-500"
                    style={{ height: share(other) }}
                  />
                )}
                {wo > 0 && (
                  <span
                    data-part="wo"
                    className="block bg-blue-500"
                    style={{ height: share(wo) }}
                  />
                )}
                {shift > 0 && (
                  <span
                    data-part="shift"
                    aria-hidden
                    className="absolute inset-x-0 border-t-2 border-dashed border-slate-600"
                    style={{ bottom: share(shift) }}
                  />
                )}
              </div>
              <span className="text-xs capitalize">{label}</span>
              <span className={cn("text-xs font-semibold tabular-nums", over && "text-amber-700")}>
                {formatHours(total)}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
