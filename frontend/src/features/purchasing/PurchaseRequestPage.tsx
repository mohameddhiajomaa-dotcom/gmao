import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { formatTimestamp } from "@/features/audit/format";
import { HistoryList } from "@/features/audit/HistoryList";
import { formatAmount } from "@/features/kpis/format";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import {
  usePurchaseRequest,
  useRequestAction,
  type PurchaseRequest,
  type RequestAction,
} from "./api";
import { RequestStatusBadge } from "./labels";
import { errorMessage } from "./messages";
import { RequestFormDialog } from "./PurchaseRequestsPage";

export function PurchaseRequestPage({ requestId }: { requestId: string }) {
  const { t } = useTranslation();
  const { data: request } = usePurchaseRequest(requestId);
  if (!request) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <RequestSheet request={request} />;
}

function RequestSheet({ request }: { request: PurchaseRequest }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const run = useRequestAction(request.id);
  const [editing, setEditing] = useState(false);
  const [deciding, setDeciding] = useState<"approve" | "reject" | null>(null);
  const status = request.status;

  async function act(action: RequestAction, comment?: string) {
    try {
      await run.mutateAsync({ action, comment });
      toast.success(t(`purchasing.requests.done.${action}`));
    } catch (error) {
      toast.error(errorMessage(error, t("common.unexpectedError")));
      throw error;
    }
  }

  const actions: { action: RequestAction; variant?: "outline" | "destructive" | "ghost" }[] = [];
  if (status === "DRAFT" && request.can_edit) actions.push({ action: "submit" });
  if (status === "SUBMITTED" && request.can_approve) {
    actions.push({ action: "approve" }, { action: "reject", variant: "destructive" });
  }
  if (status === "SUBMITTED" && request.can_edit) {
    actions.push({ action: "back-to-draft", variant: "outline" });
  }
  if (["DRAFT", "SUBMITTED", "APPROVED", "REJECTED"].includes(status) && request.can_edit) {
    actions.push({ action: "cancel", variant: "ghost" });
  }

  return (
    <div className="grid gap-4">
      <Link to="/purchasing/requests" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("purchasing.requests.title")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold">
              <span className="font-mono">{request.code}</span>
            </h1>
            <RequestStatusBadge status={status} />
          </div>
          <p className="text-sm text-muted-foreground">
            {request.site_code} · {t(`purchasing.requests.origins.${request.origin}`)} ·{" "}
            {request.requested_by_name} · {formatTimestamp(request.created_at, language, timeZone)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {status === "DRAFT" && request.can_edit && (
            <Button variant="outline" onClick={() => setEditing(true)}>
              {t("purchasing.requests.actions.edit")}
            </Button>
          )}
          {actions.map(({ action, variant }) => (
            <Button
              key={action}
              variant={variant}
              disabled={run.isPending}
              onClick={() =>
                action === "approve" || action === "reject"
                  ? setDeciding(action)
                  : void act(action).catch(() => {})
              }
            >
              {t(`purchasing.requests.actions.${action}`)}
            </Button>
          ))}
        </div>
      </div>

      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
        <Info label={t("purchasing.requests.total")}>
          <span className="font-medium tabular-nums">
            {formatAmount(request.estimated_total, language)}
          </span>
          {(request.unpriced_lines ?? 0) > 0 && (
            <span className="block text-xs text-amber-700 dark:text-amber-400">
              {t("purchasing.requests.unpricedNote", { count: request.unpriced_lines })}
            </span>
          )}
        </Info>
        <Info label={t("purchasing.requests.priority")}>
          {t(`purchasing.requests.priorities.${request.priority ?? "NORMAL"}`)}
        </Info>
        <Info label={t("purchasing.requests.neededBy")}>{request.needed_by ?? "—"}</Info>
        {request.work_order && (
          <Info label={t("purchasing.requests.workOrder")}>
            <Link
              to="/work-orders/$workOrderId"
              params={{ workOrderId: request.work_order }}
              className="font-mono underline-offset-4 hover:underline"
            >
              {request.work_order_code}
            </Link>
          </Info>
        )}
        {request.preferred_supplier_name && (
          <Info label={t("purchasing.requests.preferredSupplier")}>
            {request.preferred_supplier_name}
          </Info>
        )}
        {request.justification && (
          <Info label={t("purchasing.requests.justification")}>{request.justification}</Info>
        )}
      </dl>

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.requests.lines")}</h2>
        <table className="w-full text-sm" aria-label={t("purchasing.requests.lines")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.requests.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.requests.quantity")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">{t("purchasing.requests.price")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.requests.amount")}
              </th>
              <th className="py-1 font-medium">{t("purchasing.requests.warehouse")}</th>
            </tr>
          </thead>
          <tbody>
            {request.lines.map((line) => (
              <tr key={line.id} className="border-b tabular-nums">
                <td className="py-1 pr-3">
                  {line.item_code ? (
                    <>
                      <span className="font-mono">{line.item_code}</span> · {line.item_name}
                    </>
                  ) : (
                    line.description
                  )}
                  {line.ordered && (
                    <span className="ml-2 text-xs text-muted-foreground">
                      {t("purchasing.requests.ordered")}
                    </span>
                  )}
                  {!line.ordered && line.open_rfq && line.open_rfq_code && (
                    <Link
                      to="/purchasing/rfqs/$rfqId"
                      params={{ rfqId: line.open_rfq }}
                      className="ml-2 text-xs text-sky-700 underline-offset-4 hover:underline"
                    >
                      {t("purchasing.requests.inRfq", { code: line.open_rfq_code })}
                    </Link>
                  )}
                </td>
                <td className="py-1 pr-3 text-right">
                  {formatAmount(line.quantity, language)} {line.unit_code ?? ""}
                </td>
                <td className="py-1 pr-3 text-right">
                  {line.estimated_unit_price == null ? (
                    <span className="text-xs text-amber-700 dark:text-amber-400">
                      {t("purchasing.requests.toPrice")}
                    </span>
                  ) : (
                    formatAmount(line.estimated_unit_price, language)
                  )}
                </td>
                <td className="py-1 pr-3 text-right">{formatAmount(line.amount, language)}</td>
                <td className="py-1">
                  {line.warehouse_code ??
                    (line.work_order_part ? t("purchasing.requests.toWorkOrder") : "—")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <ApprovalTimeline request={request} />

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.requests.attachments")}</h2>
        <DocumentsPanel
          target={`purchasing.purchaserequest:${request.id}`}
          canEdit={request.can_edit}
        />
      </section>
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.requests.history")}</h2>
        <HistoryList resource="purchase-requests" id={request.id} />
      </section>

      {editing && <RequestFormDialog request={request} onOpenChange={setEditing} />}
      {deciding && (
        <DecisionDialog
          mode={deciding}
          code={request.code}
          onOpenChange={(open) => !open && setDeciding(null)}
          onConfirm={async (comment) => {
            await act(deciding, comment);
            setDeciding(null);
          }}
        />
      )}
    </div>
  );
}

function Info({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-0.5">
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

const STATE_CLASSES = {
  done: "border-emerald-500",
  current: "border-amber-500",
  pending: "border-muted",
  rejected: "border-destructive",
} as const;

/** Frise des niveaux d'approbation : rôle, seuil, état, et la décision prise (qui, quand, commentaire). */
function ApprovalTimeline({ request }: { request: PurchaseRequest }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("purchasing.requests.levels")}</h2>
      <ol className="grid gap-2" aria-label={t("purchasing.requests.levels")}>
        {request.levels.map((level) => {
          const decision = request.approvals.find((row) => row.level === level.level);
          const threshold = Number(level.min_amount);
          return (
            <li
              key={level.level}
              className={cn("grid gap-1 border-l-4 py-1 pl-3 text-sm", STATE_CLASSES[level.state])}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">
                  {t("purchasing.requests.level", { level: level.level, role: level.role_name })}
                </span>
                <span className="text-muted-foreground">
                  {threshold > 0
                    ? t("purchasing.requests.above", {
                        amount: formatAmount(threshold, language),
                      })
                    : t("purchasing.requests.from", { amount: formatAmount(0, language) })}
                </span>
                <span>· {t(`purchasing.requests.levelStates.${level.state}`)}</span>
              </div>
              {decision && (
                <div className="text-muted-foreground">
                  {t("purchasing.requests.decidedBy", {
                    name: decision.approver_name,
                    date: formatTimestamp(decision.decided_at, language, timeZone),
                  })}
                  {decision.comment ? ` — « ${decision.comment} »` : ""}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function DecisionDialog({
  mode,
  code,
  onOpenChange,
  onConfirm,
}: {
  mode: "approve" | "reject";
  code: string;
  onOpenChange: (open: boolean) => void;
  onConfirm: (comment: string) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const rejecting = mode === "reject";

  async function submit() {
    if (rejecting && !comment.trim()) {
      setError(t("purchasing.requests.rejectRequired"));
      return;
    }
    setRunning(true);
    try {
      await onConfirm(comment.trim());
    } catch {
      // Message déjà affiché par la fiche.
    } finally {
      setRunning(false);
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {rejecting
              ? t("purchasing.requests.rejectTitle", { code })
              : `${t("purchasing.requests.actions.approve")} ${code}`}
          </DialogTitle>
        </DialogHeader>
        <Field
          id="decision-comment"
          label={
            rejecting
              ? t("purchasing.requests.rejectReason")
              : t("purchasing.requests.approveComment")
          }
          error={error ?? undefined}
        >
          <Textarea
            id="decision-comment"
            rows={3}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
        </Field>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button
            variant={rejecting ? "destructive" : "default"}
            disabled={running}
            onClick={() => void submit()}
          >
            {t(`purchasing.requests.actions.${mode}`)}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
