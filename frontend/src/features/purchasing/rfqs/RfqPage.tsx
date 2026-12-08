import { Link } from "@tanstack/react-router";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CommentsPanel } from "@/features/attachments/CommentsPanel";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { HistoryList } from "@/features/audit/HistoryList";
import { formatAmount } from "@/features/kpis/format";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import { errorMessage } from "../messages";
import { useRfq, useRfqAction, useUpdateRfq, type Rfq } from "./api";
import { RfqStatusBadge } from "./labels";
import { ReasonDialog } from "./ReasonDialog";
import { RfqComparison } from "./RfqComparison";
import { RfqSuppliersSection } from "./RfqSuppliersSection";

/** Fiche d'une demande de prix (lot 21) : lignes, fournisseurs consultés, offres, comparatif. */
export function RfqPage({ rfqId }: { rfqId: string }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const { data: rfq, isPending, isError } = useRfq(rfqId);
  const [tab, setTab] = useState("lines");
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (isError || !rfq) return <p role="alert">{t("purchasing.rfqs.notFound")}</p>;
  const canChange = hasPerm(me, "purchasing.change_rfq", rfq.site);
  return (
    <div className="grid gap-4">
      <Link to="/purchasing/rfqs" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("purchasing.rfqs.title")}
      </Link>
      <RfqHeader rfq={rfq} canChange={canChange} />
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="lines">{t("purchasing.rfqs.tabs.lines")}</TabsTrigger>
          <TabsTrigger value="comparison">{t("purchasing.rfqs.tabs.comparison")}</TabsTrigger>
          <TabsTrigger value="documents">{t("purchasing.rfqs.tabs.documents")}</TabsTrigger>
        </TabsList>
        <TabsContent value="lines" className="grid gap-6 pt-2">
          <LinesSection rfq={rfq} canChange={canChange} />
          <RfqSuppliersSection rfq={rfq} canChange={canChange} />
        </TabsContent>
        <TabsContent value="comparison" className="pt-2">
          {tab === "comparison" && <RfqComparison rfq={rfq} canChange={canChange} />}
        </TabsContent>
        <TabsContent value="documents" className="grid gap-6 pt-2">
          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">{t("purchasing.rfqs.attachments")}</h2>
            <DocumentsPanel target={`purchasing.rfq:${rfq.id}`} canEdit={canChange} />
          </section>
          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">{t("purchasing.rfqs.comments")}</h2>
            <CommentsPanel target={`purchasing.rfq:${rfq.id}`} />
          </section>
          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">{t("purchasing.orders.history")}</h2>
            <HistoryList resource="rfqs" id={rfq.id} />
          </section>
        </TabsContent>
      </Tabs>
    </div>
  );
}

