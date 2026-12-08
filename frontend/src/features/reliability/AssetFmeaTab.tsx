import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useFailureModes, useFmeas } from "./api";
import { CriticalityPill, FmeaStatusBadge } from "./labels";
import { NewFmeaDialog } from "./NewFmeaDialog";

type AssetLike = { id: string; code: string; name: string; site: string; node_type: string };

/** Onglet « AMDEC » d'une machine (ses AMDEC et celles de ses composants) ou d'un composant
 * (son AMDEC et ses modes de défaillance, avec ceux de l'AMDEC générique de son type). */
export function AssetFmeaTab({ asset }: { asset: AssetLike }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const canCreate = hasPerm(me, "reliability.add_fmea", asset.site);
  const isComponent = asset.node_type === "COMPONENT";
  const { data, isPending } = useFmeas({ asset: asset.id, includeComponents: true });
  const { data: modes = [] } = useFailureModes(asset.id, isComponent);
  const [creating, setCreating] = useState(false);
  const rows = (data?.results ?? []).filter((row) => row.status !== "ARCHIVED");
  // Une AMDEC vivante (brouillon ou validée) de l'équipement : elle évolue par révision.
  const own = rows.some((row) => row.asset === asset.id);

  return (
    <div className="grid gap-6">
      <section className="grid gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">{t("reliability.assetTab.title")}</h2>
          {canCreate && !own && (
            <Button size="sm" onClick={() => setCreating(true)}>
              {t("reliability.new")}
            </Button>
          )}
        </div>
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("reliability.assetTab.none")}</p>
        ) : (
          <ul className="grid gap-2 text-sm" aria-label={t("reliability.assetTab.title")}>
            {rows.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center gap-3 rounded-md border p-2">
                <Link
                  to="/reliability/fmeas/$fmeaId"
                  params={{ fmeaId: row.id }}
                  className="font-mono underline-offset-4 hover:underline"
                >
                  {row.code} · {t("reliability.revisionShort", { revision: row.revision })}
                </Link>
                <FmeaStatusBadge status={row.status} />
                <span>
                  {row.asset_code} {row.title}
                </span>
                <span className="text-muted-foreground">
                  {t("reliability.linesCount", { count: row.lines_count })}
                </span>
                {row.max_criticality != null && (
                  <CriticalityPill
                    value={row.max_criticality}
                    band={row.critical_count > 0 ? "CRITICAL" : ""}
                  />
                )}
                {row.overdue_actions > 0 && (
                  <span className="font-medium text-destructive">
                    {t("reliability.overdueCount", { count: row.overdue_actions })}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
      {isComponent && (
        <section className="grid gap-2">
          <h2 className="text-lg font-semibold">{t("reliability.assetTab.failureModes")}</h2>
          {modes.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("reliability.assetTab.noMode")}</p>
          ) : (
            <table className="w-full text-sm" aria-label={t("reliability.assetTab.failureModes")}>
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">{t("reliability.fields.failure_mode")}</th>
                  <th className="py-2 pr-3 font-medium">{t("reliability.fields.effect")}</th>
                  <th className="py-2 pr-3 font-medium">{t("reliability.fields.cause")}</th>
                  <th className="py-2 pr-3 text-center font-medium">C</th>
                  <th className="py-2 font-medium">{t("reliability.assetTab.source")}</th>
                </tr>
              </thead>
              <tbody>
                {modes.map((mode) => (
                  <tr key={mode.line} className="border-b align-top">
                    <td className="py-2 pr-3">{mode.failure_mode}</td>
                    <td className="py-2 pr-3">{mode.effect}</td>
                    <td className="py-2 pr-3">{mode.cause}</td>
                    <td className="py-2 pr-3 text-center">
                      <CriticalityPill value={mode.criticality} band={mode.band} />
                    </td>
                    <td className="py-2">
                      {t(`reliability.assetTab.sources.${mode.source}`, { code: mode.fmea_code })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
      {creating && (
        <NewFmeaDialog
          asset={{ id: asset.id, code: asset.code, name: asset.name }}
          onClose={() => setCreating(false)}
          onCreated={(fmea) =>
            void navigate({ to: "/reliability/fmeas/$fmeaId", params: { fmeaId: fmea.id } })
          }
        />
      )}
    </div>
  );
}
