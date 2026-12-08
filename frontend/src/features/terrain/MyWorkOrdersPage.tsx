import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { useTerrain } from "./offline/context";
import { dateTime, groupWorkOrders } from "./format";
import { WorkOrderCard } from "./WorkOrderCard";

/** Mes OT du jour (lot 26.3, SPEC 15) : en cours, du jour et en retard, à venir, terminés. */
export function MyWorkOrdersPage() {
  const { t, i18n } = useTranslation();
  const { view } = useTerrain();
  if (!view) return null;
  const groups = groupWorkOrders(view.workOrders);
  const sections = [
    ["inProgress", groups.inProgress],
    ["today", groups.today],
    ["upcoming", groups.upcoming],
    ["completed", groups.completed],
  ] as const;
  const empty = view.workOrders.length === 0;
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-semibold">{t("terrain.nav.myWork")}</h1>
      {empty && <p className="text-sm text-muted-foreground">{t("terrain.noWork")}</p>}
      {sections.map(([key, rows]) =>
        rows.length ? (
          <section key={key} aria-label={t(`terrain.sections.${key}`)} className="grid gap-2">
            <h2 className="text-sm font-semibold text-muted-foreground uppercase">
              {t(`terrain.sections.${key}`)}
            </h2>
            {rows.map((wo) => (
              <WorkOrderCard key={wo.id} wo={wo} />
            ))}
          </section>
        ) : null,
      )}
      {view.pendingRequests.length > 0 && (
        <section aria-label={t("terrain.sections.requests")} className="grid gap-2">
          <h2 className="text-sm font-semibold text-muted-foreground uppercase">
            {t("terrain.sections.requests")}
          </h2>
          {view.pendingRequests.map((request) => (
            <div key={request.id} className="rounded-lg border p-3 text-sm">
              <p className="font-medium">{request.title}</p>
              <p className="text-xs text-muted-foreground">
                {view.machines.find((machine) => machine.id === request.asset)?.code ?? ""}{" "}
                {dateTime(request.at, i18n.language)}
              </p>
              <Badge variant="secondary" className="mt-1">
                {t(`terrain.request.urgencies.${request.urgency}`)}
              </Badge>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
