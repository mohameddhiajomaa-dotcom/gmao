import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { downloadFile } from "@/lib/api/files";
import { formatDay } from "@/lib/format";
import { useRenewals } from "./api";

/** Échéance lisible : « Expirée », « Aujourd'hui », « Dans N jours ». */
export function DueBadge({ days }: { days: number }) {
  const { t } = useTranslation();
  if (days < 0) return <Badge variant="destructive">{t("certifications.expired")}</Badge>;
  return (
    <Badge
      className={
        days <= 30
          ? "border-transparent bg-orange-500 text-white"
          : "border-transparent bg-amber-200 text-amber-950"
      }
    >
      {days === 0 ? t("certifications.today") : t("certifications.inDays", { count: days })}
    </Badge>
  );
}

/** Personnel › Habilitations : à renouveler sous 60 jours, expirées comprises (SPEC 9.5). */
export function CertificationsPage() {
  const { t, i18n } = useTranslation();
  const { data: rows = [], isPending } = useRenewals(60);
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">{t("certifications.title")}</h1>
        <Button
          variant="outline"
          onClick={() =>
            void downloadFile("/api/v1/certifications/renewals/", "a-renouveler.xlsx", {
              within: "60",
              export: "xlsx",
            }).catch(() => toast.error(t("common.unexpectedError")))
          }
        >
          {t("certifications.export")}
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">{t("certifications.help")}</p>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("certifications.nothing")}</p>
      ) : (
        <table aria-label={t("certifications.renewals")} className="w-full max-w-4xl text-sm">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="p-2 font-normal">{t("certifications.person")}</th>
              <th className="p-2 font-normal">{t("certifications.what")}</th>
              <th className="p-2 font-normal">{t("certifications.expiresOn")}</th>
              <th className="p-2 font-normal" />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.kind}-${row.id}`} className="border-b last:border-0">
                <td className="p-2">
                  <Link
                    to="/employees/$employeeId"
                    params={{ employeeId: row.employee }}
                    className="underline-offset-2 hover:underline"
                  >
                    {row.employee_name}
                  </Link>
                </td>
                <td className="p-2 font-medium">{row.label}</td>
                <td className="p-2">{formatDay(row.expires_on, i18n.language)}</td>
                <td className="p-2">
                  <DueBadge days={row.days_left} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
