import { Link } from "@tanstack/react-router";
import { X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AssetStatusBadge, CriticalityBadge } from "@/features/assets/labels";
import type { AssetStatus } from "@/features/assets/api";
import type { HealthBand } from "@/features/health/api";
import { HealthBadge } from "@/features/health/HealthBadge";
import { usePlanSummary } from "./api";

/** Fiche résumée d'une machine cliquée sur le plan (SPEC 4.3) ; la santé (lot 28.2) vient de
 * l'état en direct du plan, calculé en un lot pour toutes les machines placées. */
export function MachineSummaryPanel({
  assetId,
  health,
  onClose,
}: {
  assetId: string;
  health: { score: number; band: HealthBand } | null;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { data, isPending } = usePlanSummary(assetId);
  const language = i18n.resolvedLanguage ?? "fr";

  return (
    <aside
      aria-label={t("floorPlans.summary")}
      className="grid content-start gap-3 rounded-lg border bg-card p-3 text-sm"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="grid gap-0.5">
          <span className="font-mono text-xs text-muted-foreground">{data?.code}</span>
          <span className="font-medium">{data?.name ?? t("common.loading")}</span>
        </div>
        <Button size="icon" variant="ghost" aria-label={t("common.close")} onClick={onClose}>
          <X className="size-4" />
        </Button>
      </div>
      {isPending || !data ? null : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <AssetStatusBadge status={data.status as AssetStatus} />
            <CriticalityBadge criticality={data.criticality} />
            {data.family_name && <Badge variant="outline">{data.family_name}</Badge>}
          </div>
          <section className="grid gap-1">
            <h3 className="font-medium">
              {t("floorPlans.openOrders", { count: data.open_count })}
            </h3>
            {data.open_work_orders.length === 0 ? (
              <p className="text-muted-foreground">{t("floorPlans.noOpenOrders")}</p>
            ) : (
              <ul className="grid gap-1">
                {data.open_work_orders.map((order) => (
                  <li key={order.id} className="flex flex-wrap items-center gap-2">
                    <Link
                      to="/work-orders/$workOrderId"
                      params={{ workOrderId: order.id }}
                      className="font-mono hover:underline"
                    >
                      {order.code}
                    </Link>
                    <span className="truncate">{order.title}</span>
                    <span className="text-xs text-muted-foreground">
                      P{order.priority} · {order.status_label}
                    </span>
                    {order.overdue && <Badge variant="destructive">{t("home.overdue")}</Badge>}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <p>
            <span className="text-muted-foreground">{t("floorPlans.nextPm")} : </span>
            {data.next_pm
              ? `${new Intl.DateTimeFormat(language).format(new Date(data.next_pm.due_date))} · ${data.next_pm.name}`
              : "—"}
          </p>
          <p data-testid="plan-health" className="flex items-center gap-1">
            <span className="text-muted-foreground">{t("floorPlans.health")} : </span>
            {health ? (
              <Link
                to="/assets/$assetId"
                params={{ assetId: data.id }}
                search={{ tab: "health" }}
                className="hover:underline"
              >
                <HealthBadge score={health.score} band={health.band} withLabel />
              </Link>
            ) : (
              "—"
            )}
          </p>
          {data.isolation_points.length > 0 && (
            <section className="grid gap-1">
              <h3 className="font-medium">{t("floorPlans.isolationPoints")}</h3>
              <ol className="grid list-decimal gap-0.5 pl-5">
                {data.isolation_points.map((point) => (
                  <li key={point.sequence}>
                    {point.isolation_point}
                    {point.safety_point_code && (
                      <span className="ml-1 font-mono text-xs text-muted-foreground">
                        ({point.safety_point_code})
                      </span>
                    )}
                  </li>
                ))}
              </ol>
            </section>
          )}
          <Button asChild size="sm" className="justify-self-start">
            <Link to="/assets/$assetId" params={{ assetId: data.id }}>
              {t("floorPlans.openSheet")}
            </Link>
          </Button>
        </>
      )}
    </aside>
  );
}