function RfqHeader({ rfq, canChange }: { rfq: Rfq; canChange: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const actions = useRfqAction(rfq.id);
  const update = useUpdateRfq(rfq.id);
  const [confirm, setConfirm] = useState<"send" | "close" | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [due, setDue] = useState(rfq.response_due_on ?? "");
  const open = rfq.status === "DRAFT" || rfq.status === "SENT";

  /** Le message de l'API (fournisseur sans adresse, bloqué…) s'affiche tel quel. */
  async function run(action: () => Promise<unknown>, done: string) {
    try {
      await action();
      toast.success(done);
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold">
              <span className="font-mono">{rfq.code}</span>
            </h1>
            <RfqStatusBadge status={rfq.status} />
            {rfq.is_overdue && (
              <span className="text-sm font-medium text-destructive">
                {t("purchasing.rfqs.lateResponses")}
              </span>
            )}
          </div>
          <p className="text-sm text-muted-foreground">
            {rfq.site_code} · {t("purchasing.orders.buyer")} : {rfq.buyer_name}
            {rfq.response_due_on
              ? ` · ${t("purchasing.rfqs.responseDue")} : ${formatDay(rfq.response_due_on, language)}`
              : ""}
            {` · ${t("purchasing.rfqs.responses")} : ${rfq.responses} / ${rfq.invited}`}
          </p>
          {rfq.notes && <p className="text-sm whitespace-pre-line">{rfq.notes}</p>}
          {rfq.status === "CANCELLED" && rfq.cancel_reason && (
            <p className="text-sm text-destructive">
              {t("purchasing.rfqs.cancelReasonShown", { reason: rfq.cancel_reason })}
            </p>
          )}
          {rfq.purchase_orders.length > 0 && (
            <p className="flex flex-wrap gap-2 text-sm">
              {t("purchasing.rfqs.ordersIssued")} :
              {rfq.purchase_orders.map((order) => (
                <Link
                  key={order.id}
                  to="/purchasing/orders/$orderId"
                  params={{ orderId: order.id }}
                  className="font-mono underline-offset-4 hover:underline"
                >
                  {order.code} ({order.supplier_name})
                </Link>
              ))}
            </p>
          )}
        </div>
        {canChange && open && (
          <div className="flex flex-wrap gap-2">
            {rfq.status === "DRAFT" && (
              <Button onClick={() => setConfirm("send")}>{t("purchasing.rfqs.send")}</Button>
            )}
            {rfq.status === "SENT" && (
              <Button variant="outline" onClick={() => setConfirm("close")}>
                {t("purchasing.rfqs.close")}
              </Button>
            )}
            <Button variant="outline" onClick={() => setCancelling(true)}>
              {t("purchasing.rfqs.cancel")}
            </Button>
          </div>
        )}
      </div>
      {canChange && open && (
        <div className="flex flex-wrap items-end gap-2">
          <Field id="rfq-due-edit" label={t("purchasing.rfqs.responseDue")}>
            <Input
              id="rfq-due-edit"
              type="date"
              className="w-44"
              value={due}
              onChange={(event) => setDue(event.target.value)}
            />
          </Field>
          <Button
            variant="outline"
            size="sm"
            disabled={update.isPending || due === (rfq.response_due_on ?? "")}
            onClick={() =>
              void run(
                () => update.mutateAsync({ response_due_on: due || null }),
                t("purchasing.rfqs.saved"),
              )
            }
          >
            {t("common.save")}
          </Button>
        </div>
      )}
      <ConfirmDialog
        open={confirm === "send"}
        onOpenChange={(value) => !value && setConfirm(null)}
        title={t("purchasing.rfqs.sendTitle", { code: rfq.code })}
        description={t("purchasing.rfqs.sendDescription", {
          count: rfq.suppliers.length,
          names: rfq.suppliers.map((row) => row.supplier_name).join(", "),
        })}
        confirmLabel={t("purchasing.rfqs.send")}
        onConfirm={() => run(() => actions.send.mutateAsync(undefined), t("purchasing.rfqs.sent"))}
      />
      <ConfirmDialog
        open={confirm === "close"}
        onOpenChange={(value) => !value && setConfirm(null)}
        title={t("purchasing.rfqs.closeTitle", { code: rfq.code })}
        description={t("purchasing.rfqs.closeDescription")}
        confirmLabel={t("purchasing.rfqs.close")}
        onConfirm={() =>
          run(() => actions.close.mutateAsync(undefined), t("purchasing.rfqs.closed"))
        }
      />
      {cancelling && (
        <ReasonDialog
          title={t("purchasing.rfqs.cancelTitle", { code: rfq.code })}
          label={t("purchasing.rfqs.cancelReason")}
          confirmLabel={t("purchasing.rfqs.cancel")}
          onClose={() => setCancelling(false)}
          onConfirm={(reason) => actions.cancel.mutateAsync(reason)}
        />
      )}
    </div>
  );
}

function LinesSection({ rfq, canChange }: { rfq: Rfq; canChange: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const actions = useRfqAction(rfq.id);
  const [item, setItem] = useState<ItemOption | null>(null);
  const [quantity, setQuantity] = useState("1");
  const draft = rfq.status === "DRAFT";
  const editable = canChange && draft;
  const awardedTo = new Map(
    rfq.suppliers
      .filter((row) => row.quote)
      .map((row) => [row.quote?.id as string, row.supplier_name]),
  );

  async function add() {
    if (!item || !(Number(quantity) > 0)) return;
    try {
      await actions.addLines.mutateAsync({ items: [{ item: item.id, quantity }] });
      setItem(null);
      setQuantity("1");
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("purchasing.rfqs.lines")}</h2>
      <table className="w-full text-sm" aria-label={t("purchasing.rfqs.lines")}>
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-2 pr-3 font-medium">#</th>
            <th className="py-2 pr-3 font-medium">{t("purchasing.rfqs.item")}</th>
            <th className="py-2 pr-3 text-right font-medium">{t("purchasing.rfqs.quantity")}</th>
            <th className="py-2 pr-3 font-medium">{t("purchasing.rfqs.neededBy")}</th>
            <th className="py-2 pr-3 font-medium">{t("purchasing.rfqs.requests")}</th>
            <th className="py-2 pr-3 font-medium">{t("purchasing.rfqs.awardedTo")}</th>
            {editable && (
              <th className="py-2 font-medium">
                <span className="sr-only">{t("purchasing.rfqs.remove")}</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {rfq.lines.map((line) => (
            <tr key={line.id} className="border-b">
              <td className="py-2 pr-3 tabular-nums">{line.position}</td>
              <td className="py-2 pr-3">
                {line.item_code ? (
                  <>
                    <span className="font-mono">{line.item_code}</span> {line.item_name}
                  </>
                ) : (
                  line.description
                )}
              </td>
              <td className="py-2 pr-3 text-right tabular-nums">
                {formatAmount(line.quantity, language)} {line.unit_code ?? ""}
              </td>
              <td className="py-2 pr-3">
                {line.needed_by ? formatDay(line.needed_by, language) : "—"}
              </td>
              <td className="py-2 pr-3 font-mono text-xs">
                {line.request_codes.join(", ") || t("purchasing.rfqs.direct")}
              </td>
              <td className="py-2 pr-3">
                {line.awarded_quote ? (awardedTo.get(line.awarded_quote) ?? "✓") : "—"}
              </td>
              {editable && (
                <td className="py-2 text-right">
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t("purchasing.rfqs.removeLine", { position: line.position })}
                    onClick={() =>
                      actions.removeLine
                        .mutateAsync(line.id)
                        .catch((failure) =>
                          toast.error(errorMessage(failure, t("common.unexpectedError"))),
                        )
                    }
                  >
                    <Trash2 className="size-4" />
                  </Button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {editable && (
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-64 flex-1">
            <ItemPicker
              id="rfq-add-item"
              label={t("purchasing.rfqs.addItem")}
              value={item}
              onChange={setItem}
            />
          </div>
          <Field id="rfq-add-quantity" label={t("purchasing.rfqs.quantity")}>
            <Input
              id="rfq-add-quantity"
              className="w-28"
              type="number"
              min="0"
              step="any"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
            />
          </Field>
          <Button variant="outline" disabled={!item} onClick={() => void add()}>
            {t("purchasing.rfqs.add")}
          </Button>
        </div>
      )}
    </section>
  );
}
