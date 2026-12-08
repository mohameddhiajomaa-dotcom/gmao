import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { elapsed, isOverdue, slot } from "./format";
import type { ViewWorkOrder } from "./offline/overlay";
import { useNow } from "./useNow";

const PRIORITY: Record<number, string> = {
  1: "bg-red-600 text-white",
  2: "bg-orange-500 text-white",
  3: "bg-amber-400 text-amber-950",
};

/** Carte d'un OT dans « Mes OT » : priorité, code, machine, lieu, créneau, chrono, file. */
export function WorkOrderCard({ wo }: { wo: ViewWorkOrder }) {
  const { t, i18n } = useTranslation();
  const now = useNow(Boolean(wo.timerStartedAt));
  return (
    <Link
      to="/terrain/work-orders/$workOrderId"
      params={{ workOrderId: wo.id }}
      aria-label={`${wo.code} ${wo.title}`}
      className="block rounded-lg border bg-card p-3 shadow-sm active:bg-muted"
    >
      <div className="flex items-start gap-2">
        <span
          className={cn(
            "rounded px-1.5 py-0.5 text-xs font-semibold",
            PRIORITY[wo.priority] ?? "bg-muted text-muted-foreground",
          )}
        >
          {t("terrain.priority", { value: wo.priority })}
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{wo.code}</p>
          <p className="truncate text-sm">{wo.title}</p>
          {wo.asset && (
            <p className="truncate text-sm text-muted-foreground">
              {wo.asset.code} — {wo.asset.name}
            </p>
          )}
          {wo.place && <p className="truncate text-xs text-muted-foreground">{wo.place}</p>}
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
        {slot(wo, i18n.language) && <span>{slot(wo, i18n.language)}</span>}
        <Badge variant="outline">{t(`terrain.states.${wo.base_state}`)}</Badge>
        {isOverdue(wo) && <Badge className="bg-red-100 text-red-900">{t("terrain.overdue")}</Badge>}
        {wo.timerStartedAt && (
          <Badge className="bg-sky-100 text-sky-900">
            {t("terrain.timerRunning", { elapsed: elapsed(wo.timerStartedAt, now) })}
          </Badge>
        )}
        {wo.pendingCount > 0 && (
          <Badge variant="secondary">{t("terrain.pending", { count: wo.pendingCount })}</Badge>
        )}
        {wo.issueCount > 0 && (
          <Badge className="bg-amber-100 text-amber-900">
            {t("terrain.issues", { count: wo.issueCount })}
          </Badge>
        )}
      </div>
      {wo.orphan && <p className="mt-1 text-xs text-amber-700">{t("terrain.orphan")}</p>}
    </Link>
  );
}
