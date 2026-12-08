import { Link } from "@tanstack/react-router";
import { MapPinned } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { usePlanSummary } from "@/features/floor-plans/api";
import { useAssetHealth } from "@/features/health/api";
import { HealthBadge } from "@/features/health/HealthBadge";
import { useOpenAlertCount } from "@/features/monitoring/api";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import type { Asset } from "./api";

const TILE =
  "grid content-start gap-1 rounded-lg border bg-card p-3 text-left shadow-xs transition-colors hover:border-primary/40 hover:bg-accent/40";

function Tile({
  label,
  value,
  onClick,
  tone,
}: {
  label: string;
  value: ReactNode;
  onClick: () => void;
  tone?: "alert";
}) {
  return (
    <button type="button" onClick={onClick} className={TILE}>
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <span
        className={cn("text-xl font-semibold tabular-nums", tone === "alert" && "text-red-700")}
      >
        {value}
      </span>
    </button>
  );
}

/** « En un coup d'œil » de la fiche machine (refonte 1, E84) : santé, OT ouverts, alertes de
 *  mesure, prochain préventif et position sur le plan, chacun menant à son onglet ou à son
 *  module. Une tuile n'apparaît (et n'interroge l'API) qu'avec le droit de lire sa donnée. */
export function AssetGlance({ asset, onTab }: { asset: Asset; onTab: (tab: string) => void }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const canHealth = hasPerm(me, "monitoring.view_measurementpoint", asset.site);
  const canAlerts = hasPerm(me, "monitoring.view_measurementalert", asset.site);
  const canWork = hasPerm(me, "work.view_workorder", asset.site);
  const canPm = hasPerm(me, "preventive.view_pmplan", asset.site);
  const canPlan = hasPerm(me, "locations.view_floorplan", asset.site);
  const { data: health } = useAssetHealth(asset.id, canHealth);
  const { data: summary } = usePlanSummary(asset.id);
  const { data: alerts } = useOpenAlertCount(asset.id, canAlerts);
  const day = (value: string) =>
    new Date(`${value}T12:00`).toLocaleDateString(i18n.language, {
      day: "2-digit",
      month: "2-digit",
    });
  const position = summary?.position;
  return (
    <section
      aria-label={t("assets.glance.title")}
      className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5"
    >
      {canHealth && health && (
        <Tile
          label={t("assets.glance.health")}
          value={
            <HealthBadge score={health.score} band={health.band} withLabel className="text-sm" />
          }
          onClick={() => onTab("health")}
        />
      )}
      {canWork && summary && (
        <Tile
          label={t("assets.glance.openOrders")}
          value={summary.open_count}
          onClick={() => onTab("work-history")}
        />
      )}
      {canAlerts && alerts !== undefined && (
        <Tile
          label={t("assets.glance.alerts")}
          value={alerts}
          tone={alerts > 0 ? "alert" : undefined}
          onClick={() => onTab("monitoring")}
        />
      )}
      {canPm && summary && (
        <Tile
          label={t("assets.glance.nextPm")}
          value={summary.next_pm ? day(summary.next_pm.due_date) : t("assets.glance.none")}
          onClick={() => onTab("maintenance")}
        />
      )}
      {canPlan && position && (
        <Link
          to="/floor-plans"
          search={{ plan: position.floor_plan, asset: asset.id }}
          className={TILE}
        >
          <span className="text-xs font-medium text-muted-foreground">
            {t("assets.glance.onPlan")}
          </span>
          <span className="flex items-center gap-1.5 text-sm font-medium text-primary">
            <MapPinned className="size-4" aria-hidden />
            {position.floor_plan_name || position.floor_plan_location}
          </span>
        </Link>
      )}
    </section>
  );
}
