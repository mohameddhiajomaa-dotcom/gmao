import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { formatTimestamp } from "@/features/audit/format";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { useCancelRequest, useWorkRequests, type WorkRequest } from "./api";
import { RequestTimeline, UrgencyBadge } from "./labels";
import { NewRequestDialog } from "./NewRequestDialog";

/** « Mes demandes » (SPEC 5) : le demandeur suit chacune de ses demandes. */
export function MyRequestsPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [cancelling, setCancelling] = useState<WorkRequest | null>(null);
  const { data, isPending } = useWorkRequests({ mine: true, ordering: "-requested_at", page });
  const cancel = useCancelRequest();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";

  async function confirmCancel() {
    if (!cancelling) return;
    try {
      await cancel.mutateAsync(cancelling.id);
      toast.success(t("workRequests.cancelled"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("workRequests.mine")}</h1>
        <Button onClick={() => setCreating(true)}>{t("workRequests.new")}</Button>
      </div>
      {isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : !data || data.results.length === 0 ? (
        <p className="text-muted-foreground">{t("workRequests.none")}</p>
      ) : (
        <div className="grid max-w-3xl gap-3">
          {data.results.map((request) => (
            <article key={request.id} className="grid gap-3 rounded-lg border p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="grid gap-1">
                  <p className="font-medium">
                    <span className="font-mono text-muted-foreground">{request.code}</span>{" "}
                    {request.title}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {[request.asset_code, request.location_name].filter(Boolean).join(" · ")} ·{" "}
                    {formatTimestamp(request.requested_at, language, timeZone)}
                  </p>
                </div>
                <UrgencyBadge urgency={request.urgency ?? "NORMAL"} />
              </div>
              <RequestTimeline request={request} />
              {request.on_call_notice && (
                <p className="text-sm">
                  {t(
                    `workRequests.onCallNotice.${request.on_call_notice.mode}`,
                    request.on_call_notice,
                  )}
                </p>
              )}
              {request.work_order_code && (
                <p className="text-xs text-muted-foreground">
                  {t("workRequests.workOrder", { code: request.work_order_code })}
                </p>
              )}
              {request.can_cancel && (
                <div>
                  <Button variant="outline" size="sm" onClick={() => setCancelling(request)}>
                    {t("workRequests.cancel")}
                  </Button>
                </div>
              )}
            </article>
          ))}
          {(data.next || data.previous) && (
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
      )}
      {creating && <NewRequestDialog onOpenChange={setCreating} />}
      <ConfirmDialog
        open={cancelling !== null}
        onOpenChange={(open) => !open && setCancelling(null)}
        title={t("workRequests.cancelTitle", { code: cancelling?.code ?? "" })}
        confirmLabel={t("workRequests.confirm")}
        destructive
        onConfirm={confirmCancel}
      />
    </div>
  );
}
