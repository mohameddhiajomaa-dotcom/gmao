import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { hasPerm, usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { percent, useEmployeeIndicators, useTeamIndicators } from "./api";

function isoDay(day: Date): string {
  const month = String(day.getMonth() + 1).padStart(2, "0");
  return `${day.getFullYear()}-${month}-${String(day.getDate()).padStart(2, "0")}`;
}

/** Indicateurs › Équipes (SPEC 9.10) : occupation, préventif / correctif, réel / prévu. */
export function TeamIndicators() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const today = new Date();
  const [period, setPeriod] = useState({
    from: isoDay(new Date(today.getFullYear(), today.getMonth(), today.getDate() - 29)),
    to: isoDay(today),
  });
  const allowed =
    hasPerm(me, "work.view_team_indicators", site) || hasPerm(me, "work.view_team_timesheet");
  const { data: rows = [] } = useTeamIndicators(allowed ? site : null, period);
  if (!allowed) return null;
  return (
    <section className="grid gap-2" aria-labelledby="team-indicators">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 id="team-indicators" className="text-lg font-semibold">
          {t("teamIndicators.title")}
        </h2>
        <div className="flex items-center gap-2 text-sm">
          <Input
            type="date"
            aria-label={t("teamIndicators.from")}
            value={period.from}
            onChange={(event) => setPeriod({ ...period, from: event.target.value })}
          />
          <Input
            type="date"
            aria-label={t("teamIndicators.to")}
            value={period.to}
            onChange={(event) => setPeriod({ ...period, to: event.target.value })}
          />
        </div>
      </div>
      {!site ? (
        <p className="text-sm text-muted-foreground">{t("teamIndicators.pickSite")}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("teamIndicators.none")}</p>
      ) : (
        <table className="w-full max-w-4xl text-sm" aria-label={t("teamIndicators.title")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("teamIndicators.team")}</th>
              <th className="py-2 pr-3 font-medium">{t("teamIndicators.occupancy")}</th>
              <th className="py-2 pr-3 font-medium">{t("teamIndicators.preventive")}</th>
              <th className="py-2 pr-3 font-medium">{t("teamIndicators.corrective")}</th>
              <th className="py-2 font-medium">{t("teamIndicators.actualVsPlanned")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.team} className="border-b">
                <td className="py-2 pr-3">
                  {row.name}
                  <span className="block text-xs text-muted-foreground">
                    {t("teamIndicators.hours", {
                      worked: Number(row.wo_hours),
                      capacity: Number(row.capacity_hours),
                    })}
                  </span>
                </td>
                <td className="py-2 pr-3">{percent(row.occupancy)}</td>
                <td className="py-2 pr-3">{percent(row.preventive_share)}</td>
                <td className="py-2 pr-3">{percent(row.corrective_share)}</td>
                <td className="py-2">{percent(row.actual_vs_planned)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/** Fiche › Activité : indicateurs individuels, responsable seulement (SPEC 9.10). */
export function IndividualIndicators({
  employeeId,
  siteId,
}: {
  employeeId: string;
  siteId: string;
}) {
  const { t } = useTranslation();
  const allowed = usePermission("work.view_individual_indicators", siteId);
  const { data } = useEmployeeIndicators(employeeId, allowed);
  if (!allowed || !data) return null;
  const cells = [
    ["occupancy", percent(data.occupancy)],
    ["preventive", percent(data.preventive_share)],
    ["corrective", percent(data.corrective_share)],
    ["actualVsPlanned", percent(data.actual_vs_planned)],
  ] as const;
  return (
    <section className="grid gap-2" aria-labelledby="individual-indicators">
      <h2 id="individual-indicators" className="text-lg font-semibold">
        {t("teamIndicators.individualTitle")}
      </h2>
      <p className="text-xs text-muted-foreground">{t("teamIndicators.individualHelp")}</p>
      <dl className="grid max-w-3xl grid-cols-2 gap-3 sm:grid-cols-4">
        {cells.map(([key, value]) => (
          <div key={key} className="rounded-md border p-3">
            <dt className="text-xs text-muted-foreground">{t(`teamIndicators.${key}`)}</dt>
            <dd className="text-lg font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
