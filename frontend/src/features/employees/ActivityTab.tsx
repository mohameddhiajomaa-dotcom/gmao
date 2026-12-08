import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { useWorkOrders } from "@/features/work-orders/api";
import { StatusBadge } from "@/features/work-orders/labels";

/** OT d'une personne (responsable, intervenant prévu ou pointage) et ses heures. */
export function ActivityTab({ employeeId }: { employeeId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [page, setPage] = useState(1);
  const { data, isPending } = useWorkOrders({ employee: employeeId, page });
  if (isPending) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  const rows = data?.results ?? [];
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("employees.activity.none")}</p>;
  }

  return (
    <div className="grid max-w-4xl gap-2">
      <table className="w-full text-sm">
        <thead className="text-left text-muted-foreground">
          <tr>
            <th className="py-1 font-medium">{t("workOrders.code")}</th>
            <th className="py-1 font-medium">{t("workOrders.titleField")}</th>
            <th className="py-1 font-medium">{t("workOrders.status")}</th>
            <th className="py-1 font-medium">{t("employees.activity.hours")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t">
              <td className="py-2">
                <Link
                  to="/work-orders/$workOrderId"
                  params={{ workOrderId: row.id }}
                  className="font-mono hover:underline"
                >
                  {row.code}
                </Link>
              </td>
              <td className="py-2">{row.title}</td>
              <td className="py-2">
                <StatusBadge status={row.status} />
              </td>
              <td className="py-2">
                {row.employee_hours
                  ? Number(row.employee_hours).toLocaleString(language, {
                      minimumFractionDigits: 2,
                    })
                  : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {data && (data.next || data.previous) && (
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={!data.previous}
            onClick={() => setPage(page - 1)}
          >
            {t("common.previous")}
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={!data.next}
            onClick={() => setPage(page + 1)}
          >
            {t("common.next")}
          </Button>
        </div>
      )}
    </div>
  );
}
