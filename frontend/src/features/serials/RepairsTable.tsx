import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatMoney } from "@/features/kpis/format";
import { formatDay } from "@/lib/format";
import { ReturnFromRepairDialog } from "./RepairDialogs";
import { useCancelRepair, type ComponentRepair } from "./repairs-api";

function CancelButton({ repair }: { repair: ComponentRepair }) {
  const { t } = useTranslation();
  const cancel = useCancelRepair(repair.id);
  async function run() {
    try {
      await cancel.mutateAsync("");
      toast.success(t("repairs.cancelled", { code: repair.code }));
    } catch (error) {
      const detail = (error as { detail?: string })?.detail;
      toast.error(detail ?? t("common.unexpectedError"));
    }
  }
  return (
    <Button size="sm" variant="ghost" disabled={cancel.isPending} onClick={() => void run()}>
      {t("repairs.cancel")}
    </Button>
  );
}

/** Tableau des réparations (page « Rotables » et fiche d'unité). */
export function RepairsTable({ repairs }: { repairs: ComponentRepair[] }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [returning, setReturning] = useState<ComponentRepair | null>(null);
  if (repairs.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("repairs.none")}</p>;
  }
  return (
    <>
      <table className="w-full text-sm" aria-label={t("repairs.title")}>
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-2 pr-3 font-medium">{t("repairs.code")}</th>
            <th className="py-2 pr-3 font-medium">{t("serials.number")}</th>
            <th className="py-2 pr-3 font-medium">{t("repairs.type")}</th>
            <th className="py-2 pr-3 font-medium">{t("repairs.sentAt")}</th>
            <th className="py-2 pr-3 font-medium">{t("repairs.expectedReturn")}</th>
            <th className="py-2 pr-3 font-medium">{t("repairs.status")}</th>
            <th className="py-2 pr-3 text-right font-medium">{t("repairs.cost")}</th>
            <th className="py-2 font-medium">
              <span className="sr-only">{t("rotables.actions")}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {repairs.map((repair) => (
            <tr key={repair.id} className="border-b align-top">
              <td className="py-2 pr-3 font-mono">{repair.code}</td>
              <td className="py-2 pr-3">
                <Link
                  to="/stock/serial-units/$unitId"
                  params={{ unitId: repair.serial_unit }}
                  className="font-mono underline-offset-2 hover:underline"
                >
                  {repair.serial_number}
                </Link>
                <div className="text-xs text-muted-foreground">{repair.item_code}</div>
              </td>
              <td className="py-2 pr-3">
                {t(`repairs.types.${repair.repair_type}`)}
                <div className="text-xs text-muted-foreground">
                  {repair.repair_type === "EXTERNAL" ? (
                    <>
                      {repair.repairer_name}
                      {repair.purchase_order && repair.purchase_order_code && (
                        <>
                          {" · "}
                          <Link
                            to="/purchasing/orders/$orderId"
                            params={{ orderId: repair.purchase_order }}
                            className="font-mono underline-offset-2 hover:underline"
                          >
                            {repair.purchase_order_code}
                          </Link>
                        </>
                      )}
                    </>
                  ) : (
                    repair.work_order &&
                    repair.work_order_code && (
                      <Link
                        to="/work-orders/$workOrderId"
                        params={{ workOrderId: repair.work_order }}
                        className="font-mono underline-offset-2 hover:underline"
                      >
                        {repair.work_order_code}
                      </Link>
                    )
                  )}
                </div>
              </td>
              <td className="py-2 pr-3">{formatDay(repair.sent_at.slice(0, 10), language)}</td>
              <td className="py-2 pr-3">
                {repair.expected_return_on ? (
                  <span className={repair.is_overdue ? "font-medium text-red-700" : ""}>
                    {formatDay(repair.expected_return_on, language)}
                  </span>
                ) : (
                  "—"
                )}
              </td>
              <td className="py-2 pr-3">
                {repair.status === "CLOSED" && repair.result ? (
                  <Badge variant="secondary">{t(`repairs.results.${repair.result}`)}</Badge>
                ) : (
                  <Badge variant={repair.is_overdue ? "destructive" : "outline"}>
                    {repair.is_overdue
                      ? t("repairs.overdue")
                      : t(`repairs.statuses.${repair.status}`)}
                  </Badge>
                )}
              </td>
              <td className="py-2 pr-3 text-right tabular-nums">
                {repair.cost != null ? formatMoney(repair.cost, language, "TND") : "—"}
              </td>
              <td className="py-2 text-right whitespace-nowrap">
                {repair.can_change && repair.status === "IN_REPAIR" && (
                  <>
                    <Button size="sm" variant="outline" onClick={() => setReturning(repair)}>
                      {t("repairs.return")}
                    </Button>
                    <CancelButton repair={repair} />
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {returning && (
        <ReturnFromRepairDialog repair={returning} onClose={() => setReturning(null)} />
      )}
    </>
  );
}
