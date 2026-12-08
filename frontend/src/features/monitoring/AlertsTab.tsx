import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/features/purchasing/messages";
import { useMe } from "@/lib/auth/session";
import { hasPerm } from "@/lib/auth/permissions";
import {
  formatValue,
  useAlertAction,
  useAlerts,
  type AlertFilter,
  type MeasurementAlert,
} from "./api";
import { StatusBadge } from "./labels";

function CloseDialog({ alert, onClose }: { alert: MeasurementAlert; onClose: () => void }) {
  const { t } = useTranslation();
  const act = useAlertAction();
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  async function submit() {
    try {
      await act.mutateAsync({ id: alert.id, close: comment.trim() });
      toast.success(t("monitoring.alerts.closed"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("monitoring.alerts.closeTitle", {
              point: alert.point_name,
              asset: alert.asset_code,
            })}
          </DialogTitle>
        </DialogHeader>
        <div className="grid gap-1">
          <Label htmlFor="alert-comment">{t("monitoring.alerts.comment")}</Label>
          <Textarea
            id="alert-comment"
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={!comment.trim() || act.isPending} onClick={() => void submit()}>
            {t("monitoring.alerts.closeConfirm")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Alertes de mesure : ouvertes (alarmes d'abord), acquittées, closes ; Acquitter, Clore. */
export function AlertsTab() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [filter, setFilter] = useState<AlertFilter>("open");
  const { data: alerts = [], isPending } = useAlerts(filter);
  const act = useAlertAction();
  const [closing, setClosing] = useState<MeasurementAlert | null>(null);
  const when = (value: string | null | undefined) =>
    value
      ? new Date(value).toLocaleString(i18n.language, { dateStyle: "short", timeStyle: "short" })
      : "—";
  const sorted = [...alerts].sort(
    (left, right) =>
      Number(right.level === "ALARM") - Number(left.level === "ALARM") ||
      right.raised_at.localeCompare(left.raised_at),
  );
  return (
    <div className="grid gap-3">
      <div className="flex items-end gap-2">
        <div className="grid gap-1">
          <Label htmlFor="alerts-filter">{t("monitoring.alerts.filter")}</Label>
          <NativeSelect
            id="alerts-filter"
            value={filter}
            onChange={(event) => setFilter(event.target.value as AlertFilter)}
          >
            <NativeSelectOption value="open">{t("monitoring.alerts.open")}</NativeSelectOption>
            <NativeSelectOption value="ACKNOWLEDGED">
              {t("monitoring.alerts.acknowledged")}
            </NativeSelectOption>
            <NativeSelectOption value="CLOSED">
              {t("monitoring.alerts.closedList")}
            </NativeSelectOption>
          </NativeSelect>
        </div>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : sorted.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("monitoring.alerts.none")}</p>
      ) : (
        <table className="w-full text-sm" aria-label={t("monitoring.alerts.title")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.machine")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.point")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.level")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.values")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.raised")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.request")}</th>
              <th className="py-2" />
            </tr>
          </thead>
          <tbody>
            {sorted.map((alert) => {
              const canManage = hasPerm(me, "monitoring.change_measurementalert", alert.site);
              const unit = alert.unit_code ?? "";
              return (
                <tr
                  key={alert.id}
                  aria-label={`${alert.asset_code} ${alert.point_name}`}
                  className="border-b align-top"
                >
                  <td className="py-2 pr-3">
                    <Link
                      to="/assets/$assetId"
                      params={{ assetId: alert.asset }}
                      search={{ tab: "monitoring" }}
                      className="font-medium hover:underline"
                    >
                      {alert.asset_code}
                    </Link>
                    <span className="block text-xs text-muted-foreground">{alert.asset_name}</span>
                  </td>
                  <td className="py-2 pr-3">{alert.point_name}</td>
                  <td className="py-2 pr-3">
                    <StatusBadge status={alert.level} />
                    {alert.cleared_at && (
                      <span className="block text-xs text-emerald-700">
                        {t("monitoring.alerts.cleared")}
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-xs">
                    {t("monitoring.alerts.lastPeak", {
                      last: `${formatValue(alert.last_value, i18n.language)} ${unit}`.trim(),
                      peak: `${formatValue(alert.peak_value, i18n.language)} ${unit}`.trim(),
                    })}
                  </td>
                  <td className="py-2 pr-3 text-xs">{when(alert.raised_at)}</td>
                  <td className="py-2 pr-3 text-xs">
                    {alert.work_request_code ?? (alert.request_note || "—")}
                  </td>
                  <td className="py-2 text-right whitespace-nowrap">
                    {canManage && alert.status === "OPEN" && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={act.isPending}
                        onClick={() =>
                          void act
                            .mutateAsync({ id: alert.id })
                            .catch((error) =>
                              toast.error(errorMessage(error, t("common.unexpectedError"))),
                            )
                        }
                      >
                        {t("monitoring.alerts.acknowledge")}
                      </Button>
                    )}{" "}
                    {canManage && alert.status !== "CLOSED" && (
                      <Button size="sm" variant="outline" onClick={() => setClosing(alert)}>
                        {t("monitoring.alerts.close")}
                      </Button>
                    )}
                    {alert.status === "CLOSED" && (
                      <span className="text-xs text-muted-foreground">{alert.close_comment}</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {closing && <CloseDialog alert={closing} onClose={() => setClosing(null)} />}
    </div>
  );
}
