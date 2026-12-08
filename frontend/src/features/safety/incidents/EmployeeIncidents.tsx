import { useTranslation } from "react-i18next";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useIncidents } from "./api";
import { IncidentsTable } from "./IncidentViews";

/** Fiche personnel › « EPI et sécurité » : incidents où la personne est concernée (lot 23.2). */
export function EmployeeIncidents({ employeeId, site }: { employeeId: string; site: string }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const canRead = hasPerm(me, "work.view_safetyincident", site);
  const { data } = useIncidents({ employee: employeeId }, canRead);
  if (!canRead) return null;
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("incidents.ofPerson")}</h2>
      <IncidentsTable rows={data?.results ?? []} label={t("incidents.ofPerson")} />
    </section>
  );
}
