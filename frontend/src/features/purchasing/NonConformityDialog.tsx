import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { formatTimestamp } from "@/features/audit/format";
import { HistoryList } from "@/features/audit/HistoryList";
import { formatAmount } from "@/features/kpis/format";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import { errorMessage } from "./messages";
import {
  RESOLUTIONS,
  useNonConformity,
  useNonConformityAction,
  type NonConformity,
  type NonConformityStatus,
  type Resolution,
} from "./receipts-api";

const STATUS_CLASSES: Record<NonConformityStatus, string> = {
  OPEN: "bg-destructive/10 text-destructive",
  CLAIMED: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100",
  RETURNED: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-100",
  CLOSED: "bg-muted text-muted-foreground",
};

export function NonConformityStatusBadge({ status }: { status: NonConformityStatus }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn(STATUS_CLASSES[status])}>
      {t(`purchasing.nonconformities.statuses.${status}`)}
    </Badge>
  );
}

/** Fiche d'une non-conformité : réclamation, retour, clôture, photos, historique. */
export function NonConformityDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const { data: nc } = useNonConformity(id);
  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        {nc ? <Sheet nc={nc} /> : <DialogTitle className="sr-only">…</DialogTitle>}
      </DialogContent>
    </Dialog>
  );
}

function Sheet({ nc }: { nc: NonConformity }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const act = useNonConformityAction(nc.id);
  const [returnRef, setReturnRef] = useState("");
  const [resolution, setResolution] = useState<Resolution | "">("");
  const [comment, setComment] = useState("");
  const canEdit = nc.can_edit;
  const status = nc.status ?? "OPEN";

  function run(action: Parameters<typeof act.mutateAsync>[0], message: string) {
    act
      .mutateAsync(action)
      .then(() => toast.success(message))
      .catch((error) => toast.error(errorMessage(error, t("common.unexpectedError"))));
  }

  return (
    <div className="grid gap-4">
      <DialogHeader>
        <DialogTitle className="flex flex-wrap items-center gap-2">
          {t("purchasing.nonconformities.detailTitle", { code: nc.code })}
          <NonConformityStatusBadge status={status} />
        </DialogTitle>
        <DialogDescription>
          <Link
            to="/purchasing/orders/$orderId"
            params={{ orderId: nc.purchase_order }}
            className="font-mono underline-offset-4 hover:underline"
          >
            {nc.order_code}
          </Link>{" "}
          · {nc.supplier_name} · {nc.receipt_code}
        </DialogDescription>
      </DialogHeader>
      <dl className="grid gap-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">{t("purchasing.nonconformities.item")}</dt>
          <dd>
            {nc.item_code && <span className="font-mono">{nc.item_code}</span>} {nc.item_name}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t("purchasing.nonconformities.quantity")}</dt>
          <dd>{formatAmount(nc.quantity, language)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t("purchasing.nonconformities.type")}</dt>
          <dd>{t(`purchasing.nonconformities.types.${nc.nc_type}`)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t("purchasing.nonconformities.origin")}</dt>
          <dd>
            {nc.in_stock
              ? t("purchasing.nonconformities.inStock")
              : t("purchasing.nonconformities.refusedAtReceipt")}
          </dd>
        </div>
        <div className="sm:col-span-2">
          <dt className="text-muted-foreground">{t("purchasing.nonconformities.description")}</dt>
          <dd className="whitespace-pre-line">{nc.description}</dd>
        </div>
        {nc.claimed_at && (
          <div>
            <dt className="text-muted-foreground">{t("purchasing.nonconformities.claimedAt")}</dt>
            <dd>{formatTimestamp(nc.claimed_at, language, timeZone)}</dd>
          </div>
        )}
        {nc.returned_at && (
          <div>
            <dt className="text-muted-foreground">{t("purchasing.nonconformities.returnedAt")}</dt>
            <dd>
              {formatTimestamp(nc.returned_at, language, timeZone)}
              {nc.return_ref ? ` · ${nc.return_ref}` : ""}
            </dd>
          </div>
        )}
        {nc.resolution && (
          <div className="sm:col-span-2">
            <dt className="text-muted-foreground">{t("purchasing.nonconformities.resolution")}</dt>
            <dd>
              {t(`purchasing.nonconformities.resolutions.${nc.resolution}`)}
              {nc.resolution_comment ? ` — ${nc.resolution_comment}` : ""}
              {nc.closed_by_name ? ` · ${nc.closed_by_name}` : ""}
            </dd>
          </div>
        )}
      </dl>

      {canEdit && status !== "CLOSED" && (
        <div className="grid gap-3 rounded-md border p-3">
          <div className="flex flex-wrap items-end gap-2">
            {status === "OPEN" && (
              <Button
                variant="outline"
                disabled={act.isPending}
                onClick={() => run({ kind: "claim" }, t("purchasing.nonconformities.claimed"))}
              >
                {t("purchasing.nonconformities.claim")}
              </Button>
            )}
            {(status === "OPEN" || status === "CLAIMED") && (
              <>
                <Field id="nc-return-ref" label={t("purchasing.nonconformities.returnRef")}>
                  <Input
                    id="nc-return-ref"
                    className="w-40"
                    value={returnRef}
                    onChange={(event) => setReturnRef(event.target.value)}
                  />
                </Field>
                <Button
                  variant="outline"
                  disabled={act.isPending}
                  onClick={() =>
                    run(
                      { kind: "return", return_ref: returnRef.trim() },
                      t("purchasing.nonconformities.returned"),
                    )
                  }
                >
                  {t("purchasing.nonconformities.return")}
                </Button>
              </>
            )}
          </div>
          {nc.in_stock && (status === "OPEN" || status === "CLAIMED") && (
            <p className="text-xs text-muted-foreground">
              {t("purchasing.nonconformities.returnHint")}
            </p>
          )}
          <div className="grid gap-2 sm:grid-cols-[14rem_1fr_auto] sm:items-end">
            <Field id="nc-resolution" label={t("purchasing.nonconformities.resolution")}>
              <NativeSelect
                id="nc-resolution"
                value={resolution}
                onChange={(event) => setResolution(event.target.value as Resolution | "")}
              >
                <NativeSelectOption value="">
                  {t("purchasing.nonconformities.chooseResolution")}
                </NativeSelectOption>
                {RESOLUTIONS.filter(
                  (value) => value !== "ACCEPTED_WITH_DEROGATION" || status !== "RETURNED",
                ).map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`purchasing.nonconformities.resolutions.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="nc-comment" label={t("purchasing.nonconformities.resolutionComment")}>
              <Textarea
                id="nc-comment"
                rows={1}
                value={comment}
                onChange={(event) => setComment(event.target.value)}
              />
            </Field>
            <Button
              disabled={!resolution || act.isPending}
              onClick={() =>
                resolution &&
                run(
                  { kind: "close", resolution, comment: comment.trim() },
                  t("purchasing.nonconformities.closed"),
                )
              }
            >
              {t("purchasing.nonconformities.close")}
            </Button>
          </div>
        </div>
      )}

      <section className="grid gap-2">
        <h3 className="font-semibold">{t("purchasing.nonconformities.photos")}</h3>
        <DocumentsPanel target={`purchasing.nonconformity:${nc.id}`} canEdit={canEdit ?? false} />
      </section>
      <section className="grid gap-2">
        <h3 className="font-semibold">{t("purchasing.nonconformities.history")}</h3>
        <HistoryList resource="non-conformities" id={nc.id} />
      </section>
    </div>
  );
}
