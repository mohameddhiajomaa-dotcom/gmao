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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatCost, toDecimal } from "@/lib/format";
import type { PurchaseOrder } from "./api";
import { formatPrice } from "./format";
import { errorMessage } from "./messages";
import { ReceiptDialog } from "./ReceiptDialog";
import {
  NC_TYPES,
  useDeclareNonConformity,
  useOrderReceipts,
  type NonConformityType,
  type Receipt,
} from "./receipts-api";

const OPEN = ["SENT", "CONFIRMED", "PARTIALLY_RECEIVED"];
type ReceiptLine = Receipt["lines"][number];

/** Réceptions d'un BC et bouton « Réceptionner » (acheteur, magasinier). */
export function ReceiptsSection({
  order,
  canReceive,
}: {
  order: PurchaseOrder;
  canReceive: boolean;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const { data: receipts = [] } = useOrderReceipts(order.id);
  const [receiving, setReceiving] = useState(false);
  const [shown, setShown] = useState<Receipt | null>(null);
  const title = t("purchasing.receipts.title");
  return (
    <section className="grid gap-2">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        {canReceive && OPEN.includes(order.status) && (
          <Button onClick={() => setReceiving(true)}>{t("purchasing.receipts.receive")}</Button>
        )}
      </div>
      {receipts.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("purchasing.receipts.empty")}</p>
      ) : (
        <ul aria-label={title} className="grid gap-2 text-sm">
          {receipts.map((receipt) => (
            <li
              key={receipt.id}
              className="flex flex-wrap items-center gap-2 rounded-md border p-2"
            >
              <Button
                variant="link"
                className="h-auto p-0 font-mono"
                onClick={() => setShown(receipt)}
              >
                {receipt.code}
              </Button>
              <span>{formatTimestamp(receipt.received_at, language, timeZone)}</span>
              {receipt.received_by_name && <span>· {receipt.received_by_name}</span>}
              {receipt.delivery_note_ref && <span>· {receipt.delivery_note_ref}</span>}
              {receipt.rejected_lines > 0 && (
                <span className="text-destructive">
                  · {t("purchasing.receipts.rejectedCount", { count: receipt.rejected_lines })}
                </span>
              )}
              <span className="ml-auto font-medium tabular-nums">
                {formatCost(receipt.value_tnd, language)} TND
              </span>
            </li>
          ))}
        </ul>
      )}
      {receiving && <ReceiptDialog order={order} onClose={() => setReceiving(false)} />}
      {shown && (
        <ReceiptDetailDialog receipt={shown} siteId={order.site} onClose={() => setShown(null)} />
      )}
    </section>
  );
}

