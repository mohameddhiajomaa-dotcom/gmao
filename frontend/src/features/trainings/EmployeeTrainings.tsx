import { useTranslation } from "react-i18next";
import { usePermission } from "@/lib/auth/permissions";
import { formatDay } from "@/lib/format";
import { useEmployeeTrainings } from "./api";

/** Fiche personnel › Compétences : historique des formations de la personne (SPEC 9.6). */
export function EmployeeTrainings({ employeeId }: { employeeId: string }) {
  const { t, i18n } = useTranslation();
  const canRead = usePermission("people.view_trainingparticipation");
  const { data: rows = [] } = useEmployeeTrainings(employeeId, canRead);
  if (!canRead) return null;
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("trainings.history")}</h2>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("trainings.noHistory")}</p>
      ) : (
        <table className="w-full text-sm" aria-label={t("trainings.history")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("trainings.titleField")}</th>
              <th className="py-2 pr-3 font-medium">{t("trainings.startsOn")}</th>
              <th className="py-2 pr-3 font-medium">{t("trainings.duration")}</th>
              <th className="py-2 pr-3 font-medium">{t("trainings.result")}</th>
              <th className="py-2 font-medium">{t("trainings.applied")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b">
                <td className="py-2 pr-3">
                  {row.training_title}
                  {row.provider_label && (
                    <span className="block text-xs text-muted-foreground">
                      {row.provider_label}
                    </span>
                  )}
                </td>
                <td className="py-2 pr-3">{formatDay(row.training_starts_on, i18n.language)}</td>
                <td className="py-2 pr-3">{Number(row.training_duration_hours)} h</td>
                <td className="py-2 pr-3">
                  {t(`trainings.results.${row.result ?? "PENDING"}`)}
                  {row.evaluation ? ` · ${row.evaluation}/5` : ""}
                </td>
                <td className="py-2 text-muted-foreground">{row.applied || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
