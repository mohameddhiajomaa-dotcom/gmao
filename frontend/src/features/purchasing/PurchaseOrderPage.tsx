import { Link } from "@tanstack/react-router";
import { Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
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
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { HistoryList } from "@/features/audit/HistoryList";
import { CompanyStatusBadge } from "@/features/companies/labels";
import { formatAmount } from "@/features/kpis/format";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  openPurchaseOrderPdf,
  useOrderAction,
  useOrderLine,
  usePurchaseOrder,
  useUpdateOrder,
  type PurchaseOrder,
  type PurchaseOrderLine,
} from "./api";
import { formatPrice } from "./format";
import { OrderStatusBadge } from "./labels";
import { OrderQualityCard } from "./OrderQualityCard";
import { FollowUpJournal, OrderTrackingBar, TrackingLinesTable } from "./OrderTrackingSection";
import { ReceiptsSection } from "./ReceiptsSection";
import { ShipmentsSection } from "./ShipmentsSection";
import { errorMessage } from "./messages";

export function PurchaseOrderPage({ orderId }: { orderId: string }) {
  const { t } = useTranslation();
  const { data: order } = usePurchaseOrder(orderId);
  if (!order) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <OrderSheet key={order.id} order={order} />;
}

const decimal = (value: string) => value.trim().replace(",", ".");

