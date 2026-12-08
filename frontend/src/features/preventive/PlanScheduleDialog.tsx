import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { formatDay } from "@/lib/format";
import { usePlanSchedule } from "./api";

const STATE: Record<string, string> = {
  COMPLETED: "DONE",
  CLOSED: "DONE",
  CANCELLED: "SKIPPED",
};

/** Échéancier d'un plan : 5 prochaines échéances et derniers OT (04-ecrans § 3.6). */
export function PlanScheduleDialog({
  plan,
  onOpenChange,
}: {
  plan: { id: string; code: string };
  onOpenChange: (open: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const { data } = usePlanSchedule(plan.id);
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("preventive.scheduleOf", { code: plan.code })}</DialogTitle>
        </DialogHeader>
        {!data ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : (
          <div className="grid gap-4 text-sm">
            <section className="grid gap-1">
              <h3 className="font-medium">{t("preventive.nextDues")}</h3>
              {data.next.length === 0 ? (
                <p className="text-muted-foreground">{t("preventive.noNextDue")}</p>
              ) : (
                <ul className="grid gap-0.5">
                  {data.next.map((day) => (
                    <li key={day}>{formatDay(day, i18n.language)}</li>
                  ))}
                </ul>
              )}
            </section>
            <section className="grid gap-1">
              <h3 className="font-medium">{t("preventive.lastOrders")}</h3>
              {data.history.length === 0 ? (
                <p className="text-muted-foreground">{t("preventive.noOrder")}</p>
              ) : (
                <ul className="grid gap-0.5">
                  {data.history.map((row) => (
                    <li key={row.id} className="flex flex-wrap gap-2">
                      <Link
                        to="/work-orders/$workOrderId"
                        params={{ workOrderId: row.id }}
                        className="font-mono underline"
                      >
                        {row.code}
                      </Link>
                      <span>{formatDay(row.pm_due_date, i18n.language)}</span>
                      <span className="text-muted-foreground">
                        {t(`preventive.occurrence.${STATE[row.base_state] ?? "PLANNED"}`)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
