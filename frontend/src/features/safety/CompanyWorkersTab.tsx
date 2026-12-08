import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { formatDay } from "@/lib/format";
import { useExternalWorkers } from "./api";

/** Fiche tiers › « Intervenants » (lot 23.1) : personnel du prestataire, accueil, plan, période. */
export function CompanyWorkersTab({ companyId }: { companyId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: workers = [], isPending } = useExternalWorkers(companyId);
  const today = new Date().toISOString().slice(0, 10);
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (workers.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("safety.noWorker")}</p>;
  }
  const day = (value: string | null | undefined) => (value ? formatDay(value, language) : "—");
  return (
    <table className="w-full text-sm" aria-label={t("safety.workers")}>
      <thead>
        <tr className="border-b text-left text-muted-foreground">
          <th className="py-2 pr-3 font-medium">{t("safety.person")}</th>
          <th className="py-2 pr-3 font-medium">{t("safety.site")}</th>
          <th className="py-2 pr-3 font-medium">{t("safety.induction")}</th>
          <th className="py-2 pr-3 font-medium">{t("safety.fields.prevention_plan_ref")}</th>
          <th className="py-2 pr-3 font-medium">{t("safety.period")}</th>
          <th className="py-2 font-medium">{t("safety.fields.access_badge")}</th>
        </tr>
      </thead>
      <tbody>
        {workers.map((worker) => {
          const planExpired = Boolean(
            worker.prevention_plan_valid_until && worker.prevention_plan_valid_until < today,
          );
          return (
            <tr key={worker.employee} className="border-b align-top">
              <td className="py-2 pr-3">
                <Link
                  to="/employees/$employeeId"
                  params={{ employeeId: worker.employee }}
                  className="underline-offset-2 hover:underline"
                >
                  {worker.employee_name}
                </Link>
              </td>
              <td className="py-2 pr-3">{worker.site_code}</td>
              <td className="py-2 pr-3">
                {worker.induction_valid ? (
                  <Badge variant="outline">
                    {t("safety.validUntilShort", { date: day(worker.induction_valid_until) })}
                  </Badge>
                ) : (
                  <Badge variant="destructive">{t("safety.noValidInduction")}</Badge>
                )}
              </td>
              <td className={`py-2 pr-3 ${planExpired ? "text-destructive" : ""}`}>
                {worker.prevention_plan_ref || "—"}
                {worker.prevention_plan_valid_until &&
                  ` · ${day(worker.prevention_plan_valid_until)}`}
              </td>
              <td className="py-2 pr-3">
                {day(worker.intervention_start)} → {day(worker.intervention_end)}
              </td>
              <td className="py-2">{worker.access_badge || "—"}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
