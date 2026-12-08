import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { useItemTracking } from "@/features/serials/api";
import { DeclareMountedUnitDialog } from "@/features/serials/DeclareMountedUnitDialog";
import { useMountingHistory, type Mounting } from "@/features/work-orders/components-api";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import type { Asset } from "./api";

const DAY_MS = 86_400_000;

function WorkOrderLink({ id, code }: { id: string | null; code: string | null }) {
  if (!id || !code) return null;
  return (
    <Link
      to="/work-orders/$workOrderId"
      params={{ workOrderId: id }}
      className="font-mono underline-offset-2 hover:underline"
    >
      {code}
    </Link>
  );
}

/** Poses et déposes (règle 5) : frise, de la plus récente à la plus ancienne ; sur une machine,
 * celles de tous ses composants. */
export function MountingHistoryTab({ asset }: { asset: Asset }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [page, setPage] = useState(1);
  const [declaring, setDeclaring] = useState(false);
  const { data, isPending } = useMountingHistory(asset.id, page);
  // Lot 20.1 : composant dont la pièce est sérialisée, sans unité montée connue.
  const serialSpare = useItemTracking(asset.spare_item) === "SERIAL";
  const openRow = data?.results.find((row) => !row.removed_at);
  const canDeclare =
    asset.node_type === "COMPONENT" &&
    serialSpare &&
    !openRow?.serial_number &&
    hasPerm(me, "assets.change_asset", asset.site);
  const declareBar = canDeclare && (
    <div>
      <Button size="sm" variant="outline" onClick={() => setDeclaring(true)}>
        {t("serials.declare")}
      </Button>
      {declaring && (
        <DeclareMountedUnitDialog componentId={asset.id} onClose={() => setDeclaring(false)} />
      )}
    </div>
  );
  const language = i18n.resolvedLanguage ?? "fr";
  const date = new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeZone: me?.organisation?.timezone ?? "Africa/Tunis",
  });

  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (!data || data.results.length === 0)
    return (
      <div className="grid gap-3">
        {declareBar}
        <p className="text-sm text-muted-foreground">{t("assets.mounting.none")}</p>
      </div>
    );

  const days = (row: Mounting) => {
    if (!row.mounted_at) return null;
    const end = row.removed_at ? new Date(row.removed_at) : new Date();
    return Math.round((end.getTime() - new Date(row.mounted_at).getTime()) / DAY_MS);
  };

  return (
    <div className="grid gap-4">
      {declareBar}
      <ul aria-label={t("assets.tabs.mounting")} className="grid gap-3 border-l pl-4">
        {data.results.map((row) => {
          const duration = days(row);
          return (
            <li key={row.id} className="relative grid gap-1 text-sm">
              <span
                aria-hidden
                className={`absolute -left-[21px] top-1.5 size-2.5 rounded-full ${
                  row.removed_at ? "bg-muted-foreground" : "bg-emerald-500"
                }`}
              />
              <div className="font-medium">
                {asset.node_type !== "COMPONENT" && (
                  <span className="font-mono">{row.asset_code} · </span>
                )}
                <span className="font-mono">{row.item_code}</span> {row.item_name}
                {Number(row.quantity) !== 1 && ` × ${Number(row.quantity)}`}
                {row.serial_unit && row.serial_number && (
                  <>
                    {" · "}
                    <Link
                      to="/stock/serial-units/$unitId"
                      params={{ unitId: row.serial_unit }}
                      className="font-mono underline-offset-2 hover:underline"
                    >
                      {t("serials.numberShort", { number: row.serial_number })}
                    </Link>
                  </>
                )}
              </div>
              <div className="flex flex-wrap gap-x-2 text-muted-foreground">
                <span>
                  {row.mounted_at
                    ? t("assets.mounting.mountedOn", {
                        date: date.format(new Date(row.mounted_at)),
                      })
                    : t("assets.mounting.mountedUnknown")}
                </span>
                <WorkOrderLink id={row.mount_work_order} code={row.mount_work_order_code} />
                {duration != null && (
                  <span>
                    ·{" "}
                    {t(row.removed_at ? "assets.mounting.lasted" : "assets.mounting.inPlace", {
                      count: duration,
                    })}
                  </span>
                )}
              </div>
              {row.removed_at && (
                <div className="flex flex-wrap gap-x-2">
                  <span>
                    {t("assets.mounting.removedOn", {
                      date: date.format(new Date(row.removed_at)),
                    })}
                    {row.removal_reason_label && ` — ${row.removal_reason_label}`}
                    {row.removal_comment && ` · ${row.removal_comment}`}
                    {row.removal_destination &&
                      ` · ${t(`serials.destinations.${row.removal_destination}`)}`}
                  </span>
                  <WorkOrderLink id={row.removal_work_order} code={row.removal_work_order_code} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {(data.previous || data.next) && (
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="outline"
            disabled={!data.previous}
            onClick={() => setPage((value) => value - 1)}
          >
            {t("common.previous")}
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={!data.next}
            onClick={() => setPage((value) => value + 1)}
          >
            {t("common.next")}
          </Button>
        </div>
      )}
    </div>
  );
}