/** Détail d'une réception : lignes, coûts et valeurs en TND ; déclaration d'une non-conformité. */
export function ReceiptDetailDialog({
  receipt,
  siteId,
  onClose,
}: {
  receipt: Receipt;
  siteId?: string;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const canDeclare = hasPerm(me, "purchasing.add_nonconformity", siteId);
  const [declaring, setDeclaring] = useState<ReceiptLine | null>(null);
  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>{t("purchasing.receipts.detailTitle", { code: receipt.code })}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">
          {receipt.order_code} · {receipt.supplier_name} ·{" "}
          {formatTimestamp(receipt.received_at, language, timeZone)}
          {receipt.received_by_name ? ` · ${receipt.received_by_name}` : ""}
          {receipt.delivery_note_ref
            ? ` · ${t("purchasing.receipts.deliveryNote")} ${receipt.delivery_note_ref}`
            : ""}
        </p>
        <div className="overflow-x-auto">
          <table
            className="w-full text-sm tabular-nums"
            aria-label={t("purchasing.receipts.lines")}
          >
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-2 font-medium">{t("purchasing.orders.item")}</th>
                <th className="py-1 pr-2 text-right font-medium">
                  {t("purchasing.receipts.receivedQty")}
                </th>
                <th className="py-1 pr-2 text-right font-medium">
                  {t("purchasing.receipts.accepted")}
                </th>
                <th className="py-1 pr-2 text-right font-medium">
                  {t("purchasing.receipts.refused")}
                </th>
                <th className="py-1 pr-2 font-medium">{t("purchasing.receipts.lot")}</th>
                <th className="py-1 pr-2 text-right font-medium">
                  {t("purchasing.receipts.unitCostTnd")}
                </th>
                <th className="py-1 pr-2 text-right font-medium">
                  {t("purchasing.receipts.valueTnd")}
                </th>
                <th />
              </tr>
            </thead>
            <tbody>
              {receipt.lines.map((row) => (
                <tr key={row.id} className="border-b">
                  <td className="py-1 pr-2">
                    {row.item_code && <span className="font-mono">{row.item_code}</span>}{" "}
                    {row.description}
                  </td>
                  <td className="py-1 pr-2 text-right">
                    {formatAmount(row.quantity_received, language)}
                  </td>
                  <td className="py-1 pr-2 text-right">
                    {formatAmount(row.quantity_accepted, language)}
                  </td>
                  <td className="py-1 pr-2 text-right">
                    {Number(row.quantity_rejected) > 0
                      ? formatAmount(row.quantity_rejected, language)
                      : "—"}
                  </td>
                  <td className="py-1 pr-2 font-mono">{row.lot_number || "—"}</td>
                  <td className="py-1 pr-2 text-right">
                    {formatPrice(row.unit_cost, language, "TND")}
                  </td>
                  <td className="py-1 pr-2 text-right">
                    {formatCost(row.value_tnd, language)} TND
                  </td>
                  <td className="py-1 text-right">
                    {canDeclare && Number(row.quantity_accepted) > 0 && (
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={t("purchasing.receipts.declareOf", {
                          line: row.item_code ?? row.description,
                        })}
                        onClick={() => setDeclaring(row)}
                      >
                        {t("purchasing.receipts.declare")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="ml-auto text-sm font-semibold tabular-nums">
          {t("purchasing.receipts.total")} : {formatCost(receipt.value_tnd, language)} TND
        </p>
        {declaring && <DeclareDialog row={declaring} onClose={() => setDeclaring(null)} />}
      </DialogContent>
    </Dialog>
  );
}

function DeclareDialog({ row, onClose }: { row: ReceiptLine; onClose: () => void }) {
  const { t } = useTranslation();
  const declare = useDeclareNonConformity();
  const [type, setType] = useState<NonConformityType | "">("");
  const [quantity, setQuantity] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!type || !quantity.trim() || !description.trim()) {
      setError(t("purchasing.nonconformities.declareRequired"));
      return;
    }
    try {
      const created = await declare.mutateAsync({
        receipt_line: row.id,
        nc_type: type,
        quantity: toDecimal(quantity),
        description: description.trim(),
      });
      toast.success(t("purchasing.nonconformities.declared", { code: created.code }));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t("purchasing.nonconformities.declareTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            {row.item_code} {row.description} · {t("purchasing.receipts.accepted")}{" "}
            {Number(row.quantity_accepted)}
          </p>
          <Field id="declare-type" label={t("purchasing.nonconformities.type")}>
            <NativeSelect
              id="declare-type"
              value={type}
              onChange={(event) => setType(event.target.value as NonConformityType | "")}
            >
              <NativeSelectOption value="">
                {t("purchasing.receipts.chooseNcType")}
              </NativeSelectOption>
              {NC_TYPES.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`purchasing.nonconformities.types.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="declare-quantity" label={t("purchasing.nonconformities.quantity")}>
            <Input
              id="declare-quantity"
              inputMode="decimal"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
            />
          </Field>
          <Field id="declare-description" label={t("purchasing.nonconformities.description")}>
            <Textarea
              id="declare-description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={declare.isPending}>
              {t("purchasing.receipts.declare")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
