import { Draggable } from "@fullcalendar/interaction";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { formatDay } from "@/lib/format";
import type { BacklogRow, ToReassignRow } from "./api";
import type { CandidateTarget } from "./CandidatesDialog";
import { priorityColor } from "./gantt";

function tradesText(row: BacklogRow): string {
  if (!row.trades.length) return `${Number(row.hours_to_plan)} h`;
  return row.trades.map((trade) => `${trade.code} ${Number(trade.hours)} h`).join(", ");
}

/** Backlog à glisser sur le planning, et affectations à réaffecter (règle 15). */
export function BacklogPanel({
  rows,
  reassign,
  onCandidates,
  onDragging,
}: {
  rows: BacklogRow[];
  reassign: ToReassignRow[];
  onCandidates: (target: CandidateTarget) => void;
  /** Bloc 6.4 : semaine d'échéance hachurée pendant qu'on glisse un préventif. */
  onDragging?: (week: { start: string; end: string } | null) => void;
}) {
  const { t, i18n } = useTranslation();
  const list = useRef<HTMLUListElement>(null);

  useEffect(() => {
    if (!list.current) return;
    const draggable = new Draggable(list.current, {
      itemSelector: "[data-work-order]",
      eventData: (element) => ({
        title: element.dataset.title ?? "",
        duration: { hours: Number(element.dataset.hours) || 1 },
        create: true,
        extendedProps: { workOrder: element.dataset.workOrder },
      }),
    });
    return () => draggable.destroy();
  }, []);

  return (
    <div className="grid content-start gap-4">
      <section
        aria-label={t("planning.backlogCount", { count: rows.length })}
        className="grid gap-2"
      >
        <h2 className="font-medium">{t("planning.backlogCount", { count: rows.length })}</h2>
        <p className="text-xs text-muted-foreground">{t("planning.dragHint")}</p>
        <ul ref={list} className="grid gap-2">
          {rows.map((row) => (
            <li
              key={row.id}
              aria-label={`${row.code} · ${row.title}`}
              data-work-order={row.id}
              data-title={`${row.code} · ${row.title}`}
              data-hours={Number(row.hours_to_plan) || 1}
              onMouseDown={() =>
                row.due_week_start &&
                row.due_week_end &&
                onDragging?.({ start: row.due_week_start, end: row.due_week_end })
              }
              // Refonte 2 : liseré de la couleur de la priorité, comme les cartes du Gantt.
              style={{ borderLeftColor: priorityColor(row.priority) }}
              className="grid cursor-grab gap-0.5 rounded-md border border-l-4 bg-card px-2 py-1.5 text-sm shadow-xs transition-shadow hover:shadow-sm"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold">{row.code}</span>
                <span
                  className="rounded px-1.5 text-[11px] font-semibold text-white"
                  style={{ background: priorityColor(row.priority) }}
                >{`P${row.priority}`}</span>
              </div>
              <span className="truncate font-medium">{row.title}</span>
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-xs text-muted-foreground">
                  {[row.asset_code, tradesText(row)].filter(Boolean).join(" · ")}
                  {row.due_date && ` · ${formatDay(row.due_date.slice(0, 10), i18n.language)}`}
                </span>
                <Button
                  size="xs"
                  variant="outline"
                  aria-label={t("planning.candidatesOf", { code: row.code })}
                  onClick={() =>
                    onCandidates({
                      workOrder: row.id,
                      code: row.code,
                      title: row.title,
                      hours: Number(row.hours_to_plan) || 1,
                    })
                  }
                >
                  {t("planning.candidates")}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <section
        aria-label={t("planning.toReassign", { count: reassign.length })}
        className="grid gap-2"
      >
        <h2 className="font-medium">{t("planning.toReassign", { count: reassign.length })}</h2>
        {reassign.length === 0 ? (
          <p className="text-xs text-muted-foreground">{t("planning.nothingToReassign")}</p>
        ) : (
          <ul className="grid gap-2">
            {reassign.map((row) => (
              <li
                key={row.id}
                className="grid gap-1 rounded-md border border-amber-500 p-2 text-sm"
              >
                <span className="font-mono">{row.code}</span>
                <span className="text-xs text-muted-foreground">
                  {row.employee_name} · {row.reason}
                </span>
                <div>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={t("planning.reassignOf", { code: row.code })}
                    onClick={() =>
                      onCandidates({
                        workOrder: row.work_order,
                        code: row.code,
                        title: row.title,
                        hours: Number(row.hours) || 1,
                        assignment: row.id,
                      })
                    }
                  >
                    {t("planning.reassign")}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