function OrderSheet({ order }: { order: PurchaseOrder }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const canChange = hasPerm(me, "purchasing.change_purchaseorder", order.site);
  const draft = order.status === "DRAFT";
  const editable = canChange && draft;
  const canAnnounce = hasPerm(me, "purchasing.add_shipment", order.site);
  const canUpdateShipment = hasPerm(me, "purchasing.change_shipment", order.site);
  const canReceive = hasPerm(me, "purchasing.add_receipt", order.site);
  const run = useOrderAction(order.id);
  const [sending, setSending] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const money = (value: string | null | undefined) =>
    `${formatAmount(value ?? null, language)} ${order.currency}`;
  const organisationCurrency = me?.organisation?.currency ?? "TND";
  const tnd = (value: string | null | undefined) =>
    value == null ? "—" : `${formatAmount(value, language)} ${organisationCurrency}`;

  async function act(action: "send" | "cancel" | "close", reason?: string) {
    try {
      await run.mutateAsync({ action, reason });
      toast.success(
        t(
          action === "send"
            ? "purchasing.orders.sent"
            : action === "close"
              ? "purchasing.orders.closed"
              : "purchasing.orders.cancelled",
        ),
      );
    } catch (error) {
      toast.error(errorMessage(error, t("common.unexpectedError")));
      throw error;
    }
  }

  return (
    <div className="grid gap-4">
      <Link to="/purchasing/orders" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("purchasing.orders.title")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold">
              <span className="font-mono">{order.code}</span>
            </h1>
            <OrderStatusBadge status={order.status} />
          </div>
          <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Link
              to="/companies/$companyId"
              params={{ companyId: order.supplier }}
              className="underline-offset-4 hover:underline"
            >
              {order.supplier_name}
            </Link>
            {order.supplier_status !== "APPROVED" && (
              <CompanyStatusBadge
                status={order.supplier_status as Parameters<typeof CompanyStatusBadge>[0]["status"]}
              />
            )}
            · {order.site_code} · {t("purchasing.orders.buyer")} : {order.buyer_name}
            {order.ordered_on ? ` · ${t("purchasing.orders.orderedOn")} ${order.ordered_on}` : ""}
          </p>
          {order.rfq && order.rfq_code && (
            <p className="text-sm">
              <Link
                to="/purchasing/rfqs/$rfqId"
                params={{ rfqId: order.rfq }}
                className="underline-offset-4 hover:underline"
              >
                {t("purchasing.orders.fromRfq", { code: order.rfq_code })}
              </Link>
            </p>
          )}
          {order.status === "CANCELLED" && order.cancel_reason && (
            <p className="text-sm text-destructive">
              {t("purchasing.orders.cancelReasonShown", { reason: order.cancel_reason })}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            onClick={() =>
              openPurchaseOrderPdf(order.id).catch(() => toast.error(t("common.unexpectedError")))
            }
          >
            {t("purchasing.orders.pdf")}
          </Button>
          {editable && (
            <Button disabled={run.isPending} onClick={() => setSending(true)}>
              {t("purchasing.orders.send")}
            </Button>
          )}
          {canChange &&
            ["SENT", "CONFIRMED", "PARTIALLY_RECEIVED", "RECEIVED"].includes(order.status) && (
              <Button
                variant="outline"
                disabled={run.isPending}
                onClick={() => void act("close").catch(() => {})}
              >
                {t("purchasing.orders.close")}
              </Button>
            )}
          {canChange && ["DRAFT", "SENT", "CONFIRMED"].includes(order.status) && (
            <Button variant="ghost" onClick={() => setCancelling(true)}>
              {t("purchasing.orders.cancel")}
            </Button>
          )}
        </div>
      </div>

      {!draft && <OrderTrackingBar order={order} canChange={canChange} />}

      <HeaderForm order={order} editable={editable} organisationCurrency={organisationCurrency} />

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.orders.lines")}</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label={t("purchasing.orders.lines")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-3 font-medium">{t("purchasing.orders.item")}</th>
                <th className="py-1 pr-3 font-medium">
                  {t("purchasing.orders.supplierReference")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.orders.quantity")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.orders.unitPrice")}
                </th>
                <th className="py-1 pr-3 text-right font-medium">{t("purchasing.orders.vat")}</th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.orders.amount")}
                </th>
                {order.currency !== organisationCurrency && (
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.orders.costTnd")}
                  </th>
                )}
                <th className="py-1 pr-3 font-medium">{t("purchasing.orders.destination")}</th>
                <th className="py-1 font-medium">{t("purchasing.orders.requests")}</th>
                {editable && <th />}
              </tr>
            </thead>
            <tbody>
              {order.lines.map((line) => (
                <OrderLineRow
                  key={line.id}
                  order={order}
                  line={line}
                  editable={editable}
                  showTnd={order.currency !== organisationCurrency}
                />
              ))}
            </tbody>
          </table>
        </div>
        <dl className="ml-auto grid w-full max-w-xs gap-1 text-sm tabular-nums">
          {Number(order.shipping_fee ?? 0) > 0 && (
            <Total label={t("purchasing.orders.shippingFee")} value={money(order.shipping_fee)} />
          )}
          <Total label={t("purchasing.orders.totalExclTax")} value={money(order.total_excl_tax)} />
          <Total label={t("purchasing.orders.totalTax")} value={money(order.total_tax)} />
          <Total
            label={t("purchasing.orders.totalInclTax")}
            value={money(order.total_incl_tax)}
            strong
          />
          {order.currency !== organisationCurrency && (
            <>
              <Total
                label={t("purchasing.orders.totalExclTaxTnd")}
                value={tnd(order.total_excl_tax_tnd)}
              />
              <Total
                label={t("purchasing.orders.totalInclTaxTnd")}
                value={tnd(order.total_incl_tax_tnd)}
              />
            </>
          )}
        </dl>
      </section>

      {!draft && order.status !== "CANCELLED" && (
        <>
          <TrackingLinesTable order={order} canChange={canChange} />
          <ShipmentsSection order={order} canAnnounce={canAnnounce} canUpdate={canUpdateShipment} />
          <ReceiptsSection order={order} canReceive={canReceive} />
          <OrderQualityCard orderId={order.id} />
        </>
      )}
      {!draft && <FollowUpJournal order={order} canChange={canChange} />}

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.orders.attachments")}</h2>
        <DocumentsPanel target={`purchasing.purchaseorder:${order.id}`} canEdit={canChange} />
      </section>
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("purchasing.orders.history")}</h2>
        <HistoryList resource="purchase-orders" id={order.id} />
      </section>

      {sending && (
        <Dialog open onOpenChange={setSending}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t("purchasing.orders.sendTitle", { code: order.code })}</DialogTitle>
            </DialogHeader>
            {order.recipients.length === 0 ? (
              <p className="text-sm text-destructive">{t("purchasing.orders.noRecipient")}</p>
            ) : (
              <div className="grid gap-1 text-sm">
                <p>{t("purchasing.orders.sendDescription")}</p>
                <ul className="font-mono">
                  {order.recipients.map((address) => (
                    <li key={address}>{address}</li>
                  ))}
                </ul>
                <p className="text-muted-foreground">{t("purchasing.orders.sendCopy")}</p>
              </div>
            )}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setSending(false)}>
                {t("common.cancel")}
              </Button>
              <Button
                disabled={run.isPending || order.recipients.length === 0}
                onClick={() =>
                  void act("send")
                    .then(() => setSending(false))
                    .catch(() => {})
                }
              >
                {t("purchasing.orders.sendConfirm")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
      {cancelling && (
        <CancelDialog
          code={order.code}
          onOpenChange={setCancelling}
          onConfirm={async (reason) => {
            await act("cancel", reason);
            setCancelling(false);
          }}
        />
      )}
    </div>
  );
}

function Total({
  label,
  value,
  strong = false,
}: {
  label: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div className={`flex justify-between gap-4 ${strong ? "border-t pt-1 font-semibold" : ""}`}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

/** En-tête du BC : taux de change, livraison souhaitée, conditions ; modifiable en brouillon. */
function HeaderForm({
  order,
  editable,
  organisationCurrency,
}: {
  order: PurchaseOrder;
  editable: boolean;
  organisationCurrency: string;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const update = useUpdateOrder(order.id);
  const foreign = order.currency !== organisationCurrency;
  const [rate, setRate] = useState(order.exchange_rate ? String(Number(order.exchange_rate)) : "");
  const [delivery, setDelivery] = useState(order.requested_delivery_on ?? "");
  const [incoterm, setIncoterm] = useState(order.incoterm ?? "");
  const [shipping, setShipping] = useState(String(Number(order.shipping_fee ?? 0)));
  const [payment, setPayment] = useState(order.payment_terms ?? "");
  const [notes, setNotes] = useState(order.notes ?? "");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await update.mutateAsync({
        exchange_rate: rate.trim() ? decimal(rate) : null,
        requested_delivery_on: delivery || null,
        incoterm: incoterm.trim().toUpperCase(),
        shipping_fee: shipping.trim() ? decimal(shipping) : "0",
        payment_terms: payment.trim(),
        notes,
      });
      toast.success(t("purchasing.orders.saved"));
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-3 rounded-md border p-3">
      <fieldset disabled={!editable} className="grid gap-3 sm:grid-cols-3">
        <Field id="order-currency" label={t("purchasing.orders.currency")}>
          <Input id="order-currency" value={order.currency} readOnly disabled />
        </Field>
        <Field
          id="order-rate"
          label={t("purchasing.orders.exchangeRate")}
          hint={
            foreign
              ? t("purchasing.orders.exchangeRateHint", { currency: order.currency })
              : undefined
          }
        >
          <Input
            id="order-rate"
            inputMode="decimal"
            value={rate}
            disabled={!foreign}
            onChange={(event) => setRate(event.target.value)}
          />
        </Field>
        <Field id="order-delivery" label={t("purchasing.orders.requestedDelivery")}>
          <Input
            id="order-delivery"
            type="date"
            value={delivery}
            onChange={(event) => setDelivery(event.target.value)}
          />
        </Field>
        <Field id="order-incoterm" label={t("purchasing.orders.incoterm")}>
          <Input
            id="order-incoterm"
            maxLength={3}
            value={incoterm}
            onChange={(event) => setIncoterm(event.target.value)}
          />
        </Field>
        <Field id="order-shipping" label={t("purchasing.orders.shippingFee")}>
          <Input
            id="order-shipping"
            inputMode="decimal"
            value={shipping}
            onChange={(event) => setShipping(event.target.value)}
          />
        </Field>
        <Field id="order-payment" label={t("purchasing.orders.paymentTerms")}>
          <Input
            id="order-payment"
            value={payment}
            onChange={(event) => setPayment(event.target.value)}
          />
        </Field>
        <div className="sm:col-span-3">
          <Field id="order-notes" label={t("purchasing.orders.notes")}>
            <Textarea
              id="order-notes"
              rows={2}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
            />
          </Field>
        </div>
      </fieldset>
      <p className="text-sm text-muted-foreground">
        {t("purchasing.orders.recipients")} :{" "}
        {order.recipients.length > 0
          ? order.recipients.join(", ")
          : t("purchasing.orders.noRecipient")}
        {foreign && order.exchange_rate
          ? ` · 1 ${order.currency} = ${formatPrice(order.exchange_rate, language, organisationCurrency)}`
          : ""}
      </p>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {editable && (
        <div>
          <Button type="submit" variant="outline" disabled={update.isPending}>
            {t("purchasing.orders.saveHeader")}
          </Button>
        </div>
      )}
    </form>
  );
}

function OrderLineRow({
  order,
  line,
  editable,
  showTnd,
}: {
  order: PurchaseOrder;
  line: PurchaseOrderLine;
  editable: boolean;
  showTnd: boolean;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { update, remove } = useOrderLine(order.id);
  const name = line.item_code ? `${line.item_code} ${line.description}` : (line.description ?? "");

  function save(
    field: "quantity_ordered" | "unit_price" | "vat_rate",
    raw: string,
    current: string,
  ) {
    const value = decimal(raw || "0");
    if (Number(value) === Number(current)) return;
    update
      .mutateAsync({ id: line.id, body: { [field]: value } })
      .then(() => toast.success(t("purchasing.orders.lineSaved")))
      .catch((error) => toast.error(errorMessage(error, t("common.unexpectedError"))));
  }

  return (
    <tr className="border-b tabular-nums">
      <td className="py-1 pr-3">
        {line.item_code && <span className="font-mono">{line.item_code}</span>} {line.description}
      </td>
      <td className="py-1 pr-3 font-mono">{line.supplier_reference ?? "—"}</td>
      <td className="py-1 pr-3 text-right">
        {editable ? (
          <Input
            className="ml-auto w-24 text-right"
            inputMode="decimal"
            aria-label={t("purchasing.orders.quantityOf", { line: name })}
            defaultValue={Number(line.quantity_ordered)}
            onBlur={(event) => save("quantity_ordered", event.target.value, line.quantity_ordered)}
          />
        ) : (
          formatAmount(line.quantity_ordered, language)
        )}
      </td>
      <td className="py-1 pr-3 text-right">
        {editable ? (
          <Input
            className="ml-auto w-28 text-right"
            inputMode="decimal"
            aria-label={t("purchasing.orders.priceOf", { line: name })}
            defaultValue={Number(line.unit_price)}
            onBlur={(event) => save("unit_price", event.target.value, line.unit_price)}
          />
        ) : (
          formatPrice(line.unit_price, language, "")
        )}
      </td>
      <td className="py-1 pr-3 text-right">
        {editable ? (
          <Input
            className="ml-auto w-20 text-right"
            inputMode="decimal"
            aria-label={t("purchasing.orders.vatOf", { line: name })}
            defaultValue={Number(line.vat_rate ?? 19)}
            onBlur={(event) => save("vat_rate", event.target.value, line.vat_rate ?? "19")}
          />
        ) : (
          `${Number(line.vat_rate ?? 19)} %`
        )}
      </td>
      <td className="py-1 pr-3 text-right">{formatAmount(line.amount, language)}</td>
      {showTnd && (
        <td className="py-1 pr-3 text-right">{formatPrice(line.unit_cost_tnd, language, "")}</td>
      )}
      <td className="py-1 pr-3">
        {line.warehouse_code ??
          (line.work_order ? (
            <Link
              to="/work-orders/$workOrderId"
              params={{ workOrderId: line.work_order }}
              className="font-mono underline-offset-4 hover:underline"
            >
              {line.work_order_code}
            </Link>
          ) : (
            "—"
          ))}
      </td>
      <td className="py-1 font-mono">{line.request_codes.join(", ")}</td>
      {editable && (
        <td className="py-1 text-right">
          <Button
            variant="ghost"
            size="icon"
            disabled={order.lines.length === 1}
            aria-label={t("purchasing.orders.removeLine", { line: name })}
            onClick={() =>
              remove
                .mutateAsync(line.id)
                .catch((error) => toast.error(errorMessage(error, t("common.unexpectedError"))))
            }
          >
            <Trash2 className="size-4" aria-hidden />
          </Button>
        </td>
      )}
    </tr>
  );
}

function CancelDialog({
  code,
  onOpenChange,
  onConfirm,
}: {
  code: string;
  onOpenChange: (open: boolean) => void;
  onConfirm: (reason: string) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function submit() {
    if (!reason.trim()) {
      setError(t("purchasing.orders.cancelRequired"));
      return;
    }
    setRunning(true);
    try {
      await onConfirm(reason.trim());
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
          <DialogTitle>{t("purchasing.orders.cancelTitle", { code })}</DialogTitle>
        </DialogHeader>
        <Field
          id="cancel-reason"
          label={t("purchasing.orders.cancelReason")}
          error={error ?? undefined}
        >
          <Textarea
            id="cancel-reason"
            rows={3}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.close")}
          </Button>
          <Button variant="destructive" disabled={running} onClick={() => void submit()}>
            {t("purchasing.orders.cancel")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
